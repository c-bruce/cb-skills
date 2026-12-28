---
name: implement
description: "Shipyard: implement the planned commits in .shipyard/<n>/plan-commits.json one at a time, with TDD, or fix the review findings that the user names. Use when an issue has planned commits and the user asks to implement them or to fix review findings, optionally reviewing each commit."
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:implement #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `plan-commits.json`, not stale. In a fix run, also every planned commit and `review.json`. **Output:** commits on the issue branch, each with an entry in `implement.json`.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit). Use the mode that the user asks for in this run.

**Run:** a planned run (default) makes the planned commits. A fix run makes fix commits, when the user asks to fix review findings, for example `/shipyard:implement #1234 fix R1 R3`.

## 1. Begin

Do these checks in order. At the first one that is true, tell the user what the last column says, and end. A stop stays in place.

| Run | Look at | End if | Tell the user |
|---|---|---|---|
| both | `.shipyard/<n>/plan-commits.json` | it does not exist | this needs `plan-commits.json` |
| fix | `.shipyard/<n>/review.json` | it does not exist, or has no open findings | a fix run needs a review with open findings |
| both | `sy status --issue <n>` | `plan-commits` is `stale` | `plan-commits.json` is stale: `grill.json` changed after it was made |
| both | `sy progress --issue <n>` | it reports errors | the errors |
| fix | `next` in `sy progress` | it is not null | a fix run needs every planned commit |
| fix | changed files | there are any | the files, to commit or discard |
| planned | changed files, when `next` is not null | any is not in the `files` of `next` | the files, to commit or discard |

In a planned run, keep uncommitted changes to the `files` of `next`: they are an earlier run's work.

If `implement` is `stopped` in `sy status`, tell the user its `reason`, and ask them to choose:

| Choice | Offer in | Do |
|---|---|---|
| Carry on | planned run | Run `sy stop --clear --issue <n>`. Go on from `next`. |
| Start over | planned run | Do **Start over**. |
| Restart | fix run | Run `sy stop --clear --issue <n>`. `fixed_since_review` in `sy progress` shows what is already fixed. |
| Leave it | both | End. |

**Start over:**

1. Run `sy start-over --issue <n>`. It changes nothing. Show the user its output: the commit that the branch goes back to (`to`), the commits that it `removes` (with any merges from the base branch and commits made by hand), the uncommitted changes that it `discards`, the untracked files that it `leaves`, and the names that it `archives` the record of the commits and the review under.
2. Ask the user to confirm that these commits and changes can go, and which of the files in `leaves` to delete, if any. If they do not confirm, end.
3. Run `sy start-over --confirm <preview> --issue <n>`, with the `preview` value from step 1. It also clears the stop. If it says that the branch or the files changed since the preview, go back to step 1. Delete only the untracked files that the user named.
4. Go through the checks in **Begin** again.

## 2. Choose the commits

**Planned run:** make the planned commits in sequence, from `next`. If `next` is null, go to **Final checks**.

**Fix run:**

1. Take the findings that the user names. If they name none, show the open findings in `review.json` (ID, severity and finding) and ask which to fix.
2. Leave out each one that is not `open` in `review.json`, and tell the user its state (`accepted`, `fixed`, `superseded`, or not in the review).
3. Leave out each one in `fixed_since_review` in the `sy progress` output, and tell the user: an earlier fix run since the latest review fixed it.
4. If none is left, tell the user, and go to **Final checks**.
5. Make one fix commit for each finding, in the order of the findings. One commit may fix several findings when their fixes touch the same code and cannot be split cleanly.

## 3. Make each commit

There are two kinds of commit: a planned commit, and a fix commit, which fixes findings or a failed final check. The steps are the same for each; where a step names a row, use the column for the commit:

