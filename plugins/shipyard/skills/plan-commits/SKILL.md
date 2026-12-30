---
name: plan-commits
description: "Shipyard: grill the user about a GitHub issue, then plan its commits. Use when the user asks to plan an issue's commits or grill an issue with shipyard."
---

# Plan commits

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:plan-commits #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** the GitHub issue. **Output:** `plan-commits.json`, with the specification in `spec` and the planned commits in `commits`.

## 1. Begin

Run `sy begin plan-commits --issue <n>`. If it fails, tell the user its error, and end. If `setup` is true, do `<plugin root>/shared/setup.md`.

If `choices` is empty, go to **Read** for a new grill. Otherwise, an earlier run left something. Tell the user what:

- `draft`: the draft `.shipyard/<n>/plan-commits.draft.json` of a run that did not finish. It holds only the specification (`spec`), or also the planned commits (`commits`).
- `stored`: `plan-commits.json`, which is `approved` or `not_approved`.

Ask them to choose one of `choices`, unless their request already says which:

| Choice | Do |
|---|---|
| `continue` | With no draft, copy `spec` and `commits` from the stored file to the draft. If the draft has `commits`, go to **Store the draft**, otherwise to **Plan the commits**. |
| `plan_again` | Keep the draft's `spec`, or with no draft copy it from the stored file. Remove the draft's `commits`. Go to **Plan the commits**. |
| `new_grill` | Go to **Read**. An earlier draft stays until **Write the specification to the draft** replaces it, so an abandoned grill loses nothing. |
| `not_now` | End. Change nothing. |

## 2. Read

1. Read the issue: `gh issue view <n> --json title,body,comments`.
2. Read the code that the issue touches, and any design or architecture docs near it.

A new grill starts the tree from the issue alone: do not read the draft or the stored file.

## 3. Grill

Read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds two rules:

- **Required branches.** The tree must settle every field of `spec` in `sy template plan-commits`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.

Done when the frontier is empty. Go on to **Write the specification to the draft** without asking the user to confirm it: the user approves the specification together with the planned commits in **Summary and approval**.

## 4. Write the specification to the draft

Run `sy template plan-commits` to get the format. Write the draft `.shipyard/<n>/plan-commits.draft.json` with `spec` only, in place of any earlier draft. Do this before you plan the commits: if this run is interrupted, a new session can go on from the draft.

## 5. Plan the commits

Plan the commits as the `commit-planning` method says, with the draft's `spec` as the specification and the checks in `work.json` whose `when` is `commit` as the fast checks.

Add them to the draft as `commits`: for each commit, its `files`, its `tdd` (`expected`, or `n/a:` and the reason), and the IDs of its decisions and criteria.

## 6. Store the draft

Run `sy put plan-commits .shipyard/<n>/plan-commits.draft.json --issue <n>`. It stores the file as not approved. If the script rejects the draft's format, correct it and run the command again. If it asks for content that the grill did not settle, reopen that branch as **Grill** says, then go on from **Write the specification to the draft**.

## 7. Summary and approval

Show this summary of the draft as Markdown, outside any code block, with code names in backticks. Show the whole specification, even when this run did not make it:

```markdown
**Planned commits for #12: <issue title>**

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

If the user asked for no approval, go to **Finish**: the stored file stays not approved.

Otherwise, ask the user to approve it or say what to change. If a change alters the outcome, a decision, a criterion, what is out of scope or a risk, reopen that branch as **Grill** says, then go on from **Write the specification to the draft**. That removes the commits planned for the old specification, so an interrupted run cannot go on with them. After any other change, update the draft and go on from **Store the draft**.

When the user approves the summary without changes, run `sy put plan-commits .shipyard/<n>/plan-commits.draft.json --approved --issue <n>`.

## 8. Finish

Delete the draft `.shipyard/<n>/plan-commits.draft.json`. Tell the user that `plan-commits.json` is stored, whether it is approved, and where the report is.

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
