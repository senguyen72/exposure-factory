# Exposure Stage 1 · Daily patch planning

## Goal

Operations needs a daily upgrade list that fits maintenance windows and available slots. Teams need a reliable view of their own deployments and open exposures. Only the HTTP API in `challenges/exposure/spec/stage-1.md` is in scope. Use original work, without code, API documentation or schemas from existing products.

**Status** · Round 2 BLOCKED on criterion 18. On `7816ad659c1c1e44f22b2bf7344f5ff6665fe630` Reviewer confirmed the import time fix, then found an invalid snapshot could change stored plan replies. Developer owns the correction and serial checks, then Reviewer independently rechecks the new revision. No later stage is authorized.

## Work in order

1. **Planner** owns `PLAN.md` in `C:/dark-factory/band-work/result`. Publish these criteria and send the full dispatch and Stage 1 spec to Developer. Each seat reads its own mandate before the spec.
2. **Developer** owns `stage-1/` and root `HANDOFF.md`. Prove one write and its retry survive an abrupt restart first. Keep all state, including cached responses, under one atomic commit boundary. Then implement the remaining endpoints, the policy and tests. Package the service and run the commands below in sequence. Commit the service and tests with the Developer identity, then record the full service hash, files, exact commands and actual output in a separate handoff commit. Send Reviewer the complete dispatch and spec, paths and full tested hash in one room message.
3. **Reviewer** owns root `REVIEW.md`. Prepare independent cases while Developer builds. Start checks only after Developer releases the machine with the committed handoff. Read the diff and assertions, rerun all checks, verify clean offline startup and inspect tracked files for credentials. Record inputs, expected and observed outcomes, exit codes, actual output, revision and evidence by criterion. Report APPROVED to Planner or BLOCKED with missing criterion numbers to Developer and Planner. Return exclusive use of checks to Developer for fixes. On a third consecutive block Planner reassesses the approach.
4. **Planner** records the verdict, evidence and commits in the plan and closes the room report. No human input is required.

## Acceptance criteria

