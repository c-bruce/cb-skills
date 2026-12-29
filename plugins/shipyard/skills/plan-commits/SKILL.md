---
name: plan-commits
description: "Shipyard: grill the user about a GitHub issue, then plan its commits. Use when the user asks to plan or grill an issue with shipyard."
---

# Plan commits

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:plan-commits #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** the GitHub issue. **Output:** `plan-commits.json`, with the grill in `spec` and the planned commits in `commits`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/shared/setup.md`.

## 2. Read

1. Read the issue: `gh issue view <n> --json title,body,comments`.
2. Read the code that the issue touches, and any design or architecture docs near it.

If `plan-commits.json` exists and the user did not ask for a grill, copy its `spec` to the draft `.shipyard/<n>/plan-commits.draft.json` and go to **Plan the commits**. A grill always starts the tree from the issue alone, even when `plan-commits.json` exists.

## 3. Grill

Read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds two rules:

- **Required branches.** The tree must settle every field of `spec` in `sy template plan-commits`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.

Done when the frontier is empty. Go on to **Write the grill to the draft** without asking the user to confirm it: the user approves the grill together with the plan in **Summary and approval**.

## 4. Write the grill to the draft

Run `sy template plan-commits` to get the format. Write the draft `.shipyard/<n>/plan-commits.draft.json` with `spec` only, before you plan the commits: if this run is interrupted, a new session can go on from it.

## 5. Plan the commits

Plan the commits as the `commit-planning` method says, with the draft's `spec` as the specification and the checks in `work.json` whose `when` is `commit` as the fast checks.

Add them to the draft as `commits`: for each commit, its `files`, its `tdd` (`expected`, or `n/a:` and the reason), and the IDs of its decisions and criteria.

## 6. Summary and approval

Show this summary of the draft as Markdown, outside any code block, with code names in backticks. Show the whole grill, even when this run did not make it:

```markdown
**Plan for #12: <issue title>**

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

**Commits** (4)
- **C1** <title>
  - *Files:* `src/a.ts`, `src/b.ts` · ~80 lines
  - *TDD:* expected
  - *Covers:* D1 · AC1
- **C2** <title>
  - ...
```

Leave out each section that would be empty.

Then ask the user to approve it or say what to change, unless the user asked for no approval. Change the plan until the user approves it. If a change alters the outcome, a decision, a criterion, what is out of scope or a risk, reopen that branch as **Grill** says, write the new `spec` to the draft, plan again from **Plan the commits**, and show the summary again. Done when the user approves the summary without changes, or at once when the user asked for no approval.

## 7. Store the draft

Run `sy put plan-commits .shipyard/<n>/plan-commits.draft.json --issue <n>`. Add `--approved` when the user approved the summary in **Summary and approval**. If the script rejects the draft's format, correct it and run the command again. If it asks for content that the grill did not settle, reopen that branch as **Grill** says. If a correction changes what the user approved, show the summary again for approval.

Tell the user that `plan-commits.json` is stored, whether it is approved, and where the report is.

## Methods

### commit-planning

<method name="commit-planning">

1. For each decision and criterion in the specification, read the code that it changes. Take each commit's files from that code, and estimate its changed lines to keep it *atomic*.
2. Make each commit *atomic*: one change, small enough to review in one sitting (about 200 changed lines, not counting moved code or generated files), its tests included, all fast checks passing.
3. Decide on TDD for each commit: expected when inputs and outputs can test the change. Otherwise, not applicable, with a reason (visual output, glue code, configuration, a refactor that existing tests cover).
4. Put the commits in this sequence: refactors that make the change easy, then types, then logic, then wiring, then removal of dead code.
5. List each decision on every commit that implements part of it. List each criterion on exactly one commit: the first one after which its test can pass.

Done when every decision is on each commit that implements part of it, every criterion is on exactly one commit, and every ID on a commit is in the specification.

</method>
