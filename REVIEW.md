# Exposure Stage 1 independent review

**Round 2 · BLOCKED on criterion 18 · High risk**

Tested service `7816ad659c1c1e44f22b2bf7344f5ff6665fe630` with handoff `ee755eb2fc6f30ed77da1096640ce167273c060c` and plan `523c180f9e1b7d0fde311a613c8b8d101a7adb08`. The previous criterion 2 timeout is resolved for new exports. A new defect in stored plan validation permits an invalid import to replace live state.

I reviewed the changes in `stage-1/domain.py`, `server.py`, `test_service.py`, `RUN.md` and the subsequent handoff-only change. The service tree matched the tested hash before and after the serial checks. The tracked credential pattern scan returned no matches. I preserved the round 1 evidence below and used a new harness directory.

## [Critical] Criterion 18 · An invalid plan replaces the current state

**Expected.** A document that the service could not produce must return 422 validation_failed and preserve live state and previous responses. A plan with spare slots and several actionable upgrades cannot legitimately contain zero upgrades.

**Observed.** Two independently altered exports both returned 204. In both cases the live summary rolled back from day 9 and risk 5700 to day 7 and risk 1140. The original request key replayed the altered result. Restoring the unmodified document recovered the original response. A control with the installed version returned 422 and left state intact.

| Final saved decision, refreshed checksum | HTTP import | Day after import | Day 7 retry |
| --- | --- | --- | --- |
| Original d10/p 1.11.0 | 204 | 7 | 201 d10/p 1.11.0 |
| Empty list | **204** | **7** | **201 empty list** |
| d10/p 1.10.0, still in the affected range | **204** | **7** | **201 d10/p 1.10.0** |
| d10/p 1.9.0, control | 422 | 9 | 201 d10/p 1.11.0 |

**Reproduction.** Each variant ran separately over HTTP on the clean image with port 18632 mapped to loopback, 2 vCPU and 3 GiB. All three serial curl runs exited 0 at the transport layer.

1. Reset one team with d10 and d2, both criticality 3 and all seven windows. On day 0 release versions 1.9.0, 1.10.0, 1.11.0 and 2.0.0 for p and q. Scan both deployments at 1.9.0 for both packages.
2. Publish A10 for q, severity 90 on day 0 and A2 for p, severity 100 on day 1, both likelihood 5 and range [1.9.0, 1.11.0). Request one slot on day 7 with key day7. Export the resulting state.
3. Import the unmodified export. Make one-slot plans on days 8 and 9. The selections must be q then p as the two deadlines pass. Retry day7 and observe the original p upgrade.
4. As in `test_recover_decisions_without_running_planner`, use the submitted restore, parse, encode and snapshot helpers in memory. Replace the final event's fifth element with an empty list, or change the only row's version as above. Rebuild the document with its correct checksum. POST to `/_test/import`, read summary and retry day7. The checksum distinguishes this case from accidental corruption of the compressed payload.

Actual output for the missing upgrade

```text
reset 204 0.022047
{"plan":{"day":7,"slots":1,"upgrades":[{"deployment_id":"d10","package":"p","version":"1.11.0"}]}}
import 204
{"plan":{"day":8,"slots":1,"upgrades":[{"deployment_id":"d10","package":"q","version":"1.11.0"}]}}
{"plan":{"day":9,"slots":1,"upgrades":[{"deployment_id":"d10","package":"p","version":"1.11.0"}]}}
{"plan":{"day":7,"slots":1,"upgrades":[{"deployment_id":"d10","package":"p","version":"1.11.0"}]}}
Before invalid import
{"day":9,"exploited_open":0,"open_exposures":4,"overdue":4,"risk":5700}
changed plan import 204
After invalid import
{"day":7,"exploited_open":0,"open_exposures":4,"overdue":0,"risk":1140}
{"plan":{"day":7,"slots":1,"upgrades":[]}} retry 201
original import 204
{"plan":{"day":7,"slots":1,"upgrades":[{"deployment_id":"d10","package":"p","version":"1.11.0"}]}} retry 201
```

