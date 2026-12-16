"""Single writer. SQLite commits each event before its response can escape."""
from base64 import b64decode, b64encode
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
import threading
import zlib
from urllib.parse import urlsplit, unquote

from domain import Failure, Fleet, encode, require, validate, validate_reset


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def parse(raw):
    try:
        return json.loads(raw.decode(), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        require(False)


def replay(events, *, verify_plans):
    """Reconstruct mutable state and immutable reply bytes in original order."""
    if not events:
        return Fleet()
    seed = parse(events[0])
    validate_reset(seed, restoring=True)
    fleet = Fleet(seed)
    for raw in events[1:]:
        event = parse(raw)
        require(type(event) is list and len(event) in (4, 5))
        caller, key, path, obj = event[:4]
        require(type(caller) is str and caller in fleet.active)
        require(type(key) is str and 1 <= len(key) <= 200 and (caller, key) not in fleet.replies)
        require(type(path) is str and path.startswith("/"))
        action, target = fleet.route(caller, "POST", path)
        validate(action, obj, restoring=True)
        require(encode(event) == raw)
        upgrades = None
        request = raw
        if len(event) == 5:
            require(action == "plans")
            upgrades = event[4]
            # Imported records are untrusted even with a valid checksum.
            # Compare at this point in history, before applying later changes.
            if verify_plans:
                require(obj["day"] >= fleet.day and obj["day"] not in fleet.plans)
                require(upgrades == fleet.plan(obj["day"], obj["slots"]))
            request = encode(event[:4])
        fleet.apply(caller, key, path, action, target, obj, sha256(request).digest(), upgrades)
    return fleet


def snapshot(events):
    payload = zlib.compress(b"\n".join(events), 1)
    return encode({"exposure_v1": b64encode(payload).decode(), "sha256": sha256(payload).hexdigest()})


def restore(doc):
    try:
        require(type(doc) is dict and doc.keys() == {"exposure_v1", "sha256"})
        require(type(doc["exposure_v1"]) is str)
        data = b64decode(doc["exposure_v1"], validate=True)
        require(sha256(data).hexdigest() == doc["sha256"])
        inflater = zlib.decompressobj()
        raw = inflater.decompress(data)
        require(inflater.eof and not inflater.unused_data)
        events = raw.split(b"\n") if raw else []
        return replay(events, verify_plans=True), events
    except (Failure, ValueError, zlib.error, RecursionError):
        require(False)


class Store:
    def __init__(self, filename):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(filename, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, data BLOB)")
        self.events = [row[0] for row in self.db.execute("SELECT data FROM events ORDER BY id")]
        self.fleet = replay(self.events, verify_plans=False)

    def replace(self, fleet, events):
        with self.db:
            self.db.execute("DELETE FROM events")
            self.db.executemany("INSERT INTO events(data) VALUES (?)", ((row,) for row in events))
        self.fleet, self.events = fleet, events
        return 204, b""

    def request(self, method, url, headers, raw):
        parts = urlsplit(url)
        path = unquote(parts.path)
        if method == "GET" and path == "/health":
            return 200, b'{"status":"ok"}'
        if method == "GET" and path == "/_test/export":
            with self.lock:
                events = self.events.copy()
            return 200, snapshot(events)
        if method == "POST" and path == "/_test/import":
            fleet, events = restore(parse(raw))
            with self.lock:
                return self.replace(fleet, events)
        with self.lock:
            if method == "POST" and path == "/_test/reset":
                seed = parse(raw)
                validate_reset(seed)
                return self.replace(Fleet(seed), [encode(seed)])

            fleet = self.fleet
            caller = fleet.authenticate(headers.get("Authorization", ""))
            action, target = fleet.route(caller, method, path)
            missing = fleet.missing(caller, action, target)
            if method == "GET":
                if missing:
                    raise Failure(404, "not_found")
                require(not raw)
                return 200, encode(fleet.read(caller, action, target, parts.query))
            # A missing path takes precedence. If the write is otherwise
            # well formed, log its refusal too, since the ID may appear later.
            try:
                obj = parse(raw)
                validate(action, obj)
                key = headers.get("Idempotency-Key", "")
                require(1 <= len(key) <= 200 and len(headers.get_all("Idempotency-Key")) == 1)
            except Failure:
                if missing:
                    raise Failure(404, "not_found")
                raise
            request = [caller, key, path, obj]
            event = encode(request)
            fingerprint = sha256(event).digest()
            old = fleet.replies.get((caller, key))
            if old:
                if missing:
                    raise Failure(404, "not_found")
                if (path, fingerprint) != old[:2]:
                    raise Failure(409, "idempotency_key_reuse")
                return old[2]
            # Persist the decision atomically with the request. An empty list
            # is a real plan. Refusals still carry only their original request.
            upgrades = None
            if action == "plans" and obj["day"] >= fleet.day and obj["day"] not in fleet.plans:
                upgrades = fleet.plan(obj["day"], obj["slots"])
                event = encode([*request, upgrades])
            with self.db:
                self.db.execute("INSERT INTO events(data) VALUES (?)", (event,))
            self.events.append(event)
            return fleet.apply(caller, key, path, action, target, obj, fingerprint, upgrades)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def do_GET(self):
        try:
            length = self.headers.get("Content-Length", "0")
            require(length.isdecimal())
            raw = self.rfile.read(int(length))
            status, data = self.server.store.request(self.command, self.path, self.headers, raw)
        except Failure as error:
            status, obj = error.reply
            data = encode(obj)
        except (ValueError, RecursionError):
            status = 422
            data = encode(Failure(422, "validation_failed").reply[1])
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    do_POST = do_GET

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 128


if __name__ == "__main__":
    server = Server(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler)
    server.store = Store(os.environ.get("DATABASE", "exposure.db"))
    print(server.server_port, flush=True)
    server.serve_forever()