| ID | Required result and distinguishing check | Spec |
| --- | --- | --- |
| 1 | `stage-1/Dockerfile`, source and `RUN.md` provide a clean build and start command. Honor mapped `PORT`, serve `GET /health` with 200 when ready within 60 s, and make no runtime downloads or outbound calls. Disk persists across same-container restarts. | §§2, 4 |
| 2 | With 2 vCPU, 3 GiB and up to 50 in flight, preserve all invariants and meet 1 s per request, 10 s for reset/import. Account for 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days. Race competing writes and retry after killing the process immediately after an answer. Every sent response remains true. | §§1–2 |
| 3 | Require nonnegative integer days for business writes. Only 200/201 advances the highest day. Same day is valid, earlier gives 409 `stale_time`. A refused future write leaves the clock unchanged. Use exact arithmetic and request time throughout. | §3 |
| 4 | Enforce package `^[a-z0-9][a-z0-9-]{0,63}$`, ID `^[A-Za-z0-9_.:-]{1,64}$`, character order, three numeric version components of 1–9 digits with no redundant leading zero, and numeric comparison (1.10.0 > 1.9.0). Ranges include introduced and exclude fixed, allow null bounds and require increasing finite bounds. | §3 |
| 5 | Follow the spec's JSON envelopes, fields and statuses on every route. Errors have `error.code` and text `error.message`. Reject malformed, missing, mistyped, out-of-range and extra fields even when nested with 422 `validation_failed`. Test first failure in order of authentication, permission, path IDs, body, repeated key, stale time, required state. Unknown path IDs give 404 `not_found`. | §4 |
| 6 | Public `POST /_test/reset` returns 204 and replaces all state, clears history and keys and sets day 0. Require unique nonempty IDs and tokens, listed team references, criticality 1–5 and nonempty distinct windows in 0–6. Invalid reset returns 422 and preserves previous state. | §4 |
| 7 | Only health and test endpoints bypass Bearer auth. Missing/unknown gives 401 `unauthenticated`, disallowed role 403 `forbidden`. Feed owns releases and advisories, scanner scans, team reads own deployments/exposures, ops reads fleet and manages changes, tokens and plans. Other teams' deployments give 404 to team callers, including exposure filters. | §5 |
| 8 | Ops `POST /tokens` targets exactly one team ID or role (feed or scanner). Unknown team gives 404, any current or retired token gives 409 `token_taken`. On 200 return target and day without token, immediately invalidate old token and preserve caller identity and keys. | §§5, 12 |
| 9 | Feed `POST /releases` returns 201 with package, version and day. Duplicate pair gives 409 `already_released`. Feed `POST /advisories` accepts even before releases, with 1–10 ranges, severity 0–100 and likelihood 0–1,000. Return 201 with published day and null exploited day. Duplicate ID gives 409 `already_exists`. Flag via `POST /advisories/{id}/exploited` once (200 then 409 `already_exploited`). Ops GET by ID sees the recorded day. | §§6–7 |
| 10 | Scanner `POST /deployments/{id}/scans` returns 200 and replaces the whole list, including empty. Duplicate package gives 422, unreleased pair 409 `unknown_release`, with no partial update. GET shows sorted packages and last scan day, initially null. Only scans change what runs. | §8 |
| 11 | Ops `POST /deployments/{id}/changes` requires at least one valid criticality or windows value plus day. Return 200 and preserve omitted attributes. New values immediately affect reads, weights and subsequent plans. Existing deadlines stay fixed. | §8 |
| 12 | One exposure per deployment and advisory while the running package matches any range. Open on publication or scan. An affected-to-affected scan updates version and retains opening and deadline even across disjoint ranges. Leaving closes it, returning opens anew. Test overlapping ranges and empty scans. | §§1, 9 |
| 13 | Fix-by equals opening day plus 7, 30, 90 or 180 for severities ≥90, 70–89, 40–69 or <40 respectively. Test both sides of thresholds, exact deadline (on time) and next day (overdue). Exploitation changes the flag without moving the deadline. | §9 |
| 14 | `GET /exposures` returns scoped open rows with all §9 fields, sorted by deployment then advisory and correct `has_more`. Exercise deployment filter, exclusive `after` pair, limit 1–500 (default 100), malformed cursor/limit 422 and unknown or hidden deployment 404. | §9 |
| 15 | Ops `POST /plans` returns 201 for integer slots 0–1,000. Another key for the same day gives 409 `already_planned`. Use day modulo 7, installed packages, strictly newer released versions, at most one upgrade per deployment/package and at most slots. Fill until no remaining eligible pair can close an exposure, including zero-weight exposures. Plans never apply upgrades. | §§1, 10 |
| 16 | Ops `GET /summary` returns highest day, open count, overdue count, exploited open count and exact risk. Sum current criticality × severity × 10 if exploited × 5 if overdue, using 1 for absent multipliers. For criticality 3 and severity 90, exploited risk is 2,700 at the deadline and 13,500 next day. Quarter loss sums daily post-execution weights. No separate loss endpoint. | §11 |
| 17 | All seven business POST routes require `Idempotency-Key` of 1–200 characters (otherwise 422). Scope to stable caller across token rotation. Same path/body/key replays exact first status and body, including refusals before stale-time evaluation, with no repeated effects. Different body or path gives 409 `idempotency_key_reuse`. Test parallel duplicates, separate callers, rotation, state changes and restart. | §12 |
| 18 | Public `GET /_test/export` and `POST /_test/import` (204) round-trip reset data, current and retired tokens, all business history, exposures, plans, clock and completed replies. After reset and import test future writes, refusals and old keys. A foreign or corrupt document gives 422 and leaves everything intact. | §13 |
| 19 | Use the optional §14 starting policy for this delivery. Rank actionable in-window exposures by descending current weight then ascending deployment and advisory IDs. Skip selected pairs. Choose the oldest strictly newer release outside all ranges of that advisory. Test ties, repeated packages, an intervening vulnerable release and a newer safe alternative. The required planning invariants are in criterion 15. | §§10–11, 14 |

## Checks and evidence

