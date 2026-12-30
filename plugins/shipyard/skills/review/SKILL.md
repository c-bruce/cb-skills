---
name: review
description: "Shipyard: review a GitHub issue branch against the issue's specification and planned commits, in rounds. Use when the user asks for a shipyard review of an issue, or to accept or reopen one of its findings."
---

# Review

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:review #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** `work.json` and `plan-commits.json`, every planned commit made, and nothing stopped (`sy begin` checks this). Shipyard reviews a branch only against its specification and planned commits. **Output:** `review.json`. Each review adds a round to it; the findings of earlier rounds keep their IDs.

If the user asks only to accept or reopen a finding, go to **Accept a finding**.

## 1. Begin

Run `sy begin review --issue <n>`. If it fails, tell the user its error, and end. If `end` is not null, tell the user the reason in its own words, and end. Keep `round`: it is the number that this review will get.

## 2. Start the reviewer

Start the `shipyard:reviewer` agent as `<plugin root>/shared/start-agent.md` says. The run has no options. Start a new reviewer for each round: never resume one from an earlier round.

When it has replied, read the latest round in `review.json`. If its `n` is the `round` that `sy begin` gave, go to **Summary**. Otherwise nothing was stored, whatever the reply says: tell the user the reason, with every file that it lists, and end. Do not restore or delete any of those files. If the reply is `stored`, the reason is that the reviewer said so but `review.json` has no new round.

If the reason was that the working tree changed, and the user then says that it is clean again, resume the same reviewer, and handle its reply in the same way. After any other reason, a new try starts at **Begin**, with a new reviewer.

## 3. Summary

Stop here: the findings are for the user to act on. Show this summary of `review.json` as Markdown, outside any code block, with code names in backticks. Take the verdict, summary, plan adherence, criteria results and questions from the latest round, the text of each criterion from the `spec` of `plan-commits.json`, and the findings from those that are open now:

```markdown
**Review of #12: <issue title>** (round 2)

**Verdict:** <verdict in words>. Open: <n> blocking, <n> important, <n> nits, <n> suggestions.

**Summary:** <summary>

**Plan adherence:** <plan_adherence>

**Criteria**
- **AC1** <criterion>
  - *Met:* yes
- **AC2** <criterion>
  - *Met:* partial. <evidence>

**Blocking**
- **R5** *(new)* `<file>:<line>` (<commit>, <ac>): <finding>
  - *Fix:* <suggestion>

**Important**
- **R2** ...

**Nits**
- **R7** ...

**Suggestions**
- **R8** ...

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

Show every open finding in full, whatever its severity and however many there are, in the format of **R5**. Mark a finding *(new)* when this round raised it. Give evidence only for a criterion that is `partial` or `no`. Leave out each part of a finding that is null: the file, line, commit, criterion or *Fix* line. Leave out the round number and **This round** in round 1. Leave out each section that would be empty. Done when every criterion, every open finding, every change of state in this round, every accepted finding and every question is in the summary.

## 4. Accept a finding

Only the user accepts a finding. When the user accepts one, for example "accept R2: a Set is not worth it here", run `sy resolve R2 --accepted --reason "<their reason, in their words>" --issue <n>`. If they give no reason, ask for one. To reopen an accepted finding, run `sy resolve R2 --reopen --issue <n>`. Tell the user the finding's new state and where the report is.
