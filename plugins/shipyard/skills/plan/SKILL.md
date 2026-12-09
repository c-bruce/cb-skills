---
name: plan
description: Plan the commits for a GitHub issue from a grill. Uses grill.json from the grill skill, or captures a grill from this conversation (for example grill-me), or runs the grill skill. Writes plan.json, a list of small, reviewable commits. Optional human approval of the plan.
---

# Plan

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number. **Output:** `grill.json` and `plan.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

## 2. Get the grill

Use the first source that applies:

1. `grill.json` exists and the human did not ask for a new grill. Go to step 4.
2. A grill for this issue is in this conversation, for example from grill-me. Capture it in step 3. Source: `session`.
3. The human tells you to use the issue body as the grill. Capture it in step 3. Source: `issue`.
4. There is no grill. Read `<plugin root>/skills/grill/SKILL.md` and do its steps 2 to 4. Then go to step 4 of this skill.

## 3. Capture the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json`. The grill must cover:

- the outcome;
- each decision, with its rationale and the rejected alternatives;
- each criterion, with the test that proves it;
- what is out of scope;
- the risks.

Use the human's final answer, not an earlier answer that they changed. If an item is missing or two items disagree, ask the human now, in one message.

Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`.

## 4. Plan the commits

Run `sy template plan` to get the format. Write the draft `.shipyard/<n>/plan.draft.json`. Make each commit:

- do one thing;
- easy to review in five minutes (approximately 200 changed lines or fewer);
- keep all commit checks passing, with its tests in the same commit;
- set `tdd` to `expected` when inputs and outputs can test the change. Otherwise, give `n/a:` and a reason (visual output, glue code, configuration, a refactor that existing tests cover).

Put commits in this sequence: refactors that make the change easy, then types, then logic, then wiring, then removal of dead code. Each decision and each criterion must be in one or more commits.

## 5. Approval (optional)

Do this step only if the human asked to approve the plan. Show the commits as a short list: ID, title, decisions, criteria. Change the plan until the human approves it. Count the rounds.

## 6. Store the plan

Run `sy put plan .shipyard/<n>/plan.draft.json --issue <n>`. Add `--approved-rounds <count>` if step 5 occurred. If the script rejects the plan, correct the draft and run the command again.

Tell the human the number of commits and where the report is.
