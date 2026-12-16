from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
from time import perf_counter
import unittest
from unittest.mock import patch
from uuid import uuid4

from domain import Fleet, encode
from server import parse, replay, restore, snapshot

INVALID = 422, "validation_failed"
MISSING = 404, "not_found"
REUSE = 409, "idempotency_key_reuse"
UNKNOWN = 409, "unknown_release"
AUTH = 401, "unauthenticated"
FORBIDDEN = 403, "forbidden"


def pkg(v, name="p"):
    return {"package": name, "version": v}


def advisory(aid="a", day=0, severity=90, name="p", spans=((None, "2.0.0"),)):
    return dict(advisory_id=aid, day=day, package=name, severity=severity, likelihood=0,
                ranges=[dict(introduced=lo, fixed=hi) for lo, hi in spans])


def token():
    return secrets.token_hex(20)


class Service(unittest.TestCase):
    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-B", "server.py"],
            env=dict(os.environ, PORT="0", DATABASE=self.db),
            stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.stop)
        self.port = int(self.proc.stdout.readline())
        self.assertEqual(self.call("GET", "/health", expected=200), {"status": "ok"})

    def stop(self):
        self.proc.kill()
        self.proc.wait(timeout=5)
        self.proc.stdout.close()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = os.path.join(folder.name, "test.db")
        self.start()
        self.tokens = {role: token() for role in ("feed", "scanner", "ops", "a", "b")}
        self.reset = {
            "teams": [{"team_id": x, "token": self.tokens[x]} for x in "ab"],
            "deployments": [
                {"deployment_id": name, "team_id": team, "criticality": 3, "windows": [0]}
                for name, team in [("d1", "a"), ("d2", "b"), ("d3", "a")]
            ],
            **{r + "_token": self.tokens[r] for r in ("feed", "scanner", "ops")},
        }
        self.post("/_test/reset", self.reset, None, 204)

    def call(self, method, path, role=None, body=None, expected=200, key=None):
        headers = {}
        if role:
            headers["Authorization"] = "Bearer " + self.tokens[role]
        if key is not None:
            headers["Idempotency-Key"] = key
        conn = http.client.HTTPConnection("127.0.0.1", self.port,
                                          timeout=60 if path == "/_test/import" else 10)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            raw = response.read()
        finally:
            conn.close()
        result = json.loads(raw) if raw else None
        if isinstance(expected, dict):
            self.assertIn(response.status, expected)
            expected = expected[response.status]
        if isinstance(expected, tuple):
            self.assertEqual(response.status, expected[0], (path, result))
            self.assertEqual(result["error"]["code"], expected[1])
            self.assertTrue(result["error"]["message"])
        else:
            self.assertEqual(response.status, expected, (path, result))
            if expected == 204:
                self.assertEqual(raw, b"")
        return result

    def post(self, path, data, role="ops", status=200, key=None):
        return self.call("POST", path, role, json.dumps(data), status, key or uuid4().hex)

    def get(self, path, role="ops", status=200):
        return self.call("GET", path, role, expected=status)

    def release(self, *versions, name="p", day=0):
        for v in versions:
            data = dict(pkg(v, name), day=day)
            self.assertEqual(self.post("/releases", data, "feed", 201), {"release": data})

    def scan(self, day, *packages, dep="d1", status=200, key=None):
        return self.post(f"/deployments/{dep}/scans", dict(day=day, packages=packages),
                         "scanner", status, key)

    def publish(self, *args, **kwargs):
        data = advisory(*args, **kwargs)
        result = self.post("/advisories", data, "feed", 201)
        data.update(published_day=data.pop("day"), exploited_day=None)
        self.assertEqual(result, {"advisory": data})

    def plan(self, day, slots, key=None):
        body = dict(day=day, slots=slots)
        result = self.post("/plans", body, status=201, key=key)["plan"]
        self.assertEqual(result, dict(body, upgrades=result["upgrades"]))
        return result["upgrades"]

    def test_abrupt_restart(self):
        body = {"package": "p", "version": "1.9.0", "day": 1}
        first = self.post("/releases", body, "feed", 201, "retry")
        self.stop()
        self.start()
        self.assertEqual(first, {"release": body})
        self.assertEqual(first, self.post("/releases", body, "feed", 201, "retry"))
        self.post("/releases", body, "feed", (409, "already_released"))

    def test_path_refusal_survives_later_publication(self):
        path = "/advisories/a/exploited"
        self.post(path, dict(day=1), "feed", MISSING, "early")
        self.publish(day=1)
        self.stop()
        self.start()
        self.post(path, dict(day=1), "feed", MISSING, "early")
        self.assertIsNone(self.get("/advisories/a")["advisory"]["exploited_day"])

    def test_reset_and_precedence(self):
        self.release("1.0.0", day=3)
        for field, value in [("criticality", True), ("criticality", 6), ("windows", []),
                             ("windows", [1, 1]), ("windows", [7]), ("team_id", "gone"),
                             ("deployment_id", "d3"), ("extra", None)]:
            bad = deepcopy(self.reset)
            bad["deployments"][0][field] = value
            self.post("/_test/reset", bad, None, INVALID)
        for bad in [dict(self.reset, feed_token=self.tokens["a"]), dict(self.reset, ops_token=""),
                    dict(self.reset, teams=self.reset["teams"] * 2), {}, []]:
            self.post("/_test/reset", bad, None, INVALID)
        self.assertEqual(self.get("/summary")["day"], 3)
        for role, expected in [(None, AUTH), ("ops", FORBIDDEN), ("scanner", MISSING)]:
            self.call("POST", "/deployments/no/scans", role, "{", expected)
        for raw in ["", "{", "null", '{"day":2,"day":3,"slots":1}', "[]"]:
            self.call("POST", "/plans", "ops", raw, INVALID, "k")
        self.scan(3, pkg("1.0.0"), key="k")
        self.scan(2, pkg("oops"), status=INVALID, key="k")
        self.scan(2, pkg("2.0.0"), status=REUSE, key="k")
        self.scan(2, pkg("2.0.0"), status=(409, "stale_time"))
        self.scan(50, pkg("2.0.0"), status=UNKNOWN)
        self.assertEqual(self.get("/summary")["day"], 3)
        self.post("/_test/reset", self.reset, None, 204)
        self.assertEqual(self.get("/summary")["day"], 0)
        self.scan(0, pkg("1.0.0"), status=UNKNOWN, key="k")

    def test_types_bounds_and_keys(self):
        for v in ["1.2", "1.2.3\n", "00.1.1", "1.0.01", "v1.2.3", "1.2.3-pre",
                  "1000000000.0.0", None, 123, [], "１.2.3"]:
            self.post("/releases", dict(pkg(v), day=0), "feed", INVALID)
        for p in ["", "Aa", "-abc", "a.b", "a" * 65]:
            self.post("/releases", dict(pkg("1.2.3", p), day=0), "feed", INVALID)
        self.release("999999999.0.0", name="0" * 64)
        for change in [dict(severity=True), dict(severity=101), dict(likelihood=-1),
                       dict(likelihood=1001), dict(advisory_id="." * 65), dict(ranges=[]),
                       dict(ranges=[{"introduced": None}]), dict(ranges=advisory()["ranges"] * 11),
                       dict(ranges=[dict(introduced=None, fixed=None, extra=0)]),
                       dict(ranges=[dict(introduced="1.1.0", fixed="1.1.0")])]:
            self.post("/advisories", dict(advisory(), **change), "feed", INVALID)
        self.publish()
        for path, role, data in [
            ("/advisories", "feed", advisory("b")), ("/advisories/a/exploited", "feed", {"day": 0}),
            ("/deployments/d1/scans", "scanner", dict(day=0, packages=[])),
            ("/deployments/d1/changes", "ops", dict(day=0, criticality=4)),
            ("/tokens", "ops", dict(role="feed", day=0, token=token())),
            ("/releases", "feed", dict(pkg("1.2.3"), day=0)), ("/plans", "ops", dict(day=0, slots=1))
        ]:
            for key in [None, "", "a" * 201]:
                self.call("POST", path, role, json.dumps(data), INVALID, key)
        for data in [dict(day=d, slots=0) for d in (False, -1, 1.0, "0")] + [
                dict(day=0, slots=s) for s in [True, 1001, -1]]:
            self.post("/plans", data, status=INVALID)
        self.assertEqual(self.plan(0, 0, "k" * 200), [])
        self.assertEqual(self.plan(10**25, 1000), [])

    def test_exposure_lifecycle_and_summary(self):
        self.publish(spans=[(None, "1.1.0"), ("1.0.0", "1.2.0"), ("1.10.0", None)])
        self.post("/advisories", advisory(), "feed", (409, "already_exists"))
        self.release("1.0.0", "1.2.0", "1.10.0")
        self.assertIsNone(self.get("/deployments/d1", "a")["deployment"]["last_scan_day"])
        self.scan(1, pkg("1.0.0"))
        self.scan(2, pkg("1.10.0"))
        self.post("/advisories/a/exploited", {"day": 8}, "feed")
        self.post("/advisories/a/exploited", {"day": 9}, "feed", (409, "already_exploited"))
        self.assertEqual(self.get("/advisories/a")["advisory"]["exploited_day"], 8)
        expected = dict(deployment_id="d1", advisory_id="a", package="p", version="1.10.0",
                        opened_day=1, fix_by=8, exploited=True, overdue=False)
        self.assertEqual(self.get("/exposures"), dict(exposures=[expected], has_more=False))
        self.assertEqual(self.get("/summary"), dict(day=8, open_exposures=1, overdue=0,
                                                    exploited_open=1, risk=2700))
        self.post("/deployments/d1/changes", dict(day=9, windows=[2]))
        self.assertEqual(self.get("/summary")["risk"], 13500)
        self.post("/deployments/d1/changes", dict(day=9, criticality=5))
        self.assertEqual(self.get("/summary")["risk"], 22500)
        self.assertEqual(self.get("/exposures")["exposures"], [dict(expected, overdue=True)])
        self.scan(10, pkg("1.2.0"))
        self.assertEqual(self.get("/summary")["open_exposures"], 0)
        self.scan(11, pkg("1.10.0"))
        self.assertEqual(self.get("/exposures")["exposures"][0]["fix_by"], 18)
        self.scan(12)
        self.assertEqual(self.get("/summary")["risk"], 0)

    def test_scope_deadlines_and_paging(self):
        self.release("1.0.0")
        for dep in ["d2", "d1"]:
            self.scan(0, pkg("1.0.0"), dep=dep)
        for i, severity in enumerate([39, 40, 69, 70, 89, 90]):
            self.publish(str(i), day=2, severity=severity)
        self.assertEqual([r["fix_by"] for r in self.get("/exposures", "a")["exposures"]],
                         [182, 92, 92, 32, 32, 9])
        page = self.get("/exposures?after=d1%2F4&limit=2")
        self.assertEqual([(e["deployment_id"], e["advisory_id"]) for e in page["exposures"]],
                         [("d1", "5"), ("d2", "0")])
        self.assertTrue(page["has_more"])
        self.assertFalse(self.get("/exposures?deployment_id=d2&after=d2/4&limit=1")["has_more"])
        for arg in ["limit=0", "limit=-1", "limit=501", "limit=1.2", "after=d", "after=/a", "after=x/y/z"]:
            self.get("/exposures?" + arg, "ops", INVALID)
        for path in ["/deployments/d2", "/exposures?deployment_id=d2", "/exposures?deployment_id=none"]:
            self.get(path, "a", MISSING)
        for path in ["/summary", "/advisories/0"]:
            self.get(path, "a", FORBIDDEN)
        self.get("/exposures", "feed", FORBIDDEN)
        self.get("/deployments/d1", "scanner", FORBIDDEN)

    def test_greedy_plan(self):
        self.release("1.11.0", "1.9.0", "1.10.0", "1.8.0", "2.0.0")
        self.release("1.0.0", "1.1.0", name="b")
        self.publish("Y", severity=95, spans=[(None, "2.0.0")])
        self.publish("A", severity=95, spans=[(None, "1.9.0"), ("1.9.0", "1.10.0")])
        self.publish("B", severity=0, name="b", spans=[(None, "1.1.0")])
        self.publish("C", severity=100, spans=[(None, None)])
        for dep in ("d2", "d1"):
            result = self.scan(0, pkg("1.8.0"), pkg("1.0.0", "b"), dep=dep)
            self.assertEqual(result["deployment"]["packages"], [pkg("1.0.0", "b"), pkg("1.8.0")])
        self.scan(0, pkg("1.8.0"), pkg("1.8.0"), status=INVALID)
        self.scan(0, pkg("1.9.0"), pkg("2.2.0", "b"), status=UNKNOWN)
        first = dict(pkg("1.10.0"), deployment_id="d1")
        second = dict(first, deployment_id="d2")
        self.assertEqual(self.plan(0, 1), [first])
        self.post("/plans", dict(day=0, slots=1), status=(409, "already_planned"))
        self.assertEqual(self.plan(1, 50), [])
        self.post("/deployments/d2/changes", {"day": 2}, status=INVALID)
        self.post("/deployments/d2/changes", dict(day=2, criticality=4, windows=[0, 2]))
        self.assertEqual(self.plan(2, 1), [second])
        self.assertEqual(self.plan(7, 10), [second, first, dict(pkg("1.1.0", "b"), deployment_id="d1"),
                                           dict(pkg("1.1.0", "b"), deployment_id="d2")])
        self.assertEqual(self.get("/deployments/d1"), result)

    def test_plan_refreshes_at_deadlines_and_writes(self):
        self.release("1.0.0")
        self.publish("A", severity=90)
        self.scan(0, pkg("1.0.0"))
        self.post("/deployments/d1/changes", dict(day=0, windows=list(range(7))))
        self.assertEqual(self.plan(0, 1), [])
        self.release("3.0.0", day=1)
        self.assertEqual(self.plan(1, 1)[0]["version"], "3.0.0")
        self.release("2.0.0", day=2)
        self.publish("B", day=2, severity=100, spans=[(None, "3.0.0")])
        self.post("/_test/import", self.get("/_test/export", None), None, 204)
        self.assertEqual(self.plan(7, 1)[0]["version"], "3.0.0")
        self.assertEqual(self.plan(8, 1)[0]["version"], "2.0.0")
        self.post("/advisories/B/exploited", {"day": 9}, "feed")
        self.assertEqual(self.plan(9, 1)[0]["version"], "3.0.0")
        self.scan(10)
        self.assertEqual(self.plan(10, 1), [])

    def test_rotation_refusals_and_transfer(self):
        for extra in [{}, {"role": "ops"}, {"role": "feed", "team_id": "a"}]:
            self.post("/tokens", dict(extra, token=token(), day=0), status=INVALID)
        self.post("/tokens", dict(team_id="unknown", token=token(), day=0), status=MISSING)
        self.scan(0, pkg("1.0.0"), status=UNKNOWN, key="k")
        release = dict(pkg("1.0.0"), day=1)
        self.post("/releases", release, "feed", 201, "k")
        self.post("/advisories", advisory(day=1), "feed", REUSE, "k")
        self.publish(day=1)
        original = self.scan(1, pkg("1.0.0"), key="old")
        self.post("/deployments/d1/changes", dict(day=2, criticality=4))
        self.post("/advisories/a/exploited", dict(day=2), "feed")
        self.release("2.0.0", day=2)
        planned = self.plan(7, 1, "k")
        retired = self.tokens.copy()
        for role in ("a", "scanner", "feed"):
            target = {"team_id": role} if role == "a" else {"role": role}
            target["day"] = 8
            new = token()
            self.assertEqual(self.post("/tokens", dict(target, token=new)), {"token": target})
            self.get("/exposures", role, AUTH)
            self.tokens[role] = new
        before = [self.get(path) for path in ["/summary", "/exposures", "/deployments/d1"]]
        exported = self.get("/_test/export", None)
        self.post("/_test/reset", self.reset, None, 204)
        self.post("/_test/import", exported, None, 204)
        for bad in [{}, dict(exported, sha256="bad"), dict(exported, extra=1),
                    dict(exported, exposure_v1="!!!")]:
            self.post("/_test/import", bad, None, INVALID)
        self.assertEqual(self.get("/_test/export", None), exported)
        self.stop()
        self.start()
        self.assertEqual(before, [self.get(path) for path in ["/summary", "/exposures", "/deployments/d1"]])
        self.assertEqual(self.get("/deployments/d1", "a"), before[-1])
        self.assertEqual(self.plan(7, 1, "k"), planned)
        self.assertEqual(self.scan(1, pkg("1.0.0"), key="old"), original)
        self.scan(0, pkg("1.0.0"), status=UNKNOWN, key="k")
        self.scan(1, pkg("1.0.0"), dep="d2", status=REUSE, key="old")
        self.post("/releases", dict(reversed(list(release.items()))), "feed", 201, "k")
        for previous in retired.values():
            self.post("/tokens", dict(role="feed", day=9, token=previous), status=(409, "token_taken"))
        self.scan(8, pkg("2.0.0"))
        self.assertEqual(self.get("/summary")["open_exposures"], 0)

    def test_fifty_concurrent_writers(self):
        barrier = threading.Barrier(50)

        def submit(i):
            barrier.wait(timeout=5)
            key = "shared" if i < 25 else str(i)
            return self.post("/plans", {"day": 5, "slots": 1},
                             status={201: 201, 409: (409, "already_planned")}, key=key)

        with ThreadPoolExecutor(max_workers=50) as pool:
            replies = list(pool.map(submit, range(50)))
        self.assertTrue(all(r == replies[0] for r in replies[:25]))
        self.assertEqual(sum("plan" in r for r in replies[24:]), 1)
        self.stop()
        self.start()
        for i in range(24, 50):
            status = 201 if "plan" in replies[i] else (409, "already_planned")
            self.assertEqual(self.post("/plans", dict(day=5, slots=1), status=status,
                                       key="shared" if i == 24 else str(i)), replies[i])

    def test_restart_reuses_verified_decisions(self):
        self.release("1.0.0", "3.0.0")
        self.publish()
        self.scan(0, pkg("1.0.0"))
        first = self.plan(0, 1, "first")
        self.assertEqual(first, [dict(pkg("3.0.0"), deployment_id="d1")])
        self.post("/plans", dict(day=0, slots=1), status=(409, "already_planned"), key="refused")
        self.release("2.0.0", day=1)
        self.assertEqual(self.plan(1, 1, "empty"), [])
        latest = self.plan(7, 1, "latest")
        self.assertEqual(latest, [dict(pkg("2.0.0"), deployment_id="d1")])
        doc = self.get("/_test/export", None)
        _, events = restore(doc)
        with patch.object(Fleet, "plan", side_effect=AssertionError("recomputed a committed plan")):
            fleet = replay(events, verify_plans=False)
        for key, day, choices in [("first", 0, first), ("empty", 1, []), ("latest", 7, latest)]:
            self.assertEqual(fleet.replies["ops", key][2],
                             (201, encode(dict(plan=dict(day=day, slots=1, upgrades=choices)))))
        # Reject a semantically invalid decision even with a fresh checksum.
        event = parse(events[-1])
        event[4][0]["version"] = "1.0.0"
        self.post("/_test/import", parse(snapshot(events[:-1] + [encode(event)])), None, INVALID)
        self.assertEqual(self.get("/_test/export", None), doc)
        # Legacy events contained only the request.
        old = parse(snapshot(events[:-1] + [encode(event[:4])]))
        self.post("/_test/import", old, None, 204)
        self.assertEqual(self.plan(7, 1, "latest"), latest)
        self.post("/_test/import", doc, None, 204)
        self.stop()
        self.start()
        self.assertEqual(self.plan(0, 1, "first"), first)
        self.assertEqual(self.plan(7, 1, "latest"), latest)
        self.post("/plans", dict(day=0, slots=1), status=(409, "already_planned"), key="refused")
        self.post("/plans", dict(day=7, slots=0), status=REUSE, key="latest")
        self.assertEqual(self.plan(14, 1), latest)

    def test_reject_changed_plan_history(self):
        seed = dict(self.reset, deployments=[
            dict(deployment_id=d, team_id="a", criticality=3, windows=list(range(7)))
            for d in ("d10", "d2")])
        self.post("/_test/reset", seed, None, 204)
        for name in ("p", "q"):
            self.release("1.9.0", "1.10.0", "1.11.0", "2.0.0", name=name)
        for dep in ("d10", "d2"):
            self.scan(0, pkg("1.9.0"), pkg("1.9.0", "q"), dep=dep)
        span = [("1.9.0", "1.11.0")]
        self.publish("A10", name="q", severity=90, spans=span)
        self.publish("A2", day=1, severity=100, spans=span)
        choice = dict(pkg("1.11.0"), deployment_id="d10")
        self.assertEqual(self.plan(7, 1, "seven"), [choice])
        original = self.get("/_test/export", None)
        _, events = restore(original)
        self.assertEqual(self.plan(8, 1, "eight"), [dict(choice, package="q")])
        both = self.plan(9, 2, "nine")
        self.assertEqual(both, [choice, dict(choice, deployment_id="d2")])
        state = self.get("/_test/export", None)
        summary = self.get("/summary")
        self.assertEqual((summary["day"], summary["risk"]), (9, 5700))
        _, current = restore(state)
        # Recompute the envelope checksum as a producer would. The policy
        # must still reject missing, vulnerable, nonminimal or misranked rows.
        cases = [
            (events, [dict(choice, version="1.9.0")]),
            (events, []),
            (events, [dict(choice, version="1.10.0")]),
            (events, [dict(choice, version="2.0.0")]),
            (events, [dict(choice, deployment_id="d2")]),
            (events, [dict(choice, package="q")]),
            (current, both[:1]),
            (current, both[::-1]),
        ]
        for history, replacements in cases:
            with self.subTest(choices=replacements):
                event = parse(history[-1])
                event[4] = replacements
                altered = parse(snapshot(history[:-1] + [encode(event)]))
                self.post("/_test/import", altered, None, INVALID)
                self.assertEqual(self.get("/summary"), summary)
                self.assertEqual(self.plan(7, 1, "seven"), [choice])
                self.assertEqual(self.plan(9, 2, "nine"), both)
                self.assertEqual(self.get("/_test/export", None), state)
        self.stop()
        self.start()
        self.assertEqual(self.get("/summary"), summary)
        self.assertEqual(self.plan(7, 1, "seven"), [choice])
        self.post("/_test/import", original, None, 204)
        self.assertEqual(self.get("/summary")["risk"], 1140)
        self.assertEqual(self.plan(7, 1, "seven"), [choice])
        self.assertEqual(self.plan(8, 1, "eight"), [dict(choice, package="q")])
        self.assertEqual(self.plan(9, 2, "nine"), both)
        self.assertEqual(self.get("/summary"), summary)

    def test_daily_flags_import(self):
        seed = dict(self.reset, teams=self.reset["teams"][:1], deployments=[
            dict(deployment_id=f"d{i}", team_id="a", criticality=3, windows=list(range(7)))
            for i in range(300)])
        self.post("/_test/reset", seed, None, 204)
        self.release("1.0.0")
        for i in range(600):
            body = dict(advisory(f"a{i}", spans=[(None, None)]), likelihood=100)
            self.post("/advisories", body, "feed", 201)
        for dep in seed["deployments"]:
            self.scan(0, pkg("1.0.0"), dep=dep["deployment_id"])
        for day in range(180):
            self.post(f"/advisories/a{day}/exploited", dict(day=day), "feed")
            self.assertEqual(self.plan(day, 1, f"plan-{day}"), [])
        expected = dict(day=179, open_exposures=180000, overdue=180000,
                        exploited_open=54000, risk=(126000 + 54000 * 10) * 3 * 90 * 5)
        self.assertEqual(self.get("/summary"), expected)
        document = self.get("/_test/export", None)
        start = perf_counter()
        self.post("/_test/import", document, None, 204)
        elapsed = perf_counter() - start
        print(f"Daily flags, 180,000 open exposures, HTTP import {elapsed:.3f}s")
        self.assertEqual(self.get("/summary"), expected)
        for day in range(180):
            self.assertEqual(self.plan(day, 1, f"plan-{day}"), [])
        self.assertLess(elapsed, 10)
