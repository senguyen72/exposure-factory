# Exposure Factory — Dark Factory Hackathon (Stage 1)

A three-seat software factory built in BAND Desktop for the Dark
Factory Hackathon (Starfield Labs × BAND), track: Exposure — a backend
that tracks deployments, advisories, and patch plans.

**Status, stated plainly: Stage 1 only.** The submitted run stopped on
2026-12-16 at 20:29 (Asia/Bangkok) when the operator's Codex credit ran
out. Stages 2–4 were not attempted, there is no Planner closing report,
and the Reviewer's final recorded verdict is Round 2 BLOCKED on
criterion 18; the Developer's fix for that criterion is committed and
its tests pass, but the Reviewer recheck never ran. Nothing in this
repo claims otherwise.

## How the factory works

One BAND room, three seats — Planner, Developer, Reviewer — each a
separate Codex registration, all pointed at this same result repo.
The human sends one dispatch message per stage and nothing between
dispatches. Mandates are generic (no task detail); the task arrives
only in the dispatch message. See `FACTORY.md` for the full design:
seat roles, handoff protocol, stop rules, and how to rebuild the
factory from scratch.

## What's in this repo

- `FACTORY.md` — factory design, verification gates, rebuild steps,
  and measured cost/time (§8).
- `mandates/` — the three generic seat mandates (planner, developer,
  reviewer), each with its real `Harness:` / `Model:` / `Effort:` lines.
- `PLAN.md` — the Planner's stage plan, written from the dispatch.
- `REVIEW.md` — Reviewer verdicts, including the BLOCKED rounds.
- `HANDOFF.md` — seat handoff record.
- `stage-1/` — the Stage 1 service and its tests, as shipped.
- `room.json` — full export of the submitted BAND room session,
  unedited.
- `usage.json` — harness usage-tool output. It found 0 sessions (`"sessions": 0`, `"models": {}`) because the Codex seats ran on the Windows/BAND side and their session logs were not visible to the tool in WSL; no token or spend figures are claimed from it. All three seats used Codex GPT-6.3-Astra at effort high; the run stopped at 20:29 Asia/Bangkok on 2026-12-16 when Codex credit ran out.
 

## Stage 1 result

The harness reported `claimed stage: 1` on the shipped checks
(8 passed, 1 warning) for the Developer's final fix commit. The
Developer suite passed 13 tests. Commit history is preserved as the
seats made it — no squashing — so each seat's work is attributable.