**Cause and fix.** `domain.py:455–467` checks `len(upgrades) <= obj["slots"]` then iterates `for row in upgrades`. An empty list skips every row check. Even a nonempty row only needs a released, newer version on an eligible pair. `server.py:47–52` passes the list to `fleet.apply`, and `domain.py:315–319` trusts any list other than None. Validate that recorded choices match the historical planning rules, including fill and the selected versions, before committing the replacement. Preserve fast replay and test that both invalid inputs return 422 without changing the summary or stored responses.

## Round 2 sweep

- **1–2.** Clean offline startup returned 200 in 1.674 s. Both 12-test suites passed. The original 180,000-exposure daily flag case took 0.173 s under WSL and 0.220 s in the constrained offline image, below 10 s. The regression checks the summary and all 180 plan retries. Its client allows 60 s for measurement and explicitly asserts under 10 s. The separate full-volume import took 1.362 s. Concurrency and maximum volume were tested separately. Old request-only plan events can still require reranking.
- **3–14, 16.** The round 1 validation, role, time, exposure, paging and risk assertions passed again. No change to those rules. The mapped HTTP recheck also observed the expected four open exposures, four overdue and risk 5700 on day 9.
- **15, 17, 19.** Fresh plans, refusal caching, nonempty and empty retries, duplicate races, restart and valid transfer passed. The day 7, 8 and 9 choices were d10/p, d10/q and d10/p at 1.11.0 after valid import. The day 7 retry was unchanged. `server.py:132–151` computes the fingerprint before appending decisions and commits one event before replying. The no-newer-release shortcut at `domain.py:477–479` skips only deployments without any newer installed-package candidate.
- **18.** Invalid import remains the only blocking criterion. The submitted test rejects the installed-version control and malformed envelopes. The additional missing-upgrade and newer-but-affected cases above failed.

## Round 2 serial evidence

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

----------------------------------------------------------------------
Ran 12 tests in 4.357s

OK
Daily flags, 180,000 open exposures, HTTP import 0.173s
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B volume.py"
```

Exit 0

```text
1s budget, slowest /plans 0.111s
10s budget, slowest /_test/import 1.362s
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-02"
```

Exit 0

```text
building /mnt/c/dark-factory/band-work/result/stage-1 ...
  stage 1: pass  (log: /mnt/c/dark-factory/band-work/checks/s1-02/stage-1.log)
  stage 2: fail  (log: /mnt/c/dark-factory/band-work/checks/s1-02/stage-2.log)
highest contiguous stage: 1
claimed stage: 1 on the shipped checks
report: /mnt/c/dark-factory/band-work/checks/s1-02/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && docker build --network=none --no-cache -q -t exposure-review:7816ad6 ."
```

Exit 0

```text
sha256:1371ac2203982bf209433f2bb15bff3b2afc07d548725b3d97274f46c18d1e22
```

```powershell
$timer = [Diagnostics.Stopwatch]::StartNew()
$cid = wsl -d Ubuntu -- docker run --rm -d --network none --cpus=2 --memory=3g -e PORT=18632 exposure-review:7816ad6
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
try {
 wsl -d Ubuntu -- docker exec $cid python -c "import urllib.request as u; r=u.urlopen('http://127.0.0.1:18632/health'); print(r.status,r.read())"
 $rc = $LASTEXITCODE
 Write-Output $timer.Elapsed.TotalSeconds
} finally {wsl -d Ubuntu -- docker stop -t 1 $cid}
exit $rc
```

Exit 0

```text
200 b'{"status":"ok"}'
1.6742499
c556b810b372fd0192f0bb6c1d76148938bea91daa89b53c2c1c0f5456917391
```

```powershell
wsl -d Ubuntu -- docker run --rm --network none --cpus=2 --memory=3g --mount type=bind,source=/mnt/c/dark-factory/band-work/result/stage-1/test_service.py,target=/app/test_service.py,readonly exposure-review:7816ad6 python -B -m unittest -v test_service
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
Ran 12 tests in 18.665s

