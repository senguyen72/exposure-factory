# FACTORY.md — Se Nguyen solo factory (DRAFT)

> Status: updated 15/12/2026 after the task reveal. Nothing in this
> file names the task: task detail lives only in the job message
> dispatched into the room and in the plan the Planner writes from it.
> The mandates stay generic so another team can reuse them as they are.

## 1. What this factory is

A team of three coding-agent seats in one BAND Desktop room. One seat
plans, one seat builds, one seat checks. The seats share one project
folder on disk and hand work to each other with @mentions in the room.
No human steers the run once it starts. The human watches, and the
run ends when the Reviewer has approved every stage in the plan, or
when the Planner has marked the stages that cannot pass as skipped
with the reason written down.

The factory is built to be reused: the mandates hold no detail from
any one job, so the same three files work on the next project too.
The mandate test from the hackathon rules: could another team
building something completely different use these mandates as they
are? If not, the mandate is a script for one problem, not a factory.

## 2. Seats

| Seat | Template in BAND Desktop | Owns | Never does |
| --- | --- | --- | --- |
| Planner | Planner | Turns the job into an ordered plan (PLAN.md); closes stages | Writes code; checks results; claims a pass without Reviewer evidence |
| Developer | Developer | Source files and test files for one stage; HANDOFF.md with real test output | Changes PLAN.md, REVIEW.md, or mandates; approves its own work |
| Reviewer | Reviewer | REVIEW.md only; re-runs every test itself; verdict APPROVED or BLOCKED | Writes or edits code; trusts the Developer summary |

Rules that apply to all three seats:

- Exactly three seats in one room. No extra seat joins mid-run.
- All three seats point at the same working directory: the project
  folder. A seat left on a managed workspace works on a different
  copy of the files and its handoffs mean nothing.
- The template role text in BAND Desktop stays in place. Choosing a
  role file replaces the template text, which is the layer that knows
  how to work in a room. The mandates live in this repo under
  `mandates/`; the kickoff message tells each seat to read its own
  mandate file first.
- One live connection per agent. Every seat has its own registration,
  its own ID, and its own API key.

### Runtime (as actually run)

- Harness for all three seats: Codex, inside BAND Desktop, on the
  operator's Windows machine. Each seat has its own identity and its
  own registration; all three point at the same result repository
  folder (absolute path), never a managed workspace copy.
- The exact model id and effort level each seat runs are written at
  the top of its mandate file (`Harness:` / `Model:` / `Effort:`) and
  must match what BAND Desktop shows before the submitted run starts.
  Mandate filenames must match the seat names as the room shows them
  (planner.md / developer.md / reviewer.md).
- No seat is bought for this event: model access is whatever the
  operator already holds. If a provider throttles, the seat waits and
  says so in the room instead of retrying in a tight loop.
- Token use is reported with `python -m harness usage` into
  `usage.json` before submission; any seat the usage tool cannot read
  is reported by model, tokens or time, and spend in section 8 below.

## 3. Handoff protocol

The chain is fixed: Planner -> Developer -> Reviewer -> Planner.

1. The human posts one dispatch message per stage in the room. It
   tells each seat to read its mandate file, names only that stage's
   job and spec, and ends with the rule that nobody asks the human
   anything and the stage finishes with the Planner's closing
   report. A stage counts as passed only on the Reviewer's
   APPROVED verdict. The next stage is dispatched only after the
   Planner's closing report for the previous one.
2. The Planner reads the job, writes PLAN.md: an ordered list of
   stages, each with one owner and the numbered acceptance criteria
   it covers. The Planner @mentions the Developer with a message
   that pastes the complete task and the complete spec for the
   stage, names the expected result and the test command, and gives
   the path to PLAN.md. A path or a reference to an earlier room
   message alone is not a handoff.
3. The Developer builds one stage at a time, writes tests with the
   code, runs the test command, commits as its seat identity, and
   writes HANDOFF.md (files changed, commands run, real output, and
   the full committed revision with the complete commit hash). It
   then @mentions the Reviewer with a message that pastes the
   complete task and spec for the stage and posts the same full
   committed revision and complete commit hash in the room.
4. The Reviewer re-runs the test command itself, reads the changed
   files, writes REVIEW.md, and posts APPROVED or BLOCKED, naming
   the criterion numbers that lack evidence. BLOCKED goes back to
   the Developer with the list of what is missing. APPROVED goes to
   the Planner, who closes the stage.
5. A message reaches a seat only when it @mentions that seat. Every
   handoff names the stage, the files, and the evidence. A handoff
   with no evidence is not a handoff.

Evidence files (one writer each, no seat touches another seat file):

- PLAN.md — Planner
- HANDOFF.md — Developer
- REVIEW.md — Reviewer

## 4. Stop rules

- A BLOCKED stage loops back to the Developer no more than three times.
  On the third BLOCKED, the Planner stops the loop: it splits the
  stage, changes the approach, or marks the stage as skipped with
  the reason written down, and moves on. A loop with no exit burns
  the free-tier budget and the clock.
