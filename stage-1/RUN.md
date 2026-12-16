# Exposure Stage 1

From `stage-1/`, build and start with Docker.

```sh
docker build -t exposure-stage1 . && docker run --name exposure-stage1 -e PORT=8080 -p 127.0.0.1:8080:8080 --cpus=2 --memory=3g exposure-stage1
```

Check readiness with `curl -i http://127.0.0.1:8080/health`. Initialize through
`POST /_test/reset` with the Stage 1 teams, deployments and newly generated
caller tokens. The public test endpoints are intended for an isolated test
network. The process runs as an unprivileged user with Python and SQLite from
the image. Startup and request handling require no external connections.

Use `docker restart exposure-stage1` to restart the same container. The SQLite
database and WAL under `/data` survive that restart. Removing the container
discards this disk. Use a named volume mounted at `/data` to retain it across
container replacement.

## Consistency and planning

One process serializes writes and reads of the fleet. After checking the
caller, route, body and retry key, it commits a canonical event in SQLite
with WAL and full synchronization before returning the result. Token values
become SHA-256 digests before storage. Request comparison ignores JSON
object order. Valid keyed refusals are events too. Recovery replays the
ordered log to rebuild open dates, token history, exact responses and plans.
Each accepted plan records its ordered choices with its request, including
empty plans. During import, the service recomputes each plan at its historical
position and requires the exact ordered choices before replacing live state.
A local restart reuses committed decisions. The retry digest covers only
the request. Older request-only plan events use the original ranking
algorithm during recovery.
Export carries the same log compressed with a checksum. Import checks
the format and checksum, validates and replays in isolation, then replaces
the old log in one transaction. The checksum detects corruption and does
not authenticate an external producer.

Planning uses the Stage 1 starting policy. For each eligible installed
package, keep its highest-ranked actionable exposure and the oldest safe
newer release for that advisory. Sort those winners by descending weight,
deployment ID and advisory ID and take up to the requested slots.
Only scans update installed versions.

## Checks

In WSL or Linux with Python 3.11 or newer, run one command at a time.

```sh
sh test.sh
python3 -B volume.py
```

The first runs HTTP tests on ephemeral ports with temporary databases,
including an abrupt kill, a 50-client race and a timed HTTP import after
180 daily exploitation flags and plans across 180,000 open exposures.
It checks rejection of missing, misordered or incorrect choices even after
the checksum is refreshed, and tests that local restart reuses decisions.
The second runs a serial
capacity check against the request handler and SQLite without the HTTP
transport, with 20 teams, 300 deployments, 100 packages, 3,000 releases,
600 advisories, 30 packages per deployment and 180 daily plans. It keeps
180,000 exposures open, flags a different advisory daily and checks the
leading upgrade in each 1,000-slot plan and risk before and after transfer.
It does not simulate the fleet applying those plans.