OK
Daily flags, 180,000 open exposures, HTTP import 0.220s
```

The Stage 1 harness log ended with `8 passed, 1 warning in 1.31s`. The harness automatically reported the next stage. I opened no later specification.

Mapped HTTP probes used the following command, exit 0. The readiness response was HTTP 200 with `{"status":"ok"}`. I stopped and removed this container after testing.

```powershell
wsl -d Ubuntu -- docker run --name exposure-review-7816ad6 -d -p 127.0.0.1:18632:18632 --cpus=2 --memory=3g -e PORT=18632 exposure-review:7816ad6
```

---

## Round 1 · Superseded review

**Round 1 · BLOCKED on criterion 2 · High risk**

The shipped Stage 1 checks passed. A valid export took **25.870335 s** to import against the **10 s** limit. The restored state was correct when the request eventually finished.

| Item | Revision |
| --- | --- |
| Tested service | `3b01e4e0cb26bcb17e2db1816942069308cce848` |
| Developer handoff only | `3cef43654a2e7098015b99c568b48bec078342e0` |
| Acceptance criteria 1–19 | `b6ff5087768818849277313416fa6254bbe62335` |

I read the aggregate change from the plan revision, including all nine stage files, the readiness fix, the test assertions and `HANDOFF.md`. `git diff --exit-code 3b01e4e0cb26bcb17e2db1816942069308cce848 -- stage-1` exited 0 before and after testing. The checkout also contained Planner's status and evidence edits outside the stage tree. I checked tracked paths, searched tracked content for credential patterns and inspected how the service and fixtures handle tokens. No credential found. The tests generate synthetic tokens at runtime.

## [Critical] Criterion 2 · Daily flags make import exceed the timeout

Reproduce over HTTP in the mapped Docker container below using separate valid keys for all writes.

1. Reset one team with 300 deployments `d0` through `d299`, criticality 3 and all seven weekdays enabled.
2. On day 0 release only `p` version `1.0.0`. Publish 600 advisories `a0` through `a599` for it, severity 90, likelihood 100 and one range with both bounds null. Scan that version on each deployment.
3. For each day d from 0 through 179, flag advisory `a{d}` exploited and then request a one-slot plan. No newer version exists, so no deployment changes its installation.
4. Read the summary. Export, then immediately POST the unchanged export to `/_test/import`. Measure HTTP time with curl `%{time_total}` and compare summaries. The 10 s limit applies to this single request.

Observed output from the serial curl run, exit 0 for the transport. The two 180 counts are exploitation flags and plans. **The latency check failed.**

```text
reset 204 0.017558
{"release":{"day":0,"package":"p","version":"1.0.0"}}
    600 201
    300 200
