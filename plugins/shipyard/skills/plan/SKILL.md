---
name: plan
description: Grill the human about a GitHub issue, then plan its commits. Writes grill.json and plan.json, a list of small, reviewable commits. Optional human approval of the plan.
---

# Plan

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:plan #1234`. **Output:** `grill.json` and `plan.json`. If the human asks only for a grill, stop after **Store the grill**.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

If `grill.json` exists and the human did not ask for a new grill, go to **Plan the commits**.

## 2. Grill

### Read

1. Read the issue: `gh issue view <n> --comments`.
2. Read the repo documents that set conventions (README, ARCHITECTURE, CLAUDE.md, AGENTS.md) and the code that the issue touches.

### Interview

Find each decision that the issue needs. Then settle them one by one.

- Ask one question at a time.
- With each question, give your recommended answer and the reason for it.
- If the code can answer a question, read the code. Do not ask the human.
- Ask first the questions whose answers other questions depend on.
- If an answer is vague, or disagrees with an earlier answer or with the code, say so and ask again.
- When a decision is settled, record it with its rationale and the alternatives that the human did not accept.

Continue until all of these are settled:

- **outcome**: what is true when the issue is complete;
- **decisions**: each choice that the work needs;
- **criteria**: each acceptance criterion, with the test that proves it;
- **out of scope**: what this issue does not do;
- **risks**: what can go wrong.

### Confirm

Show a short summary: the outcome, then each decision, criterion, out-of-scope item and risk on one line. Ask the human to confirm or correct it. Apply the corrections.

## 3. Store the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json` with `source` set to `grill`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft, correct it and run the command again.

If the human asked only for a grill, tell them that the next step is `/shipyard:plan #<n>`, and stop.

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

Run `sy put plan .shipyard/<n>/plan.draft.json --issue <n>`. Add `--approved-rounds <count>` if **Approval** occurred. If the script rejects the plan, correct the draft and run the command again.

Tell the human the number of commits and where the report is.
