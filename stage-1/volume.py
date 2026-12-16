"""Serial upper-volume exercise through the service boundary, without HTTP transport."""
from email.message import Message
from itertools import count
import json
from time import perf_counter
from tempfile import TemporaryDirectory

from domain import encode
from server import Store
from test_service import advisory, pkg, token


def check(store):
    tokens = {role: token() for role in ["feed", "scanner", "ops"]}
    sequence = count()
    slowest = {}

    def run(path, obj, status, role=None):
        headers = Message()
        if role:
            headers["Authorization"] = "Bearer " + tokens[role]
            headers["Idempotency-Key"] = str(next(sequence))
        raw = obj if isinstance(obj, bytes) else encode(obj) if obj else b""
        start = perf_counter()
        actual, result = store.request("POST" if raw else "GET", path, headers, raw)
        elapsed = perf_counter() - start
        assert actual == status, (path, actual)
        bound = 10 if path in ("/_test/reset", "/_test/import") else 1
        slowest[bound] = max(slowest.get(bound, (0, "")), (elapsed, path))
        return result

    seed = {role + "_token": value for role, value in tokens.items()}
    seed["teams"] = [dict(team_id=str(i), token=token()) for i in range(20)]
    seed["deployments"] = [dict(deployment_id=f"d{i}", team_id=str(i % 20),
                                criticality=5, windows=list(range(7))) for i in range(300)]
    run("/_test/reset", seed, 204)
    for i in range(100):
        for j in range(30):
            run("/releases", dict(pkg(f"{j}.0.0", str(i)), day=0), 201, "feed")
    for i in range(600):
        run("/advisories", advisory(f"A{599-i:03}", name=str(i % 30)), 201, "feed")
    for dep in seed["deployments"]:
        packages = [pkg("1.0.0", str(i)) for i in range(30)]
        run("/deployments/" + dep["deployment_id"] + "/scans", dict(day=0, packages=packages), 200, "scanner")
    for d in range(180):
        # The most recent flag wins the tie each day. Exercise recovery of
        # full, changing plans as well as the empty-plan HTTP regression.
        run(f"/advisories/A{599-d:03}/exploited", dict(day=d), 200, "feed")
        response = run("/plans", dict(day=d, slots=1000), 201, "ops")
        choices = json.loads(response)["plan"]["upgrades"]
        assert len(choices) == 1000
        assert choices[0] == dict(deployment_id="d0", package=str(d % 30), version="2.0.0")
    expected = encode(dict(day=179, open_exposures=180000, overdue=180000,
                           exploited_open=54000, risk=(126000 + 54000 * 10) * 5 * 90 * 5))
    assert run("/summary", None, 200, "ops") == expected
    document = run("/_test/export", None, 200)
    run("/_test/import", document, 204)
    assert run("/summary", None, 200, "ops") == expected
    for bound, (elapsed, path) in sorted(slowest.items()):
        print(f"{bound}s budget, slowest {path} {elapsed:.3f}s")
    assert all(elapsed < bound for bound, (elapsed, _) in slowest.items())


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        check(Store(folder + "/fleet.db"))
