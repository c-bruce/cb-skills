---
name: implement
description: "Shipyard: implement the commit plan in .shipyard/<n>/plan.json one commit at a time, with TDD. Use when a shipyard plan exists and the user asks to implement it, optionally reviewing each commit."
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:implement #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Output:** commits on the issue branch and `implementation.json`.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit).

## 1. Begin

If `.shipyard/<n>/plan.json` does not exist, tell the user to run the plan skill, and end.

Run `sy status --issue <n>`. If `plan` is `stale`, tell the user that the plan no longer matches the grill and that the plan skill must run again, and end. Otherwise, by the state of `implement`:

- `not_started`: if `git status` shows changes, tell the user, and end. Otherwise run `sy begin --issue <n> --mode <mode>`.
- `in_progress`: an earlier run was interrupted. Use the mode recorded in `implementation.json`, whatever the user asked for now. If every commit is done, go to **Finish**. Otherwise go on from the first commit that is not done:
  - If `git log` already has its `Plan: <C>` commit, run `sy start` and `sy done` for it instead of making it again. In user-review mode, first show its review block as step 2.7 says, with the counts from `git show --numstat <sha>`, and record that review as its rounds and outcome.
  - Keep uncommitted changes to the files in its `files` or named in its recorded deviations: they are the earlier run's work. If any other file has changed, stop.
- `stopped` or `stale`: tell the user the `reason` or the `changed` files from `sy status`, and ask whether to start again. If they choose to, show them the commits since `base_sha` in `work.json` and confirm that they can be discarded. Then run `git reset --hard <base_sha>` and `sy begin --issue <n> --mode <mode> --force`. `sy begin` resets every commit to planned.
- `done`: tell the user that the issue is implemented, and end.

## 2. Make each commit

For each commit in the plan, in sequence:

1. Run `sy start <C> --issue <n>`.
2. Read the plan entry for <C> (`files`, `decisions`, `acceptance`) and the text of those decisions and criteria in `grill.json`. Then read the files it names.
3. If `tdd` is `expected`: write the test that each of the entry's criteria names (with no criteria, a test of the change), run it, and see it fail for the correct reason. Then write the code. If the test passes before the code exists, record a minor deviation that says so; its `tdd` for step 9 is `n/a: test passed before the change`.
4. **Refactor.** This is the refactor step of red-green-refactor. Keep the tests *green*, and make the code that this commit adds or changes simple to read for someone who meets it cold, as the reviewer will. When `tdd` is `n/a`, there is no new test yet, so the checks in step 5 prove that the behaviour is unchanged. Take the diff through these passes, in order:
   1. **Delete** what the change does not need now: unused code, parameters and imports, options that no criterion asks for, and comments that repeat the code.
   2. **Reuse:** where the repo already has a helper, replace the new code with it.
   3. **Inline** each function, class or layer that the change added if it has one caller and only passes work to other code.
   4. **Merge** logic that the change repeats into one place, when the copies would change for the same reason.
   5. **Clarify** each new line for that reader: early returns in place of nested conditions, a named variable for a magic value or a long expression, and one level of detail in each function.
   6. **Name** each new thing with the words of the issue and the grill.

   Follow the conventions in the repo's docs, such as CLAUDE.md, AGENTS.md and contributing guides. Where nearby code differs from them, follow the docs. Code outside the change stays as it is. Done when the tests are green and the whole diff has been through each pass.
5. Run every check in `.shipyard/<n>/work.json` whose `when` is `commit`. If one fails, fix it and run the checks again. Keep going while each attempt changes the failure. Stop when an attempt leaves the same failure as the one before, or when the fix is out of scope.
6. Stage only the files this commit changed, each by path.
7. **User-review mode only:** the user reads the diff in their editor. Show them this review block in a code block, with the line counts from `git diff --cached --numstat` and the commit message written as step 8 says. Then ask them to approve or to say what to change:

   ```text
   C2 of 5: <title>

   Changed
     M src/tracker.ts        +18 −4   <what changed, in a few words>
     A test/tracker.test.ts  +42      <what it tests>

   Covers      D2 · AC1
   TDD         red seen
   Deviations  none

   Commit message
     <subject>

     <body>
     Refs #12
     Plan: C2

   Next: C3 <title>
   ```

   After the last commit, write `Next: final checks`. Change the code or the message as the user asks, and show the block again, until the user approves. Each time you show the block is one round. The outcome is `edited` if the staged diff changed after you first showed it, whoever changed it; otherwise it is `approved`. If the user's changes make the final diff depart from the plan entry, record a deviation with `--source user`.
8. Commit in the message style of the repo (see `git log --oneline -20`). Put `Refs #<n>` and `Plan: <C>` on separate lines in the message body. In user-review mode, use the message that the user approved. Do not use `--no-verify`. A failed git hook is a failed check.
9. Run `sy done <C> --issue <n> --tdd <tdd>`: `red-seen` if you saw the test fail in step 3, `n/a: test passed before the change` if step 3 says so, otherwise the entry's `tdd` text (`n/a: <reason>`). In user-review mode, add `--user-rounds <count> --user-outcome approved` or `edited`.

## 3. Deviations

Record each difference from the plan entry:

`sy deviate <C> --issue <n> --what "..." --why "..." --impact <impact> [--source user]`

- `minor`: only you need to know. For example: a different file, a helper, or a case that a criterion needs.
- `flag`: the user must see it. For example: a public API change that the plan does not include, or a grill assumption that is false.

## 4. Stop

Stop if:

- a change would break or change a decision;
- the change needs work in the grill's `out_of_scope`, or work that no decision or criterion asks for;
- a commit needs more than one git commit: that changes the plan;
- a check still fails when step 2.5 says to stop;
- a file that you did not change has changed while you work.

Run `sy stop --issue <n> [--commit <C>] --reason "<what happened. The choice that the user must make.>"`. Give `--commit` only while a commit is in progress. Tell the user.

## 5. Finish

Run every check whose `when` is `final`. If one fails, fix it as step 2.5 says. Make each fix a new commit:

- Write it in the message style of the repo, with `Refs #<n>` and no `Plan:` line. Run the commit checks before you commit it. In user-review mode, show its review block as step 2.7 says, headed `Fix for <C>`, with no `Covers`, `TDD` or `Plan:` line.
- Record it with `sy deviate <C> --issue <n> --what "fix: ..." --why "<check> failed" --impact minor`, where <C> is the commit whose change it repairs. Use `--impact flag` if the fix changes what the user would see.

When the final checks pass, run `sy finish --issue <n>`.

Tell the user the number of commits, the flagged deviations, and where the report is.
