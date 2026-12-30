---
name: implement
description: "Shipyard: implement the planned commits in .shipyard/<n>/plan-commits.json one at a time, with TDD, or fix the review findings that the user names. Use when shipyard's planned commits exist and the user asks to implement them or to fix review findings, optionally reviewing each commit."
---

# Implement

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:implement #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `plan-commits.json`. In a fix run, also every planned commit and `review.json`. **Output:** commits on the issue branch, each with an entry in `implement.json`.

**Mode:** `autonomous` (default) or `user-review` (if the user asks to review each commit). Use the mode that the user asks for in this run.

**Run:** a planned run (default) makes the planned commits. A fix run makes fix commits, when the user asks to fix review findings, for example `/shipyard:implement #1234 fix R1 R3`.

## 1. Begin

Run `sy begin implement --issue <n>`. In a fix run, add `--fix` and the findings that the user names, for example `--fix R1 R3`, or `--fix` alone when they name none.

If it fails, tell the user its error, and end. If `end` is not null, tell the user the reason, and end. A stop stays in place. Keep `key`: **Start the implementer** uses it.

If `choices` is not empty, an earlier run stopped. Tell the user the `reason` in `stop`, with its `commit` or `findings`, and ask them to choose one of `choices`:

| Choice | Do |
|---|---|
| `carry_on` | Do **Clear the stop**. |
| `start_over` | Do **Start over**. |
| `restart` | Do **Clear the stop**. |
| `leave` | End. |

**Clear the stop:**

1. When `stop` names `findings`, the implementer disagrees with them. Ask the user, for each one, to accept it with a reason, or to say that it must be fixed. When they accept one, run `sy resolve R3 --accepted --reason "<their reason, in their words>" --issue <n>`.
2. If the user's answer changes a decision or the planned commits, do not clear the stop: tell them that a run cannot change these, and end.
3. Run `sy stop --clear --answer "<the user's answer, in their words>" --issue <n>`. The implementer reads the answer from there. Leave out `--answer` when the user has nothing to add.
4. Do **Begin** again.

**Start over:**

1. Run `sy start-over --issue <n>`. It changes nothing. Show the user its output: the commit that the branch goes back to (`to`), the commits that it `removes` (with any merges from the base branch and commits made by hand), the uncommitted changes that it `discards`, the untracked files that it `leaves`, and the names that it `archives` the record of the commits, the review and the answers under.
2. Ask the user to confirm that these commits and changes can go, and which of the files in `leaves` to delete, if any. Tell them that a file that stays ends the run at step 4, unless it is in the `files` of the first planned commit: they must then commit or move it. If they do not confirm, end.
3. Run `sy start-over --confirm <preview> --issue <n>`, with the `preview` value from step 1. It also clears the stop. If it says that the branch or the files changed since the preview, go back to step 1. Delete only the untracked files that the user named.
4. Do **Begin** again: the branch has changed.

**Fix run:** tell the user each finding in `skipped`, with its reason. When the user named no findings, show the ones in `open` (ID, severity and finding), and ask which to fix. When there is none to fix, tell the user, and end if `sy progress --issue <n>` prints `final_checks_passed` as true.

Keep `head` from `sy progress --issue <n>`: the commits after it are the ones that this run makes.

## 2. Start the implementer

Start or resume the `shipyard:implementer` agent as `<plugin root>/shared/start-agent.md` says. The options of the run are the mode, then in a fix run `fix` and the findings that the user named or chose, for example `#12 autonomous` or `#12 user-review fix R1 R3`.

- **Resume** the implementer that you started earlier in this conversation when the `key` that you kept with its agent ID is the same as now. It then fixes findings with the context of the implementation.
- **Start a new one** when there is none, when the `key` is different, or when it cannot be resumed. Keep the new agent ID with `key`.

When it replies `user_review`, go to **User review**. After any other reply, run `sy begin` again, in a fix run with `--fix` and the findings of this run, and `sy progress --issue <n>`. Use the first row that is true:

| Stored state | Do |
|---|---|
| `sy begin` fails, or `end` is not null | Tell the user the implementer's reply first, as it can have the reason why it stopped, then the error or the `end`. End. |
| `stop` is not null | The implementer stopped. Tell the user the reason and ask them for a choice, as **Begin** says. |
| `next` is null, `to_fix` is empty or absent, and `final_checks_passed` is true | Go to **Summary**. |
| Anything else | The run is not finished, whatever the reply says. Tell the user the reply, `next` and the findings that are still in `to_fix`, and that running the skill again goes on from there. End. |

## 3. User review

The user reads the diff in their editor. Show them `.shipyard/<n>/review-block.draft.md` as Markdown, exactly as it is, and then the text of `.shipyard/<n>/commit-message.draft.txt` in a code block, so that its line breaks show exactly, under the heading **Commit message**. The message has no ID line yet.

Ask the user to approve it or to say what to change. Never approve for them.

- **They approve:** run `sy approve implement --issue <n>`. Then send `approved` to the same implementer. If the command fails, send its error instead.
- **They ask for a change:** send their words to the same implementer.

If it cannot be resumed, start a new one with the task message: it goes on from the files, and the user sees the block again. Handle its reply as **Start the implementer** says.

## 4. Summary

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

In a fix run, show only the commits after the `head` that you kept in **Begin**, and change these parts:

| Part | Fix run |
|---|---|
| Title | `**Fixed findings for #12: <issue title>**` |
| Result | `<n> fixes of findings and <n> fixes of failed checks. The final checks pass.` |
| Each fix of findings | `` `<short sha>` <subject> ``, then `*Fixes:* R1 · R3` and `*TDD:* red-seen` below it |
| Before the report | ``Run `/shipyard:review #12` for the next round: it checks each fix.`` |

List the fixes of failed checks last, in the order they were made. Leave out **Flagged for you** when no deviation is `flag`, and each part that would be empty. Done when every commit and every flagged deviation is in the summary.