For criterion 1, §4 specifies HTTP 200 when ready. Developer reported on #2 that the harness also reads the JSON body. Assert `{"status":"ok"}` on `GET /health`. For criterion 2, repeat the 180,000-exposure import that initially exceeded 10 seconds. After restoration, check ranking across the first overdue day to exercise cache invalidation.

Run one command at a time on the shared machine. Developer supplies a serial test entry point and documents the clean build and start command in `stage-1/RUN.md`. Reviewer repeats the suite on the committed revision and exercises the clean image with outbound access disabled. Use synthetic test data only.

```powershell
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/band-work/result/stage-1 && sh test.sh"
wsl -d Ubuntu -- bash -lc "cd /mnt/c/dark-factory/starfield-buildathon-2026 && ~/df-venv/bin/python -m harness run --track exposure --repo /mnt/c/dark-factory/band-work/result --stage 1 --out /mnt/c/dark-factory/band-work/checks/s1-01"
```

The suite must exit 0. The independent harness run must exit 0 and report **claimed stage: 1**. Reserve `s1-01` for Reviewer. Developer uses a separate output directory such as `s1-dev-01` for the same harness invocation. Report any untested limits explicitly. A sample result alone cannot establish coverage.

### Round 1 import regression · criteria 2, 17 and 18

Use the Reviewer's case from #3 under 2 vCPU and 3 GiB. Set up one team and 300 criticality-3 deployments with every window open. Release only `p` version `1.0.0`. Publish 600 advisories `a0` through `a599` for `p`, each with severity 90, likelihood 100 and one unbounded range. Scan all deployments with that version on day 0. For each day d from 0 through 179, flag advisory a[d] as exploited and request one slot, using unique keys. Export and reimport the unchanged document.

Require HTTP 204 in at most 10 s, identical summaries and exact historical plan replies on retry. Include a separate nonempty historical plan retry so a missing upgrade cannot pass as an empty list. Bound restoration work even when rankings change daily. Keep invalid import atomic. Developer adds the regression and records its command and timings in `HANDOFF.md`. Reviewer repeats the regression, suite and harness on the corrected revision. Preserve `s1-01` and use a fresh output directory such as `s1-02` on rerun.

Reviewer measured 25.870335 s on `3b01e4e0cb26bcb17e2db1816942069308cce848` and 0.220 s offline on `7816ad659c1c1e44f22b2bf7344f5ff6665fe630` after Developer stored ordered choices. Both `s1-01` and `s1-02` reached claimed stage 1. Preserve this workload when changing validation.

### Round 2 invalid import regression · criteria 18, 17 and 2

Reproduce #3 with criticality-3 deployments `d10` and `d2`, all windows open. Both run `p` and `q` at 1.9.0 on day 0. Release 1.9.0, 1.10.0, 1.11.0 and 2.0.0 for each. Publish A10 on q at severity 90 on day 0, then A2 on p at severity 100 on day 1. Both affect [1.9.0, 1.11.0). Export after a one-slot day 7 plan selects d10/p at 1.11.0. Advance through days 8 and 9 with plans and no scans.

1. Separately replace the saved choice with an empty list, a still-affected 1.10.0, and the unchanged 1.9.0 control. Recompute the envelope as in #3. Require 422 `validation_failed` each time. Confirm day 9, risk 5,700 and the original 201 plan response on retry remain unchanged.
2. Validate the whole ordered selection against the state at each historical request before replacing live state. Include a positive import of the original day 7 snapshot, verifying risk 1,140 and exact retries. Exercise deadline changes after restore. Retain fast restoration and run the daily-flag regression again.
3. Developer adds the checks and hands over the tested revision and evidence. Reviewer independently reruns the suite, both regression cases, offline image and harness with a fresh output directory such as `s1-03`. Keep earlier evidence intact.

## Risks and decisions

- A crash between a state change and recording a reply would break retries. Exercise that risk before adding the rest of the API.
- Interpret §5 as either `role` with value `feed` or `scanner`, or `team_id`, alongside token and day. Treat JSON object member order as immaterial for retry comparisons. Apply §4 validation before replay lookup.
- No unresolved product decisions. Only Stage 1 is scheduled.
