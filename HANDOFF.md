# Exposure Stage 1 handoff

## Round 3 · Criterion 18 correction

Developer tested **816348153a3ea687f1d00085532f46102e64adea** against `PLAN.md` revision `0f76a9acd7e2d9ac7b47b65b9a4112afad07a1df`. Reviewer owns the independent recheck using a fresh harness directory such as `s1-03`.

| Changed file | Correction |
| --- | --- |
| `stage-1/server.py` | Import compares the entire ordered choice list with the policy result immediately before each historical plan. Local restarts reuse the committed decisions. |
| `stage-1/domain.py` | Update the affected ranking when an advisory is flagged instead of discarding every deployment's ranking. Rebuild expired rankings when a deadline passes. |
| `stage-1/test_service.py` | Recompute the checksum after altering historical choices. Verify unchanged live export, summary and plan retries after rejection, plus restart and a valid restore across both deadlines. |
| `stage-1/volume.py` | Change the top-ranked package every day using a new exploitation flag and verify 180 full plans of 1,000 choices each. |
| `stage-1/RUN.md` | Explain import verification, local recovery and updated checks. |

### Reproduction on 7816ad659c1c1e44f22b2bf7344f5ff6665fe630

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B -m unittest -v test_service.Service.test_reject_changed_plan_history"
```

Exit 1. Output excerpts with repeated traces omitted.

```text
test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) ...
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'package': 'p', 'version': '1.10.0', 'deployment_id': 'd10'}]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'package': 'p', 'version': '2.0.0', 'deployment_id': 'd10'}]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'package': 'p', 'version': '1.11.0', 'deployment_id': 'd2'}]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'package': 'q', 'version': '1.11.0', 'deployment_id': 'd10'}]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'deployment_id': 'd10', 'package': 'p', 'version': '1.11.0'}]) ... FAIL
  test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) (choices=[{'deployment_id': 'd2', 'package': 'p', 'version': '1.11.0'}, {'deployment_id': 'd10', 'package': 'p', 'version': '1.11.0'}]) ... FAIL
AssertionError: 204 != 422 : ('/_test/import', None)
Ran 1 test in 0.327s

FAILED (failures=7)
```

### Results on the corrected revision

The HTTP test checks 422 `validation_failed` for all seven changed plans and the existing 1.9.0 control. Rejection preserved day 9 risk 5,700 and both original replies. The original export returned 204 and restored day 7 risk 1,140. Plans on days 8 and 9 then repeated the expected ordering.

Commands ran serially from the result repository. `git diff --exit-code 816348153a3ea687f1d00085532f46102e64adea -- stage-1` exited 0 with no output.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && sh test.sh"
```

Exit 0

```text
test_abrupt_restart (test_service.Service.test_abrupt_restart) ... ok
test_daily_flags_import (test_service.Service.test_daily_flags_import) ... ok
test_exposure_lifecycle_and_summary (test_service.Service.test_exposure_lifecycle_and_summary) ... ok
test_fifty_concurrent_writers (test_service.Service.test_fifty_concurrent_writers) ... ok
test_greedy_plan (test_service.Service.test_greedy_plan) ... ok
test_path_refusal_survives_later_publication (test_service.Service.test_path_refusal_survives_later_publication) ... ok
test_plan_refreshes_at_deadlines_and_writes (test_service.Service.test_plan_refreshes_at_deadlines_and_writes) ... ok
test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) ... ok
test_reset_and_precedence (test_service.Service.test_reset_and_precedence) ... ok
test_restart_reuses_verified_decisions (test_service.Service.test_restart_reuses_verified_decisions) ... ok
test_rotation_refusals_and_transfer (test_service.Service.test_rotation_refusals_and_transfer) ... ok
test_scope_deadlines_and_paging (test_service.Service.test_scope_deadlines_and_paging) ... ok
test_types_bounds_and_keys (test_service.Service.test_types_bounds_and_keys) ... ok

----------------------------------------------------------------------
Ran 13 tests in 6.028s

OK
Daily flags, 180,000 open exposures, HTTP import 0.204s
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B volume.py"
```

Exit 0

```text
1s budget, slowest /plans 0.257s
10s budget, slowest /_test/import 2.415s
```

The volume timings include persistence and exclude HTTP. The separate daily-flag test used HTTP. Combined maximum fleet volume with 50 simultaneous clients remains unmeasured.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-dev-04"
```

Exit 0

```text
building /mnt/c/dark-factory/band-work/result/stage-1 ...
  stage 1: pass  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-04/stage-1.log)
  stage 2: fail  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-04/stage-2.log)
