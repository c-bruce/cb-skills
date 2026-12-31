---
name: plan-commits
description: "Shipyard: grill the user about a GitHub issue, then plan its commits. Use when the user asks to plan an issue's commits or grill an issue with shipyard."
---

# Plan commits

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Issue:** an issue number, for example `/shipyard:plan-commits #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user.

**Needs:** the GitHub issue.

**Output:** `plan-commits.json`, with the specification in `spec` and the planned commits in `commits`.

## 1. Begin

Run `sy begin plan-commits --issue <n>`. If it fails, tell the user its error, and end. If `setup` is true, do `<plugin root>/shared/setup.md`.

If `choices` is empty, this is a first run: go to **Do the job**. Otherwise, an earlier run left something. Tell the user what:

- `draft`: the draft `.shipyard/<n>/plan-commits.draft.json` of a run that did not finish. It holds only the specification (`spec`), or also the planned commits (`commits`).
- `stored`: `plan-commits.json`, which is `approved` or `not_approved`.

Ask them to choose one of `choices`, unless their request already says which:

| Choice | Do |
|---|---|
| `continue` | Go on from the draft, or with no draft from the stored file. |
| `plan_again` | Keep the specification, and plan the commits again. |
| `new_grill` | Grill again, from the issue alone. An earlier draft stays until **Write the specification to the draft** replaces it, so an abandoned grill loses nothing. |
| `not_now` | End. Change nothing. |

For each choice but `not_now`, go to **Do the job**.

## 2. Do the job

### Input

Run `sy input plan-commits --issue <n>`. When the user made a choice in **Begin**, add it, for example `--choice continue`. If it fails, tell the user its error, and end. It prints the path of a JSON file. Read it. Before a grill, do not read the draft or the stored file: the input has all that the user chose to keep. It has:

- `issue`: its `number`, `title` and `url`. Read the issue with `gh issue view <number> --json title,body,comments`.
- `checks`: each check has a `name`, a `cmd` and a `when` (`commit` or `final`).
- `spec`: the specification to go on from, or null when the grill must set it.
- `planned_commits`: the planned commits to go on from, or null when you must plan them.

### Job

Start with what the input has:

| `spec` | `planned_commits` | Do |
|---|---|---|
| null | null | Do each step below. |
| yes | null | Remove `commits` from the draft, or with no draft write one with `spec`. Go to **Plan the commits**. |
| yes | yes | With no draft, write one with both: `planned_commits` goes in the draft as `commits`. Go to **Output**. |

The draft is `.shipyard/<n>/plan-commits.draft.json`, in the format that `sy template plan-commits` prints.

#### Grill

Read the code that the issue touches, and any design or architecture docs near it. Then read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds two rules:

- **Required branches.** The tree must settle every field of `spec` in the format: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the `why` of the choice.

Done when the frontier is empty. Go on to **Write the specification to the draft** without asking the user to confirm it: the user approves the specification together with the planned commits, after the **Summary**.

#### Write the specification to the draft

Write the draft with `spec` only, in place of any earlier draft. Do this before you plan the commits: if this run is interrupted, a new session can go on from the draft.

#### Plan the commits

Plan the commits as the `commit-planning` method says, with the draft's `spec` as the specification and the checks whose `when` is `commit` as the fast checks.

Add them to the draft as `commits`: for each commit, its `files`, its `tdd` (`expected`, or `n/a:` and the reason), and the IDs of its decisions and criteria.

### Output

1. Check the draft as the `stand-alone-check` method says, with the draft's `spec` as the specification: the reviewer never sees this conversation, and implement can run in a new session. Put each missing fact in the `why` of the decision that it supports, or of the commit that needs it. When the check finds a question that the user has not answered, reopen that branch as **Grill** says, then go on from **Write the specification to the draft**.
2. Run `sy put plan-commits .shipyard/<n>/plan-commits.draft.json --issue <n>`. It stores the file as not approved. If it rejects the draft's format, correct it and run the command again. If it asks for content that the grill did not settle, reopen that branch in the same way.

Keep the draft until the run ends.

## 3. Summary

Show this summary of `plan-commits.json` as Markdown, outside any code block, with code names in backticks. Show the whole specification, even when this run did not make it:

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

The report also has the reasoning for each decision and commit.

The report is at:
<where the report is>
```

Leave out each section that would be empty.

Done when the outcome, every decision, every rejected alternative, every criterion with its test, every out-of-scope item, every risk and every commit is in the summary.

## 4. Act on the user's response

If the user asked for no approval, do only **End**: the stored file stays not approved. Otherwise, ask the user to approve it or say what to change.

1. **Change.** If a change alters the outcome, a decision, a criterion, what is out of scope or a risk, reopen that branch as **Grill** says, then go on from **Write the specification to the draft**. That removes the commits planned for the old specification, so an interrupted run cannot go on with them. After any other change, update the draft and go on from **Output**.
2. **Approval.** When the user approves the summary without changes, run `sy approve plan-commits --issue <n>`.
3. **End.** Delete the draft. Tell the user that `plan-commits.json` is stored, and whether it is approved.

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

### stand-alone-check

<method name="stand-alone-check">

Check that each commit can be made by someone who has only the specification, the commits, the issue and the code.

1. Take each commit in turn. Read only the commit, the decisions and criteria that it lists, and the files that it names. Do not use what you remember from the conversation.
2. List what that person would have to guess. For example: the reason for a decision, how the code works now when the change depends on it, an exact name or value, where the specification departs from the issue, or what an earlier commit leaves for this one.
3. Settle each item on the list. When the conversation or the code has the answer, add it to the decision that it supports or the commit that needs it. When nobody has made the choice, it is an open question for the user: do not answer it yourself.

After a change to commits that passed, check the commits that changed, and each commit that lists a changed decision or criterion.

Done when no commit leaves anything to guess and no question is open.

</method>
