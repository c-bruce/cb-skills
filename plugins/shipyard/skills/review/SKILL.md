---
name: review
description: "Shipyard: review a GitHub issue branch against the issue's grill and plan. Use when the user asks for a shipyard review of an issue."
---

# Review

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:review #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Needs:** commits on the issue branch. If `plan.json` exists, every plan entry has its commit and nothing is stopped (`sy packet` checks this). **Output:** `review.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist: on the default branch, tell the user that there is nothing to review, and stop. Otherwise do `<plugin root>/references/setup.md`.

## 2. Make the packet

Run `sy packet --issue <n>`. If it fails, tell the user its error, and stop. Otherwise it prints the path of the packet.

## 3. Start the reviewer

Start a separate agent with a new context. Use the strongest model that is available. Prefer an agent type that can read files and run shell commands but has no edit tools.

Give it the text of `reviewer-prompt.md` (in this skill's folder) with `PACKET` replaced by the path of the packet. Give it nothing more: no summary, no opinion, no information about how the work went. Keep its agent ID: step 4 sends its errors back to this same reviewer.

## 4. Store the review

1. Save the JSON from the reviewer to the draft `.shipyard/<n>/review.draft.json`.
2. Run `sy put review .shipyard/<n>/review.draft.json --issue <n>`.
3. If `sy put` says HEAD moved during the review, tell the user, and stop.
4. If it says the working tree changed, look at each file that it lists. If every one is output of a check's `cmd` (a build, cache, coverage or snapshot file), restore the tracked files with `git checkout -- <file>`, delete the untracked ones, and run `sy put` again. If any is a source edit, tell the user, and stop.
5. For any other rejection, send the script's error to the same reviewer and ask for corrected JSON. Only the reviewer changes the review. Save its answer and run `sy put` again. Stop when an answer is rejected by the same rule of the script as an earlier answer in this loop (the same kind of error, even with different details): tell the user the error.

## 5. Summary

Stop here: the findings are for the user to act on. Show this summary of `review.json` as Markdown, outside any code block, with code names in backticks:

```markdown
**Review of #12: <issue title>**

**Verdict:** <verdict in words>. <n> blocking, <n> important, <n> nits, <n> suggestions.

**Summary:** <summary>

**Plan fidelity:** <plan_fidelity>

**Criteria**
- **AC1** yes
- **AC2** partial: <evidence>

**Blocking**
- **R1** `<file>:<line>` (<commit>, <ac>): <finding>
  - *Fix:* <suggestion>

**Important**
- **R2** ...

**Nits and suggestions:** <n> nits and <n> suggestions, listed in the report.

**Questions for you**
1. <question>

The report is at:
<where the report is>
```

Give evidence only for a criterion that is `partial` or `no`. Leave out the commit or criterion in a finding's parentheses when it is null. Leave out each section that would be empty, and **Plan fidelity** when it is null. Done when every criterion, every `blocking` and `important` finding, and every question is in the summary.