slowest 201 0.246740
slowest 200 0.141106
200 180
201 180
{"day":179,"exploited_open":54000,"open_exposures":180000,"overdue":180000,"risk":899100000}
import 204 25.870335
{"day":179,"exploited_open":54000,"open_exposures":180000,"overdue":180000,"risk":899100000}
```

**Cause.** In `stage-1/server.py:35–45,64,96`, import calls `replay(events)`, then `fleet.apply(...)` for every logged operation. In `stage-1/domain.py:289–290`, each new exploitation flag runs `self.rankings.clear()`. Each historical plan then runs `upgrades = self.plan(day, obj["slots"])` at line 315. Lines 423–459 revisit 180,000 open exposures per day, or 32.4 million visits over this history. The original volume fixture at `volume.py:44–45` sends consecutive plans with no intervening writes and largely reuses cached rankings.

**Required fix and recheck.** Bound reconstruction work across changing daily inputs. One option is to persist the original plan reply atomically with the event and restore validated plan records without reranking the historical fleet. Preserve exact retries, rejection of invalid imports, and correct fresh plans after restoration. Add the changing workload above as a regression, then retest the revised commit with the same Docker limits. Do not increase the timeout.

## Findings by criterion

The HTTP assertions below refer to `stage-1/test_service.py`. The suite, separate capacity test, harness and independent container probes all ran serially. Rows describe the observed checks and the relevant source paths.

| ID | Evidence and result |
| --- | --- |
| 1 | Pass. Clean build with network disabled, offline process and separate loopback mapping on PORT 18632. HTTP 200 with the expected JSON in 1.286 s offline. `Dockerfile:1–7` uses only the two local modules and the standard library, with data in /data. |
| 2 | **Blocked.** The case above exceeds 10 s. The unchanged volume case passed. Lines 328–346 verified one winner across 50 concurrent requests, including 25 duplicates, and exact replies after restart. A separate container kill preserved both success and refusal. |
| 3 | Pass. Lines 139–163 and 188–192 confirmed invalid days give 422, stale writes give 409, a day-50 refusal leaves day 3, and integer day 10²⁵ works. `domain.py:245–249` advances time only on success. |
| 4 | Pass. Lines 165–177, 194–216 and 243–257 cover invalid syntax, 9 vs 10 digits, leading zeroes, numeric ordering, null bounds, equal endpoints and fixed exclusion. `domain.py:30–50,119–124,320–321` enforces the bounds. |
| 5 | Pass. Lines 81–91, 151–159 and 172–177 checked error envelopes and the 401, 403, 404, 422, key conflict, stale and unknown-release sequence, including malformed JSON and extra nested fields. |
| 6 | Pass. Lines 139–163 rejected duplicate IDs, tokens, invalid teams, criticality and windows. Day 3 survived rejected resets. Valid 204 reset restored day 0 and cleared releases and old keys. |
| 7 | Pass. Lines 151–152, 221–241 and 299–305 checked permission failures, team visibility, 404 for a hidden deployment and filter, and revoked credentials. Role map and visibility are in `domain.py:160–172,210–238`. |
| 8 | Pass. Lines 284–305 and 316–325 checked bad selectors, unknown team, three rotations, response without token, replay with replacement credentials and rejection of retired tokens. |
| 9 | Pass. Lines 100–113, 121–137, 172–178 and 195–203 checked acceptance before release, response fields, invalid bounds, duplicate pair and ID, and first exploitation day after a refused repeat. |
| 10 | Pass. Lines 198–219 and 250–265 showed null initial scan, sorted replacements, duplicate 422, unknown pair 409, unchanged installation after errors and plans, and empty scan closure. `domain.py:323–340` validates every release before mutation. |
| 11 | Pass. Lines 209–213 and 260–265 verified window and criticality changes, required field, immediate reranking and stable deadline. A fresh plan after import honored changed windows. |
| 12 | Pass. Lines 194–219 and 221–228 opened via scan and publication, preserved exactly one exposure across overlapping and disjoint ranges, closed on 1.2.0, reopened with a new deadline and cleared on empty scan. |
| 13 | Pass. Lines 225–228 gave deadlines 182, 92, 92, 32, 32 and 9 for day 2 at severities 39, 40, 69, 70, 89 and 90. Lines 201–213 checked strict overdue and exploitation without deadline movement. |
| 14 | Pass. Lines 229–239 exercised a page crossing deployments, a filtered final page, malformed cursors, bad limits and hidden IDs. The independent limit-500 query after absent pair d10/A1 returned five ordered rows and has_more false. Default 100 is in `domain.py:351–385`. |
| 15 | Pass. Lines 188–192 and 243–265 checked 0 and 1000 slots, duplicate day, window exclusion, unfixable and zero-weight exposures, one upgrade per pair, filling available work and unchanged scans. |
| 16 | Pass. Lines 204–219 returned exact risk 2700 at the exploited deadline, 13500 the next day, 22500 after criticality 5 and zero after closure. The changing workload retained 899100000 risk across import. |
| 17 | Pass. Lines 179–192, 284–346 and the kill check verified missing, empty and oversized keys on seven routes, 200-character acceptance, caller isolation, path and body conflicts, reordered fields, refused replies after rotation, duplicates and restart. |
| 18 | Functional pass. Lines 306–326 restored rotated identities, keys, scans, plans, flags and old errors, rejected damaged and foreign inputs with 422 without changing the export, and accepted a new scan. Timing failure is recorded under 2. The checksum detects corruption and does not prove external authorship. |
| 19 | Pass. Lines 243–282 checked advisory and deployment ties, skipped unfixable and repeated pairs, oldest safe upgrade, new releases, exploitation and deadline crossings. Independent replay results follow. |

## Independent HTTP observations

- On two deployments d2 and d10, both packages p and q ran 1.9.0 with 1.10.0 affected and 1.11.0 and 2.0.0 safe. A10 on q opened at severity 90 on day 0 and A2 on p at 100 on day 1. One slot selected d10/p on day 7. After an export and 204 import, days 8 and 9 selected d10/q and d10/p respectively. Each chose 1.11.0. Retrying day 7 returned the original p upgrade. The curl run exited 0.
- Adding an overlapping advisory for q gave four unique pairs with 1000 slots on day 10. Changing d10 to windows [6] and importing the new export preserved all four on replay. Day 11 selected only d2/p and d2/q, as expected.
- In the mapped container a keyed flag before publication returned 404. After publication and a 201 release, I immediately sent SIGKILL and restarted that same container. The release replay returned the original 201, a distinct key gave 409 already_released, the old flag key replayed 404 and a new key gave 200. The run exited 0. A probe during startup saw a connection reset before the successful health response.

## Serial commands and actual output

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
Ran 10 tests in 1.850s

OK
```

