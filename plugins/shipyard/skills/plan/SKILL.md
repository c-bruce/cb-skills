---
name: plan
description: "Shipyard: grill the user about a GitHub issue, then plan its commits. Use when the user asks to plan or grill an issue with shipyard."
---

# Plan

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:plan #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** the GitHub issue. **Output:** `grill.json` and `plan.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

## 2. Read

1. Read the issue: `gh issue view <n> --comments`.
2. Read the code that the issue touches, and any design or architecture docs near it.

If `grill.json` exists and the user did not ask for a grill, go to **Plan the commits**. A grill always starts the tree from the issue alone, even when `grill.json` exists.

## 3. Grill

Read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds three rules:

- **Required branches.** The tree must settle every field of `sy template grill`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.
- **Confirmation.** When the frontier is empty, show this summary as Markdown, outside any code block, with code names in backticks, then ask the user to confirm it or say what to change:

  ```markdown
  **Grill for #12: <issue title>**

  **Outcome:** <one sentence>

  **Decisions**
  - **D1** <decision>
    - *Rejected:* <alternative>

  **Criteria**
  - **AC1** <criterion>
    - *Test:* <test>

  **Out of scope**
  - <item>

  **Risks**
  - <risk>
  ```

  A correction reopens its branch of the tree. Go on only when the user confirms the summary without changes.

## 4. Store the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft's format, fix the draft and run the command again. If it asks for content that the grill did not settle, reopen that branch as **Grill** says, then store the grill again.

If the user asked only for a grill, tell them that the grill is stored, and stop.

## 5. Plan the commits

Run `sy template plan` to get the format. Write the draft `.shipyard/<n>/plan.draft.json`. For each decision and criterion in `grill.json`, read the code that it changes. Take each commit's `files` from that code, and estimate its changed lines to keep it *atomic*.

Make each commit *atomic*: one change, small enough to review in one sitting (about 200 changed lines, not counting moved code or generated files), its tests included, all commit checks passing. Set its `tdd` to `expected` when inputs and outputs can test the change. Otherwise, give `n/a:` and a reason (visual output, glue code, configuration, a refactor that existing tests cover).

Put commits in this sequence: refactors that make the change easy, then types, then logic, then wiring, then removal of dead code. List each decision on every commit that implements part of it. List each criterion on exactly one commit: the first one after which its test can pass.

Done when every decision is on each commit that implements part of it, every criterion is on exactly one commit, and every ID on a commit is in `grill.json`.

## 6. Approval (optional)

Do this step only if the user asked to approve the plan. Show the plan as Markdown, outside any code block, with code names in backticks, then ask the user to approve it or say what to change:

```markdown
**Plan for #12: <issue title>, 4 commits**

- **C1** <title>
  - *Files:* `src/a.ts`, `src/b.ts` · ~80 lines
  - *TDD:* expected
  - *Covers:* D1 · AC1
- **C2** <title>
  - ...
```

Change the plan until the user approves it. If a change that the user asks for alters a decision or criterion, reopen that branch as **Grill** says, run **Store the grill** again, and plan again from **Plan the commits**.

## 7. Store the plan

Run `sy put plan .shipyard/<n>/plan.draft.json --issue <n>`. Add `--approved` if the user approved the plan in **Approval**. If the script rejects the draft, correct it and run the command again. If a correction changes a plan that the user approved, show it again for approval.

Tell the user the number of commits and where the report is.
