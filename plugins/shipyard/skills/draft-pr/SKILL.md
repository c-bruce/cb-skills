---
name: draft-pr
description: Push the issue branch and open (or update) a draft pull request whose body shows the decisions, commits, deviations and agent review. Works without a review; the PR then says "Not reviewed".
---

# Draft PR

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:draft-pr #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Output:** a draft pull request and `pr.json`.

1. If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.
2. Read `implementation.json` and `review.json` in `.shipyard/<n>/`, if they exist. Write a summary: two or three sentences about the result, the flagged deviations, and the review verdict, or "Not reviewed" if there is no review.
3. If the repo has a PR template (`.github/pull_request_template.md` or `.github/PULL_REQUEST_TEMPLATE/`), write `.shipyard/<n>/body.md` in the format of the template. Put the summary at the top, and fill the rest from the stage files in `.shipyard/<n>/`: the decisions, commits, deviations and review findings.
4. Run `sy draft --issue <n> --summary '<summary>'`, with the summary in single quotes and each `'` in it written as `'\''`. Add `--body .shipyard/<n>/body.md` if you did step 3.
5. If `sy draft` fails, tell the user the error, and stop. If it says HEAD moved after the review, ask the user to choose: run the review skill again (recommended), or draft without a review. Only if they choose to draft without a review, delete `.shipyard/<n>/review.json` and run step 4 again.

Tell the user the PR link (the URL that `sy draft` printed), the verdict or "Not reviewed", and where the report is.
