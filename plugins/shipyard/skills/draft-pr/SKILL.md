---
name: draft-pr
description: "Shipyard: push an issue branch and open or update its draft PR. Use when the user asks for a shipyard issue's draft PR."
---

# Draft PR

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:draft-pr #1234`. On a branch named `<n>-<slug>`, take it from the branch name; otherwise ask the user. **Output:** a draft pull request and `pr.json`.

1. If `.shipyard/<n>/work.json` does not exist: on the default branch, tell the user that there is nothing to draft, and stop. Otherwise do `<plugin root>/references/setup.md`. Draft-pr runs no checks, so one commit check is enough there.
2. Read `implementation.json` and `review.json` in `.shipyard/<n>/`, if they exist. Write a summary: two or three sentences about the result (from `implementation.json`, or from `git log <base_sha>..HEAD` with `base_sha` from `work.json` if it does not exist), the flagged deviations, and the review verdict, or "Not reviewed" if there is no review.
3. Look for a PR template: `pull_request_template.md` (any letter case) or the files in a `PULL_REQUEST_TEMPLATE/` folder, in `.github/`, `docs/` or the repo root. If there is none, go to step 4. If there are several, ask the user which one to use. Write `.shipyard/<n>/body.md` in the template's format. Put the summary at the top, and fill the rest with the sections of the default body, from the stage files in `.shipyard/<n>/`. Leave out a section that has nothing in it:
   - **Decisions:** each decision in `grill.json`, with its ID.
   - **Commits:** each commit, with its ID, title and short SHA.
   - **Deviations from plan:** each deviation, with its commit, source, what and why.
   - **Agent review:** the verdict and the number of blocking, should and nit findings, the review summary, then one checkbox for each blocking and should finding, blocking first, with its ID, severity, text and file. Leave out nits. With no review, write "Not reviewed."
4. Run `sy draft --issue <n> --summary '<summary>'`, with the summary in single quotes and each `'` in it written as `'\''`. Add `--body .shipyard/<n>/body.md` if you wrote it in step 3.
5. If `sy draft` says HEAD moved after the review, ask the user to choose: review again (recommended), or draft without a review.
   - To review again: run the review skill for #<n>. When it has stored `review.json`, go back to step 2.
   - To draft without a review: run `sy drop-review --issue <n>`, and go back to step 2.

   For any other error from `sy draft`, tell the user the error, and stop.

Tell the user the PR link (the URL that `sy draft` printed), the verdict or "Not reviewed", and where the report is.