### Capacity with unchanged installations and no intervening feed updates

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && python3 -B volume.py"
```

Exit 0

```text
1s budget, slowest /plans 0.111s
10s budget, slowest /_test/import 1.089s
```

This includes SQLite and excludes HTTP. The fixture uses 20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories, 30 installed packages per deployment and 180 plans. I did not combine 50 in-flight clients with the maximum dataset or measure all request permutations. The concurrent suite uses a 10-second client timeout and establishes consistency, not a one-second latency bound.

### Required harness

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-01"
```

Exit 0

```text
building /mnt/c/dark-factory/band-work/result/stage-1 ...
  stage 1: pass  (log: /mnt/c/dark-factory/band-work/checks/s1-01/stage-1.log)
  stage 2: fail  (log: /mnt/c/dark-factory/band-work/checks/s1-01/stage-2.log)
highest contiguous stage: 1
claimed stage: 1 on the shipped checks
report: /mnt/c/dark-factory/band-work/checks/s1-01/report.json
NOTE: this run only includes a portion of the full tests that are applied before judging; this is meant to provide directional feedback, and ultimately you may not pass the stage with the full set of tests.
```

The Stage 1 log ended with `8 passed, 1 warning in 1.65s`. Pytest could not write its cache in the challenge checkout. The harness emitted the later-stage line automatically. I opened no later specification.

### Clean offline image

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && docker build --network=none --no-cache -q -t exposure-review:3b01e4e ."
```

Exit 0

```text
sha256:dab12178fb166dc9f4f9e39bc727b938fb32378e78b6a1ee9c86e61118b38088
```

```powershell
$timer = [Diagnostics.Stopwatch]::StartNew()
$cid = wsl -d Ubuntu -- docker run --rm -d --network none --cpus=2 --memory=3g -e PORT=18632 exposure-review:3b01e4e
if ($LASTEXITCODE -ne 0) {exit $LASTEXITCODE}
try {
 wsl -d Ubuntu -- docker exec $cid python -c "import urllib.request as u; r=u.urlopen('http://127.0.0.1:18632/health'); print(r.status,r.read())"
 $rc = $LASTEXITCODE
 Write-Output $timer.Elapsed.TotalSeconds
} finally {wsl -d Ubuntu -- docker stop -t 1 $cid}
exit $rc
```

Exit 0

```text
200 b'{"status":"ok"}'
1.2861784
33d4ff68c97fa3ffb666aefdcca633b41c5c578d380636f06fd005fb2448c8b6
```

### Mapped HTTP container

```powershell
wsl -d Ubuntu -- docker run --name exposure-review-3b01e4e -d -p 127.0.0.1:18632:18632 --cpus=2 --memory=3g -e PORT=18632 exposure-review:3b01e4e
```

Docker started container `3ba4e989319fed63a506896edb890baaf7bda0a6c4d66abe6cc7c15c6a0d54a4`. The first immediate curl probe exited with a connection reset, then the readiness retry returned `{"status":"ok"}` and 200. Inspection showed `true 2000000000 3221225472` for running state, NanoCPUs and memory. The container was stopped and removed after the checks.
