---
name: plan
description: "Shipyard: plan the commits for a GitHub issue from its stored grill. Use when the user asks to plan the commits of an issue with shipyard."
---

# Plan

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:plan #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `grill.json`. **Output:** `plan.json`.

## 1. Begin

1. If `.shipyard/<n>/grill.json` does not exist, tell the user to run `/shipyard:grill #<n>` first, and end.
2. If `grill` is not `approved` in `sy status --issue <n>`, ask the user to choose: plan anyway, or end and approve it with `/shipyard:grill #<n>`. If the user asked for no approval, do not ask: go on, and tell them that the grill is not approved. Never approve the grill here.

## 2. Plan the commits

Read `grill.json`. Plan the commits as the `commit-planning` method says, with `grill.json` as the specification and the checks in `work.json` whose `when` is `commit` as the fast checks.

Run `sy template plan` to get the format, and write the plan to the draft `.shipyard/<n>/plan.draft.json`: for each commit, its `files`, its `tdd` (`expected`, or `n/a:` and the reason), and the IDs of its decisions and criteria.

## 3. Summary and approval

Show this summary of the plan draft as Markdown, outside any code block, with code names in backticks. After each decision and criterion ID, give a few words of its text from `grill.json`:

```markdown
**Planned commits for #12: <issue title>** (4)

- **C1** <title>
  - *Files:* `src/a.ts`, `src/b.ts` · ~80 lines
  - *TDD:* expected
  - *Covers:* D1 (<a few words>) · AC1 (<a few words>)
- **C2** <title>
  - ...
```

Then ask the user to approve it or say what to change, unless the user asked for no approval. Change the plan until the user approves it, and show the summary again after each change. If a change alters the outcome, a decision, a criterion, what is out of scope or a risk, it belongs to the grill: name the decision to change, tell the user to run `/shipyard:grill #<n> change <D>`, and end. Done when the user approves the summary without changes, or at once when the user asked for no approval.

## 4. Store the plan

Run `sy put plan .shipyard/<n>/plan.draft.json --issue <n>`. Add `--approved` when the user approved the summary in **Summary and approval**. If the script rejects the draft, correct it and run the command again. If a correction changes a plan that the user approved, show the summary again for approval.

Tell the user that the plan is stored, whether it is approved, and where the report is.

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
