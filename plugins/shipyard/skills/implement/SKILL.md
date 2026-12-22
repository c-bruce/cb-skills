---
name: implement
description: "Shipyard: implement the commit plan in .shipyard/<n>/plan.json one commit at a time, with TDD, or fix the review findings that the user names. Use when a shipyard plan exists and the user asks to implement it or to fix review findings, optionally reviewing each commit."
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:implement #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `plan.json`, not stale. In fix mode, also every planned commit and `review.json`. **Output:** commits on the issue branch, each with the trailers in **Trailers**.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit). Use the mode that the user asks for in this run.

**Fix mode:** when the user asks to fix review findings, for example `/shipyard:implement #1234 fix R1 R3`. It makes fix commits as **Fix findings** says, in either mode.

## 1. Begin

If `.shipyard/<n>/plan.json` does not exist, tell the user that this needs `plan.json`, and end. In fix mode, if `.shipyard/<n>/review.json` does not exist or has no open findings, tell the user that fix mode needs a review with open findings, and end.

Run `sy status --issue <n>`. If `plan` is `stale`, tell the user that `plan.json` is stale: `grill.json` changed after it was made. End.

Run `sy progress --issue <n>`. It matches the commits on the branch to the plan by their trailers. If it reports errors, tell the user, and end.

If `implement` is `stopped` in `sy status`, tell the user its `reason`, and ask them to choose: carry on from `next`, start over, or leave it (end). To carry on, run `sy stop --clear --issue <n>`. To start over, show them the commits since `base_sha` in `work.json`, confirm that they can be discarded, run `git reset --hard <base_sha>`, `sy stop --clear --issue <n>` and `sy progress --issue <n>` again. In fix mode, offer only carry on or leave it: start over would discard the planned commits too. To carry on a fix run, note the `finding` in `.shipyard/<n>/stop.json` before you clear it.

Then, by `next` in the latest `sy progress` output:

- In fix mode: if `next` is not null, tell the user that fix mode needs every planned commit, and end. If the user chose to carry on a stopped fix run, keep uncommitted changes as its work. If it stopped on a finding, fix that finding first. If it stopped on no finding, it stopped in the final checks: go to step 4 of **Fix findings**, and keep the changes as repair work. Otherwise, if any file has changed, tell the user, and end. Then go to **Fix findings**.
- If `next` is null, go to **Finish**.
- Otherwise start at `next`. Keep uncommitted changes to the files in its `files`: they are an earlier run's work. If any other file has changed, tell the user, and end.

## 2. Make each commit

For each commit in the plan, in sequence:

1. Read the plan entry for <C> (`files`, `decisions`, `acceptance`) and the text of those decisions and criteria in `grill.json`. Then read the files it names.
2. Make the change as the `red-green-refactor` method says, with the issue and `grill.json` as the specification and the entry's criteria as the criteria to test. Do **Red** and **Green** only when `tdd` is `expected`. If the test passes in **Red**, before the code exists, add a minor deviation that says so, and its `TDD:` is `n/a: test passed before the change`.
3. Run every check in `.shipyard/<n>/work.json` whose `when` is `commit`, as the `fix-loop` method says.
4. Stage only the files this commit changed, each by path.
5. **User-review mode only:** the user reads the diff in their editor. Show them this review block as Markdown, with the line counts from `git diff --cached --numstat`. Put only the commit message, written as step 6 says, in a code block, so its line breaks and trailers show exactly. Then ask them to approve or to say what to change:

   ````markdown
   **C2 of 5: <title>**

   **Changed**
   - `src/tracker.ts` (modified, +18 −4): <what changed, in a few words>
   - `test/tracker.test.ts` (added, +42): <what it tests>

   **Covers:** D2 · AC1

   **Commit message**
   ```text
   <subject>

   <body>

   Refs: #12
   Plan: C2
   TDD: red-seen
   ```

   **Next:** C3 <title>
   ````

   After the last commit, write `Next: final checks`. Change the code or the message as the user asks, and show the block again, until the user approves. If the user's changes make the diff depart from the plan entry, add a deviation. When the user approves, add `Reviewed-by: <name> <<email>>` from `git config user.name` and `git config user.email`.
6. Commit in the message style of the repo (see `git log --oneline -20`), with the trailers in **Trailers**. In user-review mode, use the message that the user approved. Git hooks are checks: handle a failed hook as the `fix-loop` method says.
7. Run `sy progress --issue <n>`. Done when it reports no errors and `next` is the following commit, or null after the last one. If it reports an error in this commit's trailers, fix the message with `git commit --amend`.

## 3. Trailers

The last paragraph of each commit message holds its trailers, one `Key: value` on each line:

- `Refs: #<n>`
- `Plan: <C>`, in a planned commit only.
- `TDD: red-seen` if you saw the test fail in **Red**, `TDD: n/a: test passed before the change` if step 2.2 says so, otherwise the entry's `tdd` text (`n/a: <reason>`). A fix commit has `TDD:` as **Fix findings** says.
- `Deviation: <impact>: <what> Why: <why>`, once for each deviation (see **Deviations**).
- `Reviewed-by: <name> <<email>>`, in user-review mode only.
- `Fixes: R<n>`, once for each review finding that the commit fixes. It is a claim: the next review checks it. A fix commit needs no `Deviation:`: the finding says why it exists.

## 4. Deviations