highest contiguous stage: 1
claimed stage: 1 on the shipped checks
report: /mnt/c/dark-factory/band-work/checks/s1-dev-04/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

Stage 1 log ended with `8 passed, 1 warning in 1.42s`. The harness automatically probes the next stage.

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
sha256:50ee261f3840bcc6cf5056749aa371c9f863f58293de2f08876fa1d930ca75fe
200 b'{"status":"ok"}'
487c47c791eb7b51f4cb2fb62bcaf981e5f35871dc2f8fe0420a70d974480e83
```

```powershell
wsl -d Ubuntu -- docker run --rm --network none --cpus=2 --memory=3g --mount type=bind,source=/mnt/c/dark-factory/band-work/result/stage-1/test_service.py,target=/app/test_service.py,readonly exposure-dev:stage1 python -B -m unittest -v test_service
```

Exit 0

```text
test_abrupt_restart (test_service.Service.test_abrupt_restart) ... ok
test_daily_flags_import (test_service.Service.test_daily_flags_import) ... ok
test_exposure_lifecycle_and_summary (test_service.Service.test_exposure_lifecycle_and_summary) ... ok
test_fifty_concurrent_writers (test_service.Service.test_fifty_concurrent_writers) ... ok
test_greedy_plan (test_service.Service.test_greedy_plan) ... ok
test_path_refusal_survives_later_publication (test_service.Service.test_path_refusal_survives_later_publication) ... ok
test_plan_refreshes_at_deadlines_and_writes (test_service.Service.test_plan_refreshes_at_deadlines_and_writes) ... ok
test_reject_changed_plan_history (test_service.Service.test_reject_changed_plan_history) ... ok
test_reset_and_precedence (test_service.Service.test_reset_and_precedence) ... ok
test_restart_reuses_verified_decisions (test_service.Service.test_restart_reuses_verified_decisions) ... ok
test_rotation_refusals_and_transfer (test_service.Service.test_rotation_refusals_and_transfer) ... ok
test_scope_deadlines_and_paging (test_service.Service.test_scope_deadlines_and_paging) ... ok
test_types_bounds_and_keys (test_service.Service.test_types_bounds_and_keys) ... ok

----------------------------------------------------------------------
Ran 13 tests in 21.345s

OK
Daily flags, 180,000 open exposures, HTTP import 0.264s
```

The constrained image used its own service code with the tests mounted read-only. The original daily-flag case returned 204 in 0.264s and preserved the summary and all 180 replies. Independent verification is outstanding.

---

## Round 2 · Criterion 2 correction (superseded)

Tested service commit **7816ad659c1c1e44f22b2bf7344f5ff6665fe630** against `PLAN.md` revision `523c180f9e1b7d0fde311a613c8b8d101a7adb08`. Reviewer has the independent recheck. Preserve the first review and use a fresh harness directory such as `s1-02`.

| Changed file | Correction |
| --- | --- |
| `stage-1/server.py` | Commit the selected upgrades in the same SQLite event as the accepted plan. Keep the retry fingerprint over the request alone. |
| `stage-1/domain.py` | Check stored choices against slots, uniqueness, windows, installed versions and releases. Skip ranking when no installed version can be upgraded. |
| `stage-1/test_service.py` | Time the daily flag case over HTTP, retry all 180 plans, check nonempty and refused retries, reject a changed decision atomically and test deadlines after import. |
| `stage-1/RUN.md` | Document decision recovery and regression coverage. |

The corrected service restores each new plan in work proportional to its recorded choices. A test disables the planner during restoration to catch any recomputation. Legacy request-only plans still require ranking and have no general timing guarantee. The combined 50-client and maximum-volume workload remains unmeasured.

### Before the fix

Ran the new regression against the original service tree at `3b01e4e0cb26bcb17e2db1816942069308cce848`. Exploitation flags cleared the ranking cache on all 180 days. The summary and retries matched, but import exceeded ten seconds.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B -m unittest -v test_service.Service.test_daily_flags_import"
```

Exit 1

```text
test_daily_flags_import (test_service.Service.test_daily_flags_import) ... FAIL

======================================================================
FAIL: test_daily_flags_import (test_service.Service.test_daily_flags_import)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/mnt/c/dark-factory/band-work/result/stage-1/test_service.py", line 375, in test_daily_flags_import
    self.assertLess(elapsed, 10)
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^
AssertionError: 25.67410150499927 not less than 10

----------------------------------------------------------------------
Ran 1 test in 49.059s

FAILED (failures=1)
Daily flags, 180,000 open exposures, HTTP import 25.674s
```

### Committed revision · serial checks

