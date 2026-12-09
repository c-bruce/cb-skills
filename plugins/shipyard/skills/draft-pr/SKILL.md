---
name: draft-pr
description: Push the issue branch and open (or update) a draft pull request whose body shows the decisions, commits, deviations and agent review. Works without a review; the PR then says "Not reviewed".
---

# Draft PR

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** the issue branch and the stage files that exist. **Output:** a draft pull request and `pr.json`.

1. If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.
2. Write a summary: two or three sentences about the result, the deviations and the review verdict.
3. If the repo has a PR template (`.github/pull_request_template.md` or `.github/PULL_REQUEST_TEMPLATE/`), write `.shipyard/<n>/body.md` in the format of the template. Use the report as the source. Keep `Closes #<n>`.
4. Run `sy draft --issue <n> --summary "<summary>"`. Add `--body .shipyard/<n>/body.md` if you did step 3.
5. If the script says that HEAD moved after the review, tell the human. Do not delete `review.json` unless the human tells you to.

Tell the human the PR link, the verdict, and where the report is.
