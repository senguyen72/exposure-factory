# Exposure Stage 1 handoff

Developer tested **3b01e4e0cb26bcb17e2db1816942069308cce848** in `C:/dark-factory/band-work/result` against `PLAN.md` at `b6ff5087768818849277313416fa6254bbe62335`.
Reviewer owns the independent verdict for criteria 1–19. Use the same stage tree and reserve `s1-01` for independent evidence. The subsequent documentation commit adds only `HANDOFF.md`.

## Changed files

| File | Purpose |
| --- | --- |
| `stage-1/domain.py` | Validation, roles, scans, advisories, exposures, weights, token history and §14 planning |
| `stage-1/server.py` | HTTP transport, SQLite WAL, atomic log replacement, replay and transfer |
| `stage-1/Dockerfile`, `stage-1/.dockerignore` | Unprivileged, self-contained Python image |
| `stage-1/RUN.md` | Build, startup, persistence and checks |
| `stage-1/test.sh`, `stage-1/test_service.py` | HTTP suite, process kill and simultaneous writers |
| `stage-1/volume.py` | Serial capacity and import timing through the request handler |
| `stage-1/.gitattributes` | Linux checkout line endings for scripts and Dockerfile |

## Final checks

All ran one at a time in PowerShell from the result repository. `git diff --exit-code 3b01e4e0cb26bcb17e2db1816942069308cce848 -- stage-1` exited 0 with no output.

### HTTP suite

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && sh test.sh"
```

Exit 0

```text
test_abrupt_restart (test_service.Service.test_abrupt_restart) ... ok
test_exposure_lifecycle_and_summary (test_service.Service.test_exposure_lifecycle_and_summary) ... ok
test_fifty_concurrent_writers (test_service.Service.test_fifty_concurrent_writers) ... ok
test_greedy_plan (test_service.Service.test_greedy_plan) ... ok
test_path_refusal_survives_later_publication (test_service.Service.test_path_refusal_survives_later_publication) ... ok
test_plan_refreshes_at_deadlines_and_writes (test_service.Service.test_plan_refreshes_at_deadlines_and_writes) ... ok
test_reset_and_precedence (test_service.Service.test_reset_and_precedence) ... ok
test_rotation_refusals_and_transfer (test_service.Service.test_rotation_refusals_and_transfer) ... ok
test_scope_deadlines_and_paging (test_service.Service.test_scope_deadlines_and_paging) ... ok
test_types_bounds_and_keys (test_service.Service.test_types_bounds_and_keys) ... ok

----------------------------------------------------------------------
Ran 10 tests in 2.372s

OK
```

### Capacity

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B volume.py"
```

Exit 0

```text
1s budget, slowest /plans 0.132s
10s budget, slowest /_test/import 1.307s
```

This run uses 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 plans. It keeps 180,000 exposures open without applying upgrades and checks risk before and after import. The timing includes SQLite and excludes HTTP. The 50-client race and constrained offline startup are separate checks. Concurrent maximum-volume latency and all possible event histories remain unverified.

### Challenge harness

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-dev-02"
```

Exit 0

```text
building /mnt/c/dark-factory/band-work/result/stage-1 ...
  stage 1: pass  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-02/stage-1.log)
  stage 2: fail  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-02/stage-2.log)
highest contiguous stage: 1
claimed stage: 1 on the shipped checks
report: /mnt/c/dark-factory/band-work/checks/s1-dev-02/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

The Stage 1 log ended with `8 passed, 1 warning in 1.25s`. Pytest could not create its cache in the challenge checkout. The harness automatically reported the next stage. No later specification was opened or implemented.

### Clean offline startup

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && docker build --no-cache -q -t exposure-dev:stage1 ."
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
$cid = wsl -d Ubuntu -- docker run --rm -d --network none --cpus=2 --memory=3g -e PORT=18729 exposure-dev:stage1
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
try {
    wsl -d Ubuntu -- docker exec $cid python -c "import urllib.request as u; r=u.urlopen('http://127.0.0.1:18729/health'); print(r.status,r.read()); assert r.status==200"
    $code = $LASTEXITCODE
} finally {
    wsl -d Ubuntu -- docker stop -t 1 $cid
}
exit $code
```

Exit 0

```text
sha256:ed8229fbe861f787871ba62b7b29381166379b72f25abeb616e38d21075d26cf
200 b'{"status":"ok"}'
03ca19f4319f9eeaca81bae26d2a5ee6a58669975c9fcb1809b3c6a5b50c5d9b
```

## Earlier results and fixes

The initial recovery test failed before the service existed, then passed after a release survived SIGKILL and returned the original 201 on retry. An earlier `python3 -B volume.py` exited 1 with `10s budget, slowest /_test/import 21.149s`. Reusing rankings through the earliest deadline and invalidating them on writes removed redundant work. The HTTP suite caught a pre-publication retry returning 200 after an earlier 404. The log now retains that refusal.

Initial service commit `20a8b161a54cc6b0b070b41c3ec34678ddff0394` passed ten HTTP tests but the readiness response lacked the harness-specific payload.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-dev-01"
```

Exit 1

```text
harness could not complete: service did not serve 200 {'status':'ok'} at http://127.0.0.1:41849/health within 60s (last: 200 but body was '{}')
--- container logs (df-svc-c14ed7594d4f) ---
8080

building /mnt/c/dark-factory/band-work/result/stage-1 ...
highest contiguous stage: 0
claimed stage: none (a suite passed under 50% of its checks)
report: /mnt/c/dark-factory/band-work/checks/s1-dev-01/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

The regression assertion reproduced `AssertionError: {} != {'status': 'ok'}` with `python3 -B -m unittest test_service.Service.test_abrupt_restart` from `stage-1/` (exit 1). The tested revision returns the required payload. Invoking the same harness command on that revision exited 1 before testing with the following output.

```text
/mnt/c/dark-factory/band-work/checks/s1-dev-01 already exists; use a fresh output directory to preserve evidence
```

The passing run uses `s1-dev-02` to preserve both reports. Import validates a versioned, checksummed log before replacing state. The checksum detects accidental corruption and is not a signature. No remote is configured for this local repository.
