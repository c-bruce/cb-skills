---
name: implement
description: "Shipyard: implement the planned commits in .shipyard/<n>/plan-commits.json one at a time, with TDD, or fix the review findings that the user names. Use when shipyard's planned commits exist and the user asks to implement them or to fix review findings, optionally reviewing each commit."
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:implement #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `plan-commits.json`. In a fix run, also every planned commit and `review.json`.

**Output:** commits on the issue branch, each with an entry in `implement.json`.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit). Use the mode that the user asks for in this run.

**Run:** a planned run (default) makes the planned commits. A fix run makes fix commits, when the user asks to fix review findings, for example `/shipyard:implement #1234 fix R1 R3`.

**Findings to fix**, in a fix run: the ones that the user names, or chooses when they name none, and the ones that an earlier run stopped on. Leave out any that the user accepted.

## 1. Begin

Run `sy begin implement --issue <n>`. In a fix run, add `--fix` and the findings that the user names, for example `--fix R1 R3`, or `--fix` alone when they name none.

If it fails, tell the user its error, and end. If `end` is not null, tell the user the reason, and end. A stop stays in place.

If `choices` is not empty, an earlier run stopped. If `stop` names `findings` and this is a planned run, make it a fix run: run `sy begin` again with `--fix` and those findings. If its `end` says that no finding is open, the user has accepted them all: keep the planned run. Then do **Ask about the stop**.

**Ask about the stop:** tell the user the `reason` in `stop`, with its `commit` or `findings`, and ask them to choose one of `choices`:

| Choice | Do |
|---|---|
| `carry_on` | Do **Clear the stop**, then go on with the planned commits. |
| `start_over` | Do **Start over**. |
| `restart` | Do **Clear the stop**, then go on with the findings to fix. |
| `leave` | End. The stop stays. |

After a stop that an earlier run left, go on with this step. After a stop in this run, go on from where you stopped, with the input that you have: `sy input` can refuse the uncommitted files of the commit in progress.

**Fix run:** tell the user each finding in `skipped`, with its reason. When `sy begin` gives `open`, the user named none: show those findings (ID, severity and finding) and ask which to fix. If there are then no findings to fix, tell the user, and go on without `--fix`: only the final checks are left.

## 2. Do the job

### Input

Run `sy input implement --issue <n>`. In a fix run, add `--fix` and the findings to fix. If it fails, tell the user its error, and end. It prints the path of a JSON file. Read it, even when this conversation already has the grill or the review: trust the file over what you remember. It has:

- `issue`: its `number`, `title` and `url`. Read the issue with `gh issue view <number> --json title,body,comments`.
- `checks`: each check has a `name`, a `cmd` and a `when` (`commit` or `final`).
- `spec`: `outcome`, `decisions` (D1..., each with its `rejected` alternatives), `acceptance` (AC1..., the criteria, each with its `test`), `out_of_scope` and `risks`. The user set these. They are the specification.
- `planned_commits`: the commits (C1...) with their `title`, `why`, `files`, `decisions`, `acceptance` and `tdd`.
- `progress`: what is on the branch, as `sy progress` prints it. `next` is the planned commit to make, or null after the last one. `by_hand` lists the commits that the user made by hand: read them with `git show`.
- `keep`: uncommitted files that an earlier run left for `next`. Keep their changes, and go on from them.
- `answers`: what the user said about each earlier stop, with the stop's `reason` and its `commit` or `findings`. Follow them, and do not stop again for a reason that the user has answered.
- `to_fix`: null in a planned run. In a fix run, the findings to fix, each with its `file`, `line`, `finding`, `evidence` and `suggestion`.

### Job

**Planned run:** make each planned commit, in sequence, from `next`. Then do **Final checks**.

**Fix run:** make one fix commit for each finding in `to_fix`, in that order. One commit may fix several findings when their fixes touch the same code and cannot be split cleanly. Then do **Final checks**. If `to_fix` is empty, tell the user, and do only **Final checks**.