`git diff --exit-code 7816ad659c1c1e44f22b2bf7344f5ff6665fe630 -- stage-1` exited 0 without output. All commands below ran in sequence from the result repository.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && sh test.sh"
```

Exit 0

```text
test_abrupt_restart (test_service.Service.test_abrupt_restart) ... ok
test_daily_flags_import (test_service.Service.test_daily_flags_import) ... ok
test_exposure_lifecycle_and_summary (test_service.Service.test_exposure_lifecycle_and_summary) ... ok
test_fifty_concurrent_writers (test_service.Service.test_fifty_concurrent_writers) ... ok
test_greedy_plan (test_service.Service.test_greedy_plan) ... ok
test_path_refusal_survives_later_publication (test_service.Service.test_path_refusal_survives_later_publication) ... ok
test_plan_refreshes_at_deadlines_and_writes (test_service.Service.test_plan_refreshes_at_deadlines_and_writes) ... ok
test_recover_decisions_without_running_planner (test_service.Service.test_recover_decisions_without_running_planner) ... ok
test_reset_and_precedence (test_service.Service.test_reset_and_precedence) ... ok
test_rotation_refusals_and_transfer (test_service.Service.test_rotation_refusals_and_transfer) ... ok
test_scope_deadlines_and_paging (test_service.Service.test_scope_deadlines_and_paging) ... ok
test_types_bounds_and_keys (test_service.Service.test_types_bounds_and_keys) ... ok
Daily flags, 180,000 open exposures, HTTP import 0.151s

----------------------------------------------------------------------
Ran 12 tests in 4.179s

OK
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B volume.py"
```

Exit 0

```text
1s budget, slowest /plans 0.127s
10s budget, slowest /_test/import 1.396s
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-dev-03"
```

Exit 0

```text
building /mnt/c/dark-factory/band-work/result/stage-1 ...
  stage 1: pass  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-03/stage-1.log)
  stage 2: fail  (log: /mnt/c/dark-factory/band-work/checks/s1-dev-03/stage-2.log)
highest contiguous stage: 1
claimed stage: 1 on the shipped checks
report: /mnt/c/dark-factory/band-work/checks/s1-dev-03/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

The Stage 1 log ended with `8 passed, 1 warning in 1.37s`. The harness also probes the next stage automatically.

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
sha256:9444537523261e01eec6b5dab44ce19740662c34e55fad738df5fc07e19fab82
200 b'{"status":"ok"}'
97735c0fd4a203d49ac8bceb14810ce8fb1ddd5845c762a66e9f435112ae65d3
```

### Offline image · 2 vCPU and 3 GiB

The service came from the clean image. Only the test module was mounted read-only. The timed request returned 204 for the service's own export with 180,000 open exposures, 54,000 exploited exposures and risk 899,100,000. The suite checked the summary before and after and every original daily plan reply.

```powershell
wsl -d Ubuntu -- docker run --rm --network none --cpus=2 --memory=3g --mount type=bind,source=/mnt/c/dark-factory/band-work/result/stage-1/test_service.py,target=/app/test_service.py,readonly exposure-dev:stage1 python -B -m unittest -v test_service
```

Exit 0

```text
test_abrupt_restart (test_service.Service.test_abrupt_restart) ... ok
test_daily_flags_import (test_service.Service.test_daily_flags_import) ... ok
test_exposure_lifecycle_and_summary (test_service.Service.test_exposure_lifecycle_and_summary) ... ok
test_fifty_concurrent_writers (test_service.Service.test_fifty_concurrent_writers) ... ok
test_greedy_plan (test_service.Service.test_greedy_plan) ... ok
test_path_refusal_survives_later_publication (test_service.Service.test_path_refusal_survives_later_publication) ... ok
test_plan_refreshes_at_deadlines_and_writes (test_service.Service.test_plan_refreshes_at_deadlines_and_writes) ... ok
test_recover_decisions_without_running_planner (test_service.Service.test_recover_decisions_without_running_planner) ... ok
test_reset_and_precedence (test_service.Service.test_reset_and_precedence) ... ok
test_rotation_refusals_and_transfer (test_service.Service.test_rotation_refusals_and_transfer) ... ok
test_scope_deadlines_and_paging (test_service.Service.test_scope_deadlines_and_paging) ... ok
test_types_bounds_and_keys (test_service.Service.test_types_bounds_and_keys) ... ok

----------------------------------------------------------------------
Ran 12 tests in 19.284s

OK
Daily flags, 180,000 open exposures, HTTP import 0.212s
```

---

## Round 1 · Original submission (superseded)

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