| | Planned commit | Fix commit: findings | Fix commit: failed check |
|---|---|---|---|
| **Read** | the planned commit in `plan-commits.json`, the text of its `decisions` and `acceptance` in `grill.json`, and its `files` | each finding's `file`, `line`, `finding`, `evidence` and `suggestion`, and the code that it names | the output of the check, and the change that made it fail |
| **Method** | `red-green-refactor` method | `red-green-refactor` method | `fix-loop` method |
| **Specification** | the issue and `grill.json` | the finding | the failed check |
| **Criteria** | the planned commit's `acceptance` | the finding | none |
| **Red and Green** | when `tdd` is `expected` | when a test can show the finding | never |
| **Heading** | `C2 of 5: <title>` | `Fix for R1` or `Fix for R1, R3` | `Fix for check e2e` |
| **Source line** | `**Covers:** D2 · AC1` | `**Fixes:** R1` | `**Fixes:** check e2e` |
| **Done when** | `next` is the following commit, or null after the last one | the commit is in `extra`, with its findings in `fixes` | the commit is in `extra`, with the check in `fixes_checks` |

1. Read what the **Read** row names.
2. Make the change as the **Method** row says, with the **Specification** and **Criteria** rows as its specification and criteria. Do **Red** and **Green** only as that row says.
3. Run every check in `.shipyard/<n>/work.json` whose `when` is `commit`, as the `fix-loop` method says.
4. Stage only the files this commit changed, each by path.
5. Write the draft entry as **Entry** says, and the commit message in the message style of the repo (see `git log --oneline -20`). When the entry has a `flag` deviation, the body says in ordinary prose what it changes.
6. **User-review mode only:** do **User review**.
7. Run `sy record .shipyard/<n>/implement.draft.json --issue <n>`. If it rejects the entry, correct the draft and run it again. It prints the ID line, for example `Shipyard-Id: 12-k7f2`.
8. Commit, with the ID line on a line of its own in the message, exactly as printed. Git hooks are checks: handle a failed hook as the `fix-loop` method says, then commit with the same ID line.
9. Run `sy progress --issue <n>`. Done when it reports no errors and the **Done when** row is true. If this commit is in `by_hand`, or its ID has no entry, the ID line is missing or wrong. Correct the message with `git commit --amend`.

### User review

The user reads the diff in their editor. Show them this review block as Markdown, with the line counts from `git diff --cached --numstat`. Take its heading and its source line from the table. Take the TDD and the deviations from the draft entry. Put only the commit message in a code block, so its line breaks show exactly. It has no ID line yet:

````markdown
**C2 of 5: <title>**

**Changed**
- `src/tracker.ts` (modified, +18 −4): <what changed, in a few words>
- `test/tracker.test.ts` (added, +42): <what it tests>

**Covers:** D2 · AC1

**TDD:** red-seen

**Deviations**
- *(flag)* <what> *Why:* <why>

**Commit message**
```text
<subject>

<body>
```

**Next:** C3 <title>
````

After the last planned commit, or the last fix of a finding, write `Next: final checks`. Leave out **Next** when the commit fixes a failed check, and **TDD** and **Deviations** when the entry has none.

Ask the user to approve it or to say what to change. Change the code, the draft entry or the message as they ask, and show the block again, until they approve. If their changes make the diff of a planned commit depart from what was planned, add a deviation to the draft. When they approve, set `reviewed_by` in the draft.

## 4. Entry

Each commit has one entry in `implement.json`, which `sy record` makes from the draft `.shipyard/<n>/implement.draft.json`. Run `sy template implement` to get the format. Write the draft with a file tool, not through the shell, so that no quoting changes its text.

| Key | Planned commit | Fix commit |
|---|---|---|
| `planned_commit` | `"C2"` | null |
| `fixes` | `[]` | each finding (`"R1"`), or the check (`"check e2e"`) |
| `tdd` | yes | for findings; null for a check |
| `deviations` | one for each deviation | only when the fix of a check changes what the user would see: `flag` |
| `reviewed_by` | `"<name> <<email>>"` in user-review mode, otherwise null | the same |

- **`tdd`:** `red-seen` if you saw the test fail in **Red**. `n/a: test passed before the change` if it passed in **Red**, before the code existed; on a planned commit, also add a minor deviation that says so. Otherwise `n/a: <reason>`: on a planned commit, its `tdd` text in `plan-commits.json`.
- **`fixes`:** a finding is a claim: the next review checks it. For a check, use the name of a final check in `work.json`, and say in the commit body which commit made it fail.
- **`reviewed_by`:** from `git config user.name` and `git config user.email`.

To change an entry after `sy record`, change the draft and run `sy record` again with `--id <id>`. It replaces the whole entry and keeps the ID, so the commit stays as it is. An entry whose commit was never made, for example after an interrupted run, is ignored: record a new one.