Check each finding against the code before you fix it. Put it aside when you think that it is wrong, or when its fix would break or change a decision or need work in `out_of_scope`, unless the user said to fix it anyway, in answer to a stop. Leave none of its changes in the working tree. Fix the other findings first. Then, before **Final checks**, do **Stop** one time for all the findings that you put aside.

#### Make each commit

There are two kinds of commit: a planned commit, and a fix commit, which fixes findings or a failed final check. The steps are the same for each; where a step names a row, use the column for the commit:

| | Planned commit | Fix commit: findings | Fix commit: failed check |
|---|---|---|---|
| **Read** | the planned commit, the text of its `decisions` and `acceptance` in `spec`, and its `files` | each finding's `file`, `line`, `finding`, `evidence` and `suggestion`, and the code that it names | the output of the check, and the change that made it fail |
| **Method** | `red-green-refactor` method | `red-green-refactor` method | `fix-loop` method |
| **Specification** | the issue and `spec` | the finding | the failed check |
| **Criteria** | the planned commit's `acceptance` | the finding | none |
| **Red and Green** | when `tdd` is `expected` | when a test can show the finding | never |
| **Heading** | `C2 of 5: <title>` | `Fix for R1` or `Fix for R1, R3` | `Fix for check e2e` |
| **Source line** | `**Covers:** D2 · AC1` | `**Fixes:** R1` | `**Fixes:** check e2e` |
| **Done when** | `next` is the following commit, or null after the last one | the commit is in `extra`, with its findings in `fixes` | the commit is in `extra`, with the check in `fixes_checks` |

1. Read what the **Read** row names.
2. Make the change as the **Method** row says, with the **Specification** and **Criteria** rows as its specification and criteria. Do **Red** and **Green** only as that row says.
3. Run every check whose `when` is `commit`, as the `fix-loop` method says.
4. Stage only the files this commit changed, each by path.
5. Store the commit as **Output** says.

#### User review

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

Ask the user to approve it or to say what to change. Change the code, the draft entry or the message as they ask, and show the block again, until they approve. If their changes make the diff of a planned commit depart from what `planned_commits` says for it, add a deviation to the draft. When they approve, set `reviewed_by` in the draft.

#### Final checks

Run every check whose `when` is `final`. If one fails, make a fix commit for it, as **Make each commit** says. Then run the final checks again. Stop when the `fix-loop` method says to stop.

When they all pass, run `sy progress --issue <n>`. Done when it reports no errors and `next` is null.

#### Stop

Stop at once if:

- a planned commit or the fix of a failed check would break or change a decision, or needs work in `out_of_scope`, and the user has not allowed it;
- a planned commit needs work that no decision or criterion asks for;
- a planned commit needs more than one git commit: that changes the planned commits;
- a check still fails when the `fix-loop` method says to stop;
- a file that you did not change has changed while you work.

Run `sy stop --issue <n> [--commit <C> | --finding <R> ...] --reason "<what happened. The choice that the user must make.>"`. Give `--commit` when a planned commit is in progress, and neither when the commit fixes a failed check. In a fix run, give `--finding` with each of the findings to fix that is still open and has no fix yet. The reason then says which ones you put aside and why, which ones are in progress, and which ones you did not reach.

Then do **Ask about the stop**, with the `choices` of the run: `carry_on`, `start_over` and `leave` in a planned run, `restart` and `leave` in a fix run.

### Output

Each commit has one entry in `implement.json`, which `sy record` makes from the draft `.shipyard/<n>/implement.draft.json`.

