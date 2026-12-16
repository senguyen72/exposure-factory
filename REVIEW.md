# Exposure Stage 1 independent review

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