Record each difference from the plan entry as a `Deviation:` trailer of the commit, with one of these impacts:

- `minor`: only you need to know. For example: a different file, a helper, or a case that a criterion needs.
- `flag`: the user must see it. For example: a public API change that the plan does not include, or a grill assumption that is false.

## 5. Stop

Stop if:

- a change would break or change a decision;
- the change needs work in the grill's `out_of_scope`, or work that no decision or criterion asks for;
- a commit needs more than one git commit: that changes the plan;
- a check still fails when the `fix-loop` method says to stop;
- a file that you did not change has changed while you work;
- in fix mode, a fix would change a decision, or needs work in `out_of_scope`.

Run `sy stop --issue <n> [--commit <C> | --finding <R>] --reason "<what happened. The choice that the user must make.>"`. Give `--commit` when a planned commit is in progress, or `--finding` with the first finding of a fix commit in progress. Tell the user.

## 6. Finish

Run every check whose `when` is `final`. If one fails, fix it as the `fix-loop` method says. Make each repair a new commit in the message style of the repo, with `Refs: #<n>`, no `Plan:` or `TDD:`, and `Deviation: minor: Repair for <C>: <what> Why: <check> failed.`, where <C> is the commit whose change it repairs. Use `flag` if the repair changes what the user would see. Run the commit checks before you commit it. In user-review mode, show its review block as step 2.5 says, headed `Repair for <C>`, with no `Covers` line.

When the final checks pass, run `sy progress --issue <n>`. Done when it reports no errors and `next` is null.

## 7. Summary

Show this summary as Markdown, outside any code block, with code names in backticks. Take each sha, TDD and deviation from the `sy progress` output, and the check names from `work.json`:

```markdown
**Implemented #12: <issue title>**

**Result:** <n> planned commits and <n> repairs. The final checks pass.

**Commits**
- **C1** `<short sha>` <title>
  - *TDD:* red-seen
- **C2** `<short sha>` <title>
  - *TDD:* n/a: <reason>
  - *Deviation (flag):* <what> *Why:* <why>
  - *Minor deviations:* <n>
- **C3** `<short sha>` <title>
  - *TDD:* red-seen
- **Repair for C2** `<short sha>` <subject>
  - *Why:* <check> failed.

**Flagged for you**
1. C2: <what>

**Checks:** <commit checks> passed after each commit. <final checks> passed at the end.

The report is at:
<where the report is>
```

List the repairs after the planned commits, in the order they were made. Leave out **Flagged for you** when no deviation is `flag`, and each sub-bullet that would be empty. Done when every commit, every repair and every flagged deviation is in the summary.

## 8. Fix findings

Fix mode does this in place of steps 2, 6 and 7. Its step 4 runs the final checks as step 6 does.

1. Take the findings that the user names. If they name none, show the open findings in `review.json` (ID, severity and finding) and ask which to fix. Each must be `open` in `review.json`: leave out each one that is not, and tell the user its state (`accepted`, `fixed`, `superseded`, or not in the review). Leave out each one that already has a commit with its `Fixes:` trailer in the `sy progress` output: an earlier run fixed it. If none is left, tell the user, and end.
2. Make one commit for each finding. One commit may fix several findings when their fixes touch the same code and cannot be split cleanly.
3. For each commit, in the order of the findings:
   1. Read each finding's `file`, `line`, `finding`, `evidence` and `suggestion` in `review.json`, and the code that it names.
   2. Make the change as the `red-green-refactor` method says, with the finding as the criterion to test. Do **Red** and **Green** when a test can show the finding. Its `TDD:` is `red-seen` if you saw that test fail, `n/a: test passed before the change` if it passed, otherwise `n/a: <reason>`.
   3. Run every check whose `when` is `commit`, as the `fix-loop` method says.
   4. Stage only the files this commit changed, each by path.
   5. **User-review mode only:** show the review block as step 2.5 says, headed `Fix for R1` (or `Fix for R1, R3`), with `**Fixes:** R1` in place of **Covers**. After the last fix, write `Next: final checks`.
   6. Commit in the message style of the repo, with `Refs: #<n>`, a `Fixes:` trailer for each finding, its `TDD:`, and `Reviewed-by:` in user-review mode. No `Plan:`.
   7. Run `sy progress --issue <n>`. Done when it reports no errors and the commit is in `extra` with its findings in `fixes`. If it reports an error in this commit's trailers, fix the message with `git commit --amend`.
4. Run every check whose `when` is `final`, as step 6 says. A repair for a fix commit has `Deviation: minor: Repair for R<n>: <what> Why: <check> failed.` and no `Fixes:`: it fixes no finding. In user-review mode, head its review block `Repair for R<n>` with no **Fixes** line.
5. Show this summary as Markdown, outside any code block, with code names in backticks:

   ```markdown
   **Fixed findings for #12: <issue title>**

   **Commits**
   - `<short sha>` <subject>
     - *Fixes:* R1 · R3
     - *TDD:* red-seen
   - **Repair for R1** `<short sha>` <subject>
     - *Why:* <check> failed.

   **Checks:** <commit checks> passed after each commit. <final checks> passed at the end.

   Run `/shipyard:review #12` for the next round: it checks each fix.

   The report is at:
   <where the report is>
   ```

   List the repairs after the fix commits. Done when every fix commit and every repair is in the summary.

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