1. Write the draft entry as **Entry** says, and the commit message in the message style of the repo (see `git log --oneline -20`). When the entry has a `flag` deviation, the body says in ordinary prose what it changes.
2. **User-review mode only:** do **User review**.
3. Run `sy record .shipyard/<n>/implement.draft.json --issue <n>`. If it rejects the entry, correct the draft and run it again. It prints the ID line, for example `Shipyard-Id: 12-k7f2`.
4. Commit, with the ID line on a line of its own in the message, exactly as printed. Git hooks are checks: handle a failed hook as the `fix-loop` method says, then commit with the same ID line.
5. Run `sy progress --issue <n>`. Done when it reports no errors and the **Done when** row is true. If this commit is in `by_hand`, or its ID has no entry, the ID line is missing or wrong. Correct the message with `git commit --amend`.

#### Entry

Run `sy template implement` to get the format. Write the draft with a file tool, not through the shell, so that no quoting changes its text.

| Key | Planned commit | Fix commit |
|---|---|---|
| `planned_commit` | `"C2"` | null |
| `fixes` | `[]` | each finding (`"R1"`), or the check (`"check e2e"`) |
| `tdd` | yes | for findings; null for a check |
| `deviations` | one for each deviation | only when the fix of a check changes what the user would see, or the user allowed a departure from a decision or work in `out_of_scope`: `flag` |
| `reviewed_by` | `"<name> <<email>>"` in user-review mode, otherwise null | `"<name> <<email>>"` in user-review mode, otherwise null |

- **`tdd`:** `red-seen` if you saw the test fail in **Red**. `n/a: test passed before the change` if it passed in **Red**, before the code existed; on a planned commit, also add a minor deviation that says so. Otherwise `n/a: <reason>`: on a planned commit, its `tdd` text in `planned_commits`.
- **`fixes`:** a finding is a claim: the next review checks it. For a check, use the name of a final check, and say in the commit body which commit made it fail.
- **`reviewed_by`:** from `git config user.name` and `git config user.email`.

To change an entry after `sy record`, change the draft and run `sy record` again with `--id <id>`. It replaces the whole entry and keeps the ID, so the commit stays as it is. An entry whose commit was never made, for example after an interrupted run, is ignored: record a new one.

A deviation is a difference from what `planned_commits` says for the commit. Its impact is one of:

- `minor`: only you need to know. For example: a different file, a helper, or a case that a criterion needs.
- `flag`: the user must see it. For example: a public API change that the planned commits do not include, an assumption in the specification that is false, or a departure that the user allowed in their answer to a stop. For that one, quote the answer in `why`.

## 3. Summary

Show this summary as Markdown, outside any code block, with code names in backticks. Take each sha, TDD and deviation from the `sy progress` output, and the check names from the input:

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

## 4. Record the user's decisions

### Clear the stop

1. For each finding that was put aside and is still open, ask the user to accept it with a reason, or to say that it must be fixed anyway. When they accept one, run `sy resolve R3 --accepted --reason "<their reason, in their words>" --issue <n>`.
2. If the answer needs different planned commits (one added, dropped, split or moved), do not clear the stop. Tell the user that a run cannot change the planned commits, and end.
3. Run `sy stop --clear --answer "<the user's answer, in their words>" --issue <n>`. If they only chose to go on, that is the answer.

The answer can allow a commit to depart from a decision, or from what `planned_commits` says for it. Its entry then has a `flag` deviation, as **Entry** says.

### Start over

1. Run `sy start-over --issue <n>`. It changes nothing. Show the user its output: the commit that the branch goes back to (`to`), the commits that it `removes` (with any merges from the base branch and commits made by hand), the uncommitted changes that it `discards`, the untracked files that it `leaves`, and the names that it `archives` the record of the commits, the review and the answers under.
2. Ask the user to confirm that these commits and changes can go, and which of the files in `leaves` to delete, if any. Tell them that a file that stays ends the run at step 4, unless it is in the `files` of the first planned commit: they must then commit or move it. If they do not confirm, end.
3. Run `sy start-over --confirm <preview> --issue <n>`, with the `preview` value from step 1. It also clears the stop. If it says that the branch or the files changed since the preview, go back to step 1. Delete only the untracked files that the user named.
4. Do **Begin** again: the branch has changed.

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
