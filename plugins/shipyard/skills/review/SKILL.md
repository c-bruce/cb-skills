---
name: review
description: Review the changes on an issue branch with a separate agent that has a fresh context. Uses the grill and plan when they exist; also works on any branch without them. Writes review.json with a verdict and findings.
---

# Review

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** the commits from the base of the branch to HEAD, and `grill.json`, `plan.json` and `implementation.json` if they exist. **Output:** `review.json`.

## 1. Setup

If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.

## 2. Make the packet

Run `sy packet --issue <n>`. It writes `.shipyard/<n>/review-packet.json`.

## 3. Start the reviewer

Start a separate agent with a new context. Use the strongest model that is available. If an agent type without edit tools is available, use it.

Give it the text of `reviewer-prompt.md` (in this skill's folder) with `PACKET` replaced by the path of the packet. Give it nothing more: no summary, no opinion, no information about how the work went.

## 4. Store the review

1. Save the JSON from the reviewer to the draft `.shipyard/<n>/review.draft.json`.
2. Run `sy put review .shipyard/<n>/review.draft.json --issue <n>`.
3. If the JSON is not valid, ask the reviewer one time for valid JSON.
4. If the script says that the repo changed, restore the repo to the `head_sha` of the packet. Then do steps 2 to 4 again.

Do not fix findings. Tell the human the verdict, the number of blocking and should-fix findings, the questions, and where the report is.