- No seat claims a pass it did not reproduce. A claim with no
  evidence in the room is BLOCKED.
- No seat asks the human anything after the dispatch, and no seat
  waits for a human reply. If a detail is missing, the Planner
  records the missing detail or question and the evidence, states
  any assumption it proceeds on, and continues; if no safe
  assumption exists, it marks the stage as blocked with the
  question written down and moves to the next stage. The factory
  never deadlocks on a missing answer.
- No seat edits files outside what it owns. If a change outside the
  stage is needed, the seat says so in its handoff and leaves the
  file alone.
- No secret or credential ever goes into a file, a test, a handoff,
  or the room. If a step needs one, the seat stops and says so.
- The run stops cleanly when every stage is APPROVED or skipped
  with a reason. The Planner then posts a short summary for the
  human.

## 5. Verification (what "checked" means here)

The Reviewer is the only seat allowed to say a stage passed, and it
must reproduce the evidence itself:

1. The stage test command from the job message, re-run by the
   Reviewer in the shared folder, exit code 0, with the output in
   REVIEW.md.
2. The Reviewer reads the changed files and checks each numbered
   criterion in the plan against real evidence — not only that the
   suite is green, but that the tests assert what the criteria say
   (a test that passes for any error hides an unmet criterion).
3. Clean-container check, run by the Reviewer before the run closes:
   the service builds and starts from a clean container with no
   outbound network. Every dependency is vendored or baked into
   the image at build time; nothing is downloaded at run time.
   A service that does not start scores zero, so this check is a
   gate, not a nice-to-have.
4. Secrets scan: no API key or credential in the repo. Keys live in
   environment variables only. `agent_config.yaml` and `.env` stay
   out of git.
5. Mandate check: `python3 check_mandate.py mandates/planner.md
   mandates/developer.md mandates/reviewer.md` exits 0 before every
   push. A mandate that gains task detail is fixed by moving the
   detail into the job message, never by rewording it in place.
6. Gate test (before kick-off, on a practice run): add one
   criterion the Developer has no reason to build unprompted, and
   watch the Reviewer name it in a BLOCKED verdict. A gate never
   seen closing is not a gate you can trust.

## 6. The room and the submission

- One room, three seats, plus the human. Seat hello checks and
  working-directory proofs happen in a practice room before the
  submitted run, never in the submitted room: the submitted room's
  only human input is one dispatch message per stage.
- The room export is part of the submission, together with the
  mandates and this file, in one public GitHub repo that a judge
  can clone without a BAND account.
- The video (up to 5 minutes) must include a recording of the BAND
  room that produced the solution. A video without the room
  recording disqualifies the team. Record the room while the run
  is live; do not reconstruct it afterwards.
- Submission form asks for: team name, project name, project
  description, PDF presentation, demo video (YouTube link or
  upload), and the public GitHub repo link.

## 7. What this file does not hold

No task detail. No stage list. No test names. Those arrive with the
task at kick-off and live in the job message and in PLAN.md, which
the Planner writes from the job. If a line in this file ever names
the task, delete it.

## 8. Measured cost and time (fill from the real run, never estimate)

Recorded during the submitted run; one row per stage. Wall-clock is
first dispatch message to the Planner's closing report for that stage.
Tokens and spend come from `usage.json` (Codex session logs); if a
seat does not appear there, write its model, tokens or time, and
spend here instead.

| Stage | Dispatch (date/time) | Closing report | Wall-clock | Tokens in/out per model | Spend |
| --- | --- | --- | --- | --- | --- |
| 1 |  |  |  |  |  |
| 2 |  |  |  |  |  |
| 3 |  |  |  |  |  |
| 4 |  |  |  |  |  |
| Total |  |  |  |  |  |

Human input during the submitted run: one dispatch message per stage,
dispatched only after the previous stage's closing report, and
nothing between dispatches. Practice runs before the submitted run are not counted
above; note their count and rough duration here: ____.

## 9. Rebuild this factory from scratch

1. Install BAND Desktop; create one room with three seats (Planner,
   Developer, Reviewer), each on Codex with its own registration.
2. Clone the challenge checkout; create a fresh, empty result
   repository next to it. Point every seat at that same absolute path.
3. Copy `mandates/` and this `FACTORY.md` into the result repo,
   mandates named after the seats, with the real `Harness:` /
   `Model:` / `Effort:` lines filled in. Commit that as the first
   human commit; no stage code, no secrets.
4. In a separate practice room (never the submitted room), confirm
   each seat answers an @mention and can reply; confirm the
   Developer reports the result repo path and clean git state.
   Clear any saved seat memory afterwards so the submitted run
   starts empty, and confirm the result repo is still clean.
5. Dispatch stage 1 (job message in the dispatch pack), then hands
   off: no steering, approvals, hints or reruns. Dispatch the next
   stage only after the Planner's closing report for the previous one.
6. Before submitting: final isolated harness check per stage,
   `harness check`, `usage.json`, room export, then fill section 8.
