---
name: review
description: Review the changes on an issue branch with a separate agent that has a fresh context. Uses the grill and plan when they exist; also works on any branch without them. Writes review.json with a verdict and findings.
---

# Review

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:review #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Output:** `review.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

## 2. Make the packet

Run `sy packet --issue <n>`. If it refuses because the implementation is not complete or the working tree is not clean, tell the user, and stop.

## 3. Start the reviewer

Start a separate agent with a new context. Use the strongest model that is available. Prefer an agent type that can read files and run shell commands but has no edit tools.

Give it the text of `reviewer-prompt.md` (in this skill's folder) with `PACKET` replaced by the path of the packet. Give it nothing more: no summary, no opinion, no information about how the work went.

## 4. Store the review

1. Save the JSON from the reviewer to the draft `.shipyard/<n>/review.draft.json`.
2. Run `sy put review .shipyard/<n>/review.draft.json --issue <n>`.
3. If `sy put` rejects the draft, send the reviewer the script's error and ask for corrected JSON. Save it and run `sy put` again. Keep going while each answer gets past the last error. When an answer is rejected for the same reason as the one before, tell the user the error, and stop.
4. If `sy put` says HEAD moved during the review, tell the user, and stop. If it says the working tree changed, and the reviewer's checks wrote the files it lists, remove them and run `sy put` again. Otherwise tell the user, and stop.

Stop here: the findings are for the user to act on. Tell the user the verdict, the number of blocking and should-fix findings, the questions, and where the report is.
