"""Stage 1 validation and deterministic state transitions."""
from bisect import bisect_left, bisect_right, insort
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json
import re
from urllib.parse import parse_qs


class Failure(Exception):
    def __init__(self, status, code):
        self.reply = status, {"error": {"code": code, "message": code.replace("_", " ")}}


def require(ok):
    if not ok:
        raise Failure(422, "validation_failed")


def fields(obj, required, optional=""):
    need = set(required.split())
    require(type(obj) is dict and need <= obj.keys() <= need.union(optional.split()))


def integer(n, lo=0, hi=None):
    require(type(n) is int and lo <= n and (hi is None or n <= hi))


def matches(s, pattern):
    require(type(s) is str and re.fullmatch(pattern, s))


def ident(s):
    matches(s, r"[A-Za-z0-9_.:-]{1,64}")


def version(s):
    require(type(s) is str)
    return numeric(s)


@lru_cache(8192)
def numeric(s):
    matches(s, r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
    return tuple(map(int, s.split(".")))


def package(obj):
    matches(obj["package"], r"[a-z0-9][a-z0-9-]{0,63}")


def attributes(obj):
    if "criticality" in obj:
        integer(obj["criticality"], 1, 5)
    if "windows" in obj:
        days = obj["windows"]
        require(type(days) is list and days)
        for d in days:
            integer(d, 0, 6)
        require(len(set(days)) == len(days))


def digest(value):
    require(type(value) is str and value)
    return sha256(value.encode()).hexdigest()


def protect(obj, key, restoring):
    if restoring:
        matches(obj[key], r"[0-9a-f]{64}")
    else:
        obj[key] = digest(obj[key])


def validate_reset(data, restoring=False):
    fields(data, "teams deployments feed_token scanner_token ops_token")
    tokens, teams, deployments = set(), set(), set()
    require(type(data["teams"]) is list and type(data["deployments"]) is list)
    for role in ("ops", "scanner", "feed"):
        protect(data, role + "_token", restoring)
        tokens.add(data[role + "_token"])
    for team in data["teams"]:
        fields(team, "team_id token")
        name = team["team_id"]
        ident(name)
        require(name not in teams)
        teams.add(name)
        protect(team, "token", restoring)
        tokens.add(team["token"])
    require(len(tokens) == 3 + len(teams))
    for dep in data["deployments"]:
        fields(dep, "deployment_id team_id criticality windows")
        name = dep["deployment_id"]
        ident(name)
        ident(dep["team_id"])
        require(name not in deployments and dep["team_id"] in teams)
        deployments.add(name)
        attributes(dep)


def validate(action, obj, restoring=False):
    require(type(obj) is dict and "day" in obj)
    integer(obj["day"])
    if action == "releases":
        fields(obj, "day package version")
        package(obj)
        version(obj["version"])
    elif action == "advisories":
        fields(obj, "day package advisory_id severity likelihood ranges")
        package(obj)
        ident(obj["advisory_id"])
        integer(obj["severity"], 0, 100)
        integer(obj["likelihood"], 0, 1000)
        require(type(obj["ranges"]) is list and 1 <= len(obj["ranges"]) <= 10)
        for span in obj["ranges"]:
            fields(span, "introduced fixed")
            lo, hi = span["introduced"], span["fixed"]
            if lo is not None:
                version(lo)
            if hi is not None:
                version(hi)
            if lo is not None and hi is not None:
                require(version(lo) < version(hi))
    elif action == "exploited":
        fields(obj, "day")
    elif action == "scans":
        fields(obj, "day packages")
        require(type(obj["packages"]) is list)
        names = set()
        for entry in obj["packages"]:
            fields(entry, "package version")
            package(entry)
            version(entry["version"])
            require(entry["package"] not in names)
            names.add(entry["package"])
    elif action == "changes":
        fields(obj, "day", "windows criticality")
        require(len(obj) > 1)
        attributes(obj)
    elif action == "tokens":
        fields(obj, "day token", "role team_id")
        require(len(obj) == 3)
        if "role" in obj:
            require(obj["role"] in ("feed", "scanner"))
        else:
            ident(obj["team_id"])
        protect(obj, "token", restoring)
    elif action == "plans":
        fields(obj, "day slots")
        integer(obj["slots"], 0, 1000)
    else:
        require(False)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


ROUTES = {
    ("POST", "releases"): ("feed",),
    ("POST", "advisories"): ("feed",),
    ("POST", "advisories", "exploited"): ("feed",),
    ("POST", "deployments", "scans"): ("scanner",),
    ("POST", "deployments", "changes"): ("ops",),
    ("POST", "tokens"): ("ops",),
    ("POST", "plans"): ("ops",),
    ("GET", "summary"): ("ops",),
    ("GET", "advisories"): ("ops",),
    ("GET", "deployments"): ("team", "ops"),
    ("GET", "exposures"): ("team", "ops"),
}


def deadline(severity):
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    return 90 if severity >= 40 else 180


class Fleet:
    def __init__(self, seed=None):
        self.day = 0
        self.callers = {}
        self.deployments = {}
        self.releases = {}
        self.replies = {}
        self.advisories = {}
        self.by_package = defaultdict(list)
        self.intervals = {}
        self.running = defaultdict(dict)
        self.opened = defaultdict(dict)
        self.plans = set()
        self.summary = None
        self.safe_versions = {}
        self.rankings = {}
        if seed:
            for role in ("feed", "scanner", "ops"):
                self.callers[seed[role + "_token"]] = role
            for team in seed["teams"]:
                self.callers[team["token"]] = "team/" + team["team_id"]
            for dep in seed["deployments"]:
                self.deployments[dep["deployment_id"]] = dict(dep, packages=[], last_scan_day=None)

        self.active = {caller: token for token, caller in self.callers.items()}
        self.used = set(self.callers)

    def authenticate(self, auth):
        caller = self.callers.get(digest(auth[7:])) if auth.startswith("Bearer ") and auth[7:] else None
        if not caller:
            raise Failure(401, "unauthenticated")
        return caller

    def visible(self, caller, name):
        dep = self.deployments.get(name)
        return dep and (not caller.startswith("team/") or caller == "team/" + dep["team_id"])

    def route(self, caller, method, path):
        parts = path[1:].split("/")
        resource = parts[0]
        needs_id = resource == "deployments" or (resource == "advisories" and
                                                 (method == "GET" or len(parts) > 1))
        route = (method, resource, *parts[2:]) if needs_id else (method, *parts)
        if route not in ROUTES or (needs_id and len(parts) != (2 if method == "GET" else 3)):
            raise Failure(404, "not_found")
        if caller.partition("/")[0] not in ROUTES[route]:
            raise Failure(403, "forbidden")
        target = parts[1] if needs_id else None
        return route[-1], target

    def missing(self, caller, action, target):
        if target is None:
            return False
        if action in ("advisories", "exploited"):
            return target not in self.advisories
        return not self.visible(caller, target)

    def apply(self, caller, key, path, action, target, obj, fingerprint, upgrades=None):
        # One log record determines both a state transition and its original reply.
        try:
            if self.missing(caller, action, target):
                raise Failure(404, "not_found")
            if obj["day"] < self.day:
                raise Failure(409, "stale_time")
            status, result = self.change(action, target, obj, upgrades)
            self.day = obj["day"]
            self.summary = None
        except Failure as error:
            status, result = error.reply
        reply = status, encode(result)
        self.replies[caller, key] = (path, fingerprint, reply)
        return reply

    def change(self, action, target, obj, upgrades):
        day = obj["day"]
        if action == "releases":
            versions = self.releases.setdefault(obj["package"], [])
            v = version(obj["version"])
            if v in versions:
                raise Failure(409, "already_released")
            insort(versions, v)
            self.safe_versions.pop(obj["package"], None)
            self.rankings.clear()
            return 201, {"release": obj}
        if action == "advisories":
            aid, name = obj["advisory_id"], obj["package"]
            if aid in self.advisories:
                raise Failure(409, "already_exists")
            advisory = dict(obj, published_day=day, exploited_day=None)
            del advisory["day"]
            self.advisories[aid] = advisory
            self.by_package[name].append(aid)
            self.intervals[aid] = [
                (numeric(s["introduced"]) if s["introduced"] else (),
                 numeric(s["fixed"]) if s["fixed"] else (10**9,))
                for s in obj["ranges"]
            ]
            for dep, installed in self.running.items():
                if name in installed and self.affected(aid, installed[name]):
                    self.opened[dep][aid] = day
                    self.rankings.pop(dep, None)
            return 201, {"advisory": advisory}
        if action == "exploited":
            advisory = self.advisories[target]
            if advisory["exploited_day"] is not None:
                raise Failure(409, "already_exploited")
            advisory["exploited_day"] = day
            self.rankings.clear()
            return 200, {"advisory": advisory}
        if action == "scans":
            self.scan(target, obj)
            return 200, {"deployment": self.deployments[target]}
        if action == "changes":
            dep = self.deployments[target]
            dep.update({k: v for k, v in obj.items() if k != "day"})
            self.rankings.pop(target, None)
            return 200, {"deployment": dep}
        if action == "tokens":
            owner = obj["role"] if "role" in obj else "team/" + obj["team_id"]
            if owner not in self.active:
                raise Failure(404, "not_found")
            token = obj["token"]
            if token in self.used:
                raise Failure(409, "token_taken")
            del self.callers[self.active[owner]]
            self.used.add(token)
            self.active[owner] = token
            self.callers[token] = owner
            return 200, {"token": {k: v for k, v in obj.items() if k != "token"}}
        if action == "plans":
            if day in self.plans:
                raise Failure(409, "already_planned")
            # Only legacy events lack the recorded decision on a successful plan.
            if upgrades is None:
                upgrades = self.plan(day, obj["slots"])
            self.plans.add(day)
            return 201, {"plan": dict(obj, upgrades=upgrades)}
        raise AssertionError(action)

    def affected(self, aid, v):
        return any(lo <= v < hi for lo, hi in self.intervals[aid])

    def scan(self, dep, obj):
        new = {e["package"]: numeric(e["version"]) for e in obj["packages"]}
        if any(v not in self.releases.get(p, ()) for p, v in new.items()):
            raise Failure(409, "unknown_release")
        old = self.running[dep]
        if new != old:
            self.rankings.pop(dep, None)
        for name in old.keys() | new.keys():
            if old.get(name) == new.get(name):
                continue
            for aid in self.by_package[name]:
                if name in new and self.affected(aid, new[name]):
                    self.opened[dep].setdefault(aid, obj["day"])
                else:
                    self.opened[dep].pop(aid, None)
        self.running[dep] = new
        self.deployments[dep].update(last_scan_day=obj["day"],
                                     packages=sorted(obj["packages"], key=lambda e: e["package"]))

    def read(self, caller, action, target, query):
        if action == "deployments":
            return {"deployment": self.deployments[target]}
        if action == "advisories":
            return {"advisory": self.advisories[target]}
        if action == "summary":
            if self.summary is None:
                self.summary = self.summarize()
            return self.summary
        params = parse_qs(query, keep_blank_values=True)
        require(all(len(values) == 1 for values in params.values()))
        limit = params.get("limit", ["100"])[0]
        matches(limit, r"[0-9]+")
        limit = int(limit)
        integer(limit, 1, 500)
        after = ("", "")
        if "after" in params:
            after = tuple(params["after"][0].split("/"))
            require(len(after) == 2)
            for part in after:
                ident(part)
        names = sorted(self.opened)
        if "deployment_id" in params:
            names = params["deployment_id"]
            if not self.visible(caller, names[0]):
                raise Failure(404, "not_found")
        rows = []
        for dep in names:
            if dep < after[0] or not self.visible(caller, dep):
                continue
            for aid in sorted(self.opened.get(dep, {})):
                if (dep, aid) <= after:
                    continue
                if len(rows) == limit:
                    return {"exposures": rows, "has_more": True}
                adv = self.advisories[aid]
                opened = self.opened[dep][aid]
                due = opened + deadline(adv["severity"])
                name = adv["package"]
                rows.append(dict(deployment_id=dep, advisory_id=aid, package=name,
                                 version=".".join(map(str, self.running[dep][name])),
                                 opened_day=opened, fix_by=due, overdue=self.day > due,
                                 exploited=adv["exploited_day"] is not None))
        return {"exposures": rows, "has_more": False}

    @staticmethod
    def weight(adv, criticality, overdue):
        return (criticality * adv["severity"] * (5 if overdue else 1)
                * (10 if adv["exploited_day"] is not None else 1))

    def summarize(self):
        total = late = exploited = risk = 0
        for dep, rows in self.opened.items():
            total += len(rows)
            criticality = self.deployments[dep]["criticality"]
            for aid, opened in rows.items():
                adv = self.advisories[aid]
                overdue = self.day > opened + deadline(adv["severity"])
                late += overdue
                exploited += adv["exploited_day"] is not None
                risk += self.weight(adv, criticality, overdue)
        return dict(day=self.day, open_exposures=total, overdue=late,
                    exploited_open=exploited, risk=risk)

    def upgrade(self, name, aid, current):
        # A whole fleet may share the same installed version. Cache by package
        # until the next release, skipping entire vulnerable intervals at once.
        cache = self.safe_versions.setdefault(name, {})
        key = aid, current
        if key not in cache:
            versions = self.releases[name]
            i = bisect_right(versions, current)
            while i < len(versions):
                v = versions[i]
                end = max((hi for lo, hi in self.intervals[aid] if lo <= v < hi), default=None)
                if end is None:
                    break
                i = bisect_left(versions, end, i + 1)
            cache[key] = versions[i] if i < len(versions) else None
        return cache[key]

    def ranked_pairs(self, dep, day):
        # Request days never decrease. Between writes, the first deadline
        # crossing is the earliest a deployment's ranking can change.
        if dep in self.rankings:
            until, pairs = self.rankings[dep]
            if until is None or day <= until:
                return pairs
        criticality = self.deployments[dep]["criticality"]
        best = {}
        until = None
        for aid, opened in self.opened[dep].items():
            adv = self.advisories[aid]
            name = adv["package"]
            due = opened + deadline(adv["severity"])
            if due >= day and (until is None or due < until):
                until = due
            rank = (-self.weight(adv, criticality, day > due), dep, aid)
            if name in best and best[name][:3] <= rank:
                continue
            v = self.upgrade(name, aid, self.running[dep][name])
            if v is not None:
                best[name] = (*rank, name, v)
        pairs = list(best.values())
        self.rankings[dep] = until, pairs
        return pairs

    def validate_decision(self, obj, upgrades):
        """Check recorded choices against the fleet at the time of the plan."""
        day = obj["day"]
        require(day >= self.day and day not in self.plans)
        require(type(upgrades) is list and len(upgrades) <= obj["slots"])
        seen = set()
        for row in upgrades:
            fields(row, "deployment_id package version")
            dep, name = row["deployment_id"], row["package"]
            ident(dep)
            package(row)
            v = version(row["version"])
            require((dep, name) not in seen)
            seen.add((dep, name))
            require(dep in self.deployments and day % 7 in self.deployments[dep]["windows"])
            current = self.running.get(dep, {}).get(name)
            require(current is not None and v > current and v in self.releases[name])

    def plan(self, day, slots):
        if not slots:
            return []
        candidates = []
        for dep in self.opened:
            record = self.deployments[dep]
            if day % 7 not in record["windows"]:
                continue
            # No exposure can be closed when all installed versions are the latest.
            if not any(self.releases[name][-1] > v for name, v in self.running[dep].items()):
                continue
            # The best actionable advisory per installed package is the only
            # one for this pair that could survive the global greedy ordering.
            candidates.extend(self.ranked_pairs(dep, day))
        return [dict(deployment_id=dep, package=name, version=".".join(map(str, v)))
                for _, dep, _, name, v in sorted(candidates)[:slots]]
