---
name: plan
description: "Shipyard: grill the user about a GitHub issue, then plan it as small, reviewable commits in .shipyard/<n>/plan.json. Use when the user asks to plan or grill an issue with shipyard."
---

# Plan

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:plan #1234`. **Output:** `grill.json` and `plan.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

## 2. Read

1. Read the issue: `gh issue view <n> --comments`.
2. Read the code that the issue touches, and any design or architecture docs near it.

If `grill.json` exists and the user asked for neither a grill nor a new grill, go to **Plan the commits**.

## 3. Grill

Read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds three rules:

- **Required branches.** The tree must settle every field of `sy template grill`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.
- **Confirmation.** When the frontier is empty, show a summary: the outcome, then each decision, criterion, out-of-scope item and risk on one line. A correction reopens its branch of the tree. Go on only when the user confirms the summary without changes.

## 4. Store the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft's format, fix the draft and run the command again. If it asks for content that the grill did not settle, ask the user about that branch first.

If the user asked only for a grill, tell them that the next step is `/shipyard:plan #<n>`, and stop.

## 5. Plan the commits

Run `sy template plan` to get the format. Write the draft `.shipyard/<n>/plan.draft.json`. For each decision and criterion in `grill.json`, read the code that it changes. Take each commit's `files` and size from that code.

Make each commit *atomic*: one change, small enough to review in one sitting (about 200 changed lines, not counting moved code or generated files), its tests included, all commit checks passing. Set its `tdd` to `expected` when inputs and outputs can test the change. Otherwise, give `n/a:` and a reason (visual output, glue code, configuration, a refactor that existing tests cover).

Put commits in this sequence: refactors that make the change easy, then types, then logic, then wiring, then removal of dead code. List each decision on every commit that implements part of it. List each criterion on exactly one commit: the first one after which its test can pass.

## 6. Approval (optional)

Do this step only if the user asked to approve the plan. Show the commits as a short list: ID, title, decisions, criteria. Change the plan until the user approves it. Each time you show the plan is one round, including the one the user approves. If a change that the user asks for alters a decision or criterion, reopen that branch as **Grill** says, run **Store the grill** again, and plan again from **Plan the commits**.

## 7. Store the plan

Run `sy put plan .shipyard/<n>/plan.draft.json --issue <n>`. Add `--approved-rounds <count>` if **Approval** occurred. If the script rejects the draft, correct it and run the command again. If it says a decision or criterion has no commit, add it as **Plan the commits** says. If a correction changes a plan that the user approved, show it again as a new round.

Tell the user the number of commits and where the report is.