A deviation is a difference from what was planned. Its impact is one of:

- `minor`: only you need to know. For example: a different file, a helper, or a case that a criterion needs.
- `flag`: the user must see it. For example: a public API change that the planned commits do not include, or a grill assumption that is false.

## 5. Final checks

Run every check whose `when` is `final`. If one fails, make a fix commit for it, as **Make each commit** says. Then run the final checks again. Stop when the `fix-loop` method says to stop.

When they all pass, run `sy progress --issue <n>`. Done when it reports no errors and `next` is null.

## 6. Stop

Stop at any time if:

- a change would break or change a decision;
- a change needs work in the grill's `out_of_scope`;
- a planned commit needs work that no decision or criterion asks for;
- a planned commit needs more than one git commit: that changes the planned commits;
- a check still fails when the `fix-loop` method says to stop;
- a file that you did not change has changed while you work.

Run `sy stop --issue <n> [--commit <C> | --finding <R>] --reason "<what happened. The choice that the user must make.>"`. Give `--commit` when a planned commit is in progress, `--finding` with the first finding of a fix commit in progress, and neither when the commit fixes a failed check. Tell the user, and end.

## 7. Summary

Show this summary as Markdown, outside any code block, with code names in backticks. Take each sha, TDD and deviation from the `sy progress` output, and the check names from `work.json`:

```markdown
**Implemented #12: <issue title>**

**Result:** <n> planned commits and <n> fixes of failed checks. The final checks pass.

**Commits**
- **C1** `<short sha>` <title>
  - *TDD:* red-seen
- **C2** `<short sha>` <title>
  - *TDD:* n/a: <reason>
  - *Deviation (flag):* <what> *Why:* <why>
  - *Minor deviations:* <n>
- `<short sha>` <subject>
  - *Fixes:* check e2e

**Flagged for you**
1. C2: <what>

**Checks:** <commit checks> passed after each commit. <final checks> passed at the end.

The report is at:
<where the report is>
```

In a fix run, show only the commits that this run made, and change these parts:

| Part | Fix run |
|---|---|
| Title | `**Fixed findings for #12: <issue title>**` |
| Result | `<n> fixes of findings and <n> fixes of failed checks. The final checks pass.` |
| Each fix of findings | `` `<short sha>` <subject> ``, then `*Fixes:* R1 · R3` and `*TDD:* red-seen` below it |
| Before the report | ``Run `/shipyard:review #12` for the next round: it checks each fix.`` |

List the fixes of failed checks last, in the order they were made. Leave out **Flagged for you** when no deviation is `flag`, and each part that would be empty. Done when every commit and every flagged deviation is in the summary.

## Methods

### red-green-refactor

<method name="red-green-refactor">

With no TDD, skip **Red** and **Green**: write the code, then go to **Refactor**.

1. **Red.** Write the test that each criterion names (with no criteria, a test of the change), run it, and see it fail for the correct reason.
2. **Green.** Write the code.
3. **Refactor.** Keep the tests *green*, and make the code that the change adds or changes simple to read for someone who meets it cold. With no TDD, there is no new test yet, so the checks that follow prove that the behaviour is unchanged. Take the diff through these passes, in order:
   1. **Delete** what the change does not need now: unused code, parameters and imports, options that no criterion asks for, and comments that repeat the code.
   2. **Reuse:** where the repo already has a helper, replace the new code with it.
   3. **Inline** each function, class or layer that the change added if it has one caller and only passes work to other code.
   4. **Merge** logic that the change repeats into one place, when the copies would change for the same reason.
   5. **Clarify** each new line for that reader: early returns in place of nested conditions, a named variable for a magic value or a long expression, and one level of detail in each function.
   6. **Name** each new thing with the words of the specification.

   Follow the conventions in the repo's docs, such as CLAUDE.md, AGENTS.md and contributing guides. Where nearby code differs from them, follow the docs. Code outside the change stays as it is. Done when the tests are green and the whole diff has been through each pass.

</method>

### fix-loop

<method name="fix-loop">

Run the checks. If one fails, fix it and run the checks again. Keep going while each attempt changes the failure. Stop when an attempt leaves the same failure as the one before, or when the fix is out of scope.

A failed git hook is a failed check. Do not use `--no-verify`.

</method>
