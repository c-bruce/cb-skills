---
name: implement
description: Implement a planned GitHub issue one commit at a time from plan.json, with TDD where it applies. Autonomous by default; in human-review mode the human approves or edits each commit before it is made.
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** `plan.json`. **Output:** commits on the issue branch and `implementation.json`.

**Mode:** `autonomous` (default) or `human-review` (if the human asks to review each commit).

## 1. Begin

Run `sy begin --issue <n> --mode <mode>`. If `plan.json` does not exist, tell the human to run the plan skill first.

## 2. Make each commit

For each commit in the plan, in sequence:

1. Run `sy start <C> --issue <n>`.
2. Read the nearby code. Follow the decisions and the patterns of the repo.
3. If `tdd` is `expected`: write the test, run it, and see it fail for the correct reason. Then write the code.
4. Run all commit checks. Fix failures that are in the scope of this commit.
5. Stage the files by path. Do not use `git add -A` or `git add .`.
6. **Human-review mode only:** show the staged diff and a one-line summary. The human approves, asks for changes, or edits the files. Repeat until the human approves. Count the rounds. If the human made changes, record a deviation with `--source human`.
7. Commit in the message style of the repo (see `git log --oneline -20`). Put `Refs #<n>` and `Plan: <C>` on separate lines in the message body. Do not use `--no-verify`. A failed git hook is a failed check.
8. Run `sy done <C> --issue <n> --tdd red-seen` or `--tdd "n/a: <reason>"`. In human-review mode, add `--human-rounds <count> --human-outcome approved` or `edited`.

## 3. Deviations

The plan can change. The decisions cannot change. Record each deviation:

`sy deviate <C> --issue <n> --what "..." --why "..." --impact <impact> [--source human]`

- `minor`: the change keeps all decisions. For example: a different file, a helper, a split commit, or a case that a criterion needs.
- `flag`: the change keeps all decisions, but the human must see it. For example: a public API change that the plan does not include, or a grill assumption that is false.

## 4. Stop

Stop if:

- a change would break or change a decision;
- the work goes out of scope;
- a check fails, and the fix is out of the scope of the commit, or two attempts do not fix it;
- the working tree has changes that you did not make.

Run `sy stop --issue <n> --commit <C> --reason "<what happened. The choice that the human must make.>"`. Tell the human. Do not push.

## 5. Finish

Run the final checks. If they pass, run `sy finish --issue <n>`. If they fail, stop (step 4).

Tell the human the number of commits, the flagged deviations, and where the report is.
