---
name: plan-commits
description: "Shipyard: plan the commits for a GitHub issue from its stored grill. Use when the user asks to plan the commits of an issue with shipyard."
---

# Plan commits

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:plan-commits #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `grill.json`. **Output:** `plan-commits.json`.

## 1. Begin

1. If `.shipyard/<n>/grill.json` does not exist, tell the user to run `/shipyard:grill #<n>` first, and end.
2. If `grill` is not `approved` in `sy status --issue <n>`, ask the user to choose: plan anyway, or end and approve it with `/shipyard:grill #<n>`. If the user asked for no approval, do not ask: go on, and tell them that the grill is not approved. Never approve the grill here.

## 2. Plan the commits

Read `grill.json`. Plan the commits as the `commit-planning` method says, with `grill.json` as the specification and the checks in `work.json` whose `when` is `commit` as the fast checks.

Run `sy template plan-commits` to get the format, and write the planned commits to the draft `.shipyard/<n>/plan-commits.draft.json`: for each commit, its `files`, its `tdd` (`expected`, or `n/a:` and the reason), and the IDs of its decisions and criteria.

## 3. Store the planned commits

Run `sy put plan-commits .shipyard/<n>/plan-commits.draft.json --issue <n>`. If the script rejects the draft, correct it and run the command again.

## 4. Summary and approval

Show this summary of `plan-commits.json` as Markdown, outside any code block, with code names in backticks. After each decision and criterion ID, give a few words of its text from `grill.json`:

```markdown
**Planned commits for #12: <issue title>** (4)

- **C1** <title>
  - *Files:* `src/a.ts`, `src/b.ts` · ~80 lines
  - *TDD:* expected
  - *Covers:* D1 (<a few words>) · AC1 (<a few words>)
- **C2** <title>
  - ...
```

If the user asked for no approval, do not ask for it: the planned commits stay not approved. Otherwise, ask the user to approve them or say what to change:

- **A change to the commits:** change the draft, run **Store the planned commits** again, and show the summary again.
- **A change to the grill** (the outcome, a decision, a criterion, what is out of scope or a risk): name the decision to change, tell the user to run `/shipyard:grill #<n> change <D>`, and end.
- **Approval:** run `sy approve plan-commits --issue <n>`.

Done when the user approves the summary without changes, or at once when the user asked for no approval.

Tell the user whether the planned commits are approved, where the report is, and that the next step is `/shipyard:implement #<n>`. Do not start it.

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
