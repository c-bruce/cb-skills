---
name: implement
description: Implement a planned GitHub issue one commit at a time from plan.json, with TDD where it applies. Autonomous by default; in user-review mode the user approves or edits each commit before it is made.
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** `plan.json`. **Output:** commits on the issue branch and `implementation.json`.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit).

## 1. Begin

If `.shipyard/<n>/plan.json` does not exist, tell the user to run the plan skill, and end.

Run `sy status --issue <n>`. By the state of `implement`:

- `not_started`: run `sy begin --issue <n> --mode <mode>`.
- `in_progress`: an earlier run was interrupted. Go on from the first commit that is not done. If `git log` already has its `Plan: <C>` commit, run `sy start` and `sy done` for it instead of making it again.
- `stopped` or `stale`: tell the user the detail from `sy status`, and ask whether to start again. `sy begin` resets every commit to planned, so run it only if they choose to, with the branch back at its base.
- `done`: tell the user that the issue is implemented, and end.

## 2. Make each commit

For each commit in the plan, in sequence:

1. Run `sy start <C> --issue <n>`.
2. Read the nearby code. Follow the decisions and the patterns of the repo.
3. If `tdd` is `expected`: write the test, run it, and see it fail for the correct reason. Then write the code.
4. Run all commit checks. Fix failures that are in the scope of this commit.
5. Stage the files by path. Do not use `git add -A` or `git add .`.
6. **User-review mode only:** show the staged diff and a one-line summary. The user approves, asks for changes, or edits the files. Repeat until the user approves. Count the rounds. If the user made changes, record a deviation with `--source user`.
7. Commit in the message style of the repo (see `git log --oneline -20`). Put `Refs #<n>` and `Plan: <C>` on separate lines in the message body. Do not use `--no-verify`. A failed git hook is a failed check.
8. Run `sy done <C> --issue <n> --tdd red-seen` or `--tdd "n/a: <reason>"`. In user-review mode, add `--user-rounds <count> --user-outcome approved` or `edited`.

## 3. Deviations

The plan can change. The decisions cannot change. Record each deviation:

`sy deviate <C> --issue <n> --what "..." --why "..." --impact <impact> [--source user]`

- `minor`: the change keeps all decisions. For example: a different file, a helper, a split commit, or a case that a criterion needs.
- `flag`: the change keeps all decisions, but the user must see it. For example: a public API change that the plan does not include, or a grill assumption that is false.

## 4. Stop

Stop if:

- a change would break or change a decision;
- the work goes out of scope;
- a check fails, and the fix is out of scope, or an attempt to fix it leaves the same failure as the attempt before;
- the working tree has changes that you did not make.

Run `sy stop --issue <n> [--commit <C>] --reason "<what happened. The choice that the user must make.>"`. Give `--commit` only while a commit is in progress. Tell the user. Do not push.

## 5. Finish

Run the final checks. If one fails, keep fixing while each attempt changes the failure, as **Stop** says. Make each fix a new commit, and record it with `sy deviate` on the commit whose change it repairs. When the checks pass, run `sy finish --issue <n>`.

Tell the user the number of commits, the flagged deviations, and where the report is.
