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
2. Read the code that the issue touches, and any design or architecture docs near it.

### Interview

Read `grilling.md` in this skill's folder, and grill the human as it says. The issue is the root of the design tree, and "the user" there is the human. Shipyard adds three rules:

- **Required branches.** The tree must settle every field of `sy template grill`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the human chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.
- **Confirmation.** When the frontier is empty, show a summary: the outcome, then each decision, criterion, out-of-scope item and risk on one line. A correction reopens its branch of the tree. Go on only when the human confirms the summary without changes.

## 3. Store the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft, correct it and run the command again.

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
