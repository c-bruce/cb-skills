---
name: review
description: "Shipyard: review a GitHub issue branch against the issue's grill and plan, in rounds. Use when the user asks for a shipyard review of an issue, or to accept or reopen one of its findings."
---

# Review

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:review #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `work.json`, `grill.json` and `plan.json`, the plan not stale, every plan entry with its commit, and nothing stopped (`sy packet` checks this). Shipyard reviews a branch only against its grill and plan. **Output:** `review.json`. Each review adds a round to it; the findings of earlier rounds keep their IDs.

If the user asks only to accept or reopen a finding, go to **Accept a finding**.

## 1. Make the packet

Run `sy packet --issue <n>`. If it fails, tell the user its error in its own words, and stop. Otherwise it prints the path of the packet.

## 2. Start the reviewer

Start the `shipyard:reviewer` agent. Pass no `model` or `effort`: they would override the ones that the agent sets.

The task message is the path of the packet and nothing more: no summary, no opinion, no information about how the work went. Keep its agent ID: step 3 sends its errors back to this same reviewer.

If `shipyard:reviewer` is not available, do not use another agent: tell the user to run `/reload-plugins` or restart Claude Code, and stop.

## 3. Store the review

1. Save the JSON from the reviewer to the draft `.shipyard/<n>/review.draft.json`.
2. Run `sy put review .shipyard/<n>/review.draft.json --issue <n>`.

If `sy put` rejects the review, find the one row that matches its error. If the working tree changed, look at each file that it lists to choose the row:

| `sy put` says | Do |
|---|---|
| HEAD moved during the review | Tell the user, and stop. |
| The working tree changed, and every file is output of a check's `cmd` (a build, cache, coverage or snapshot file) | Restore the tracked files with `git checkout -- <file>`, delete the untracked ones, and run `sy put` again. |
| The working tree changed, and any file is a source edit | Tell the user, and stop. |
| Any other rejection | Do **Correct the review**. |

**Correct the review:** send the script's error to the same reviewer and ask for corrected JSON. Only the reviewer changes the review. Save its answer and run `sy put` again. Stop when an answer is rejected by the same rule of the script as an earlier answer in this loop (the same kind of error, even with different details): tell the user the error.

## 4. Summary

Stop here: the findings are for the user to act on. Show this summary of `review.json` as Markdown, outside any code block, with code names in backticks. Take the verdict, summary, plan fidelity, criteria and questions from the latest round, and the findings from those that are open now:

```markdown
**Review of #12: <issue title>** (round 2)

**Verdict:** <verdict in words>. Open: <n> blocking, <n> important, <n> nits, <n> suggestions.

**Summary:** <summary>

**Plan fidelity:** <plan_fidelity>

**Criteria**
- **AC1** yes
- **AC2** partial: <evidence>

**Blocking**
- **R5** *(new)* `<file>:<line>` (<commit>, <ac>): <finding>
  - *Fix:* <suggestion>

**Important**
- **R2** ...

**Nits and suggestions:** <n> nits and <n> suggestions, listed in the report.

**This round:** R1 fixed. R3 superseded by R5.

**Accepted by you**
- **R4** <finding>
  - *Reason:* <reason>

**Questions for you**
1. <question>

To accept a finding, say so with your reason, for example "accept R2: <reason>".

The report is at:
<where the report is>
```

Mark a finding *(new)* when this round raised it. Give evidence only for a criterion that is `partial` or `no`. Leave out the commit or criterion in a finding's parentheses when it is null. Leave out the round number and **This round** in round 1. Leave out each section that would be empty. Done when every criterion, every open `blocking` and `important` finding, every change of state in this round, every accepted finding and every question is in the summary.

## 5. Accept a finding

Only the user accepts a finding. When the user accepts one, for example "accept R2: a Set is not worth it here", run `sy resolve R2 --accepted --reason "<their reason, in their words>" --issue <n>`. If they give no reason, ask for one. To reopen an accepted finding, run `sy resolve R2 --reopen --issue <n>`. Tell the user the finding's new state and where the report is.
