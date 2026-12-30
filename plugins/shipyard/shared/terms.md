# Shipyard terms

Use each term only with the meaning given here.

- **user**: the person you are working for.
- **issue**: the GitHub issue. `<n>` is its number.
- **grill**: the interview that sets the specification.
- **specification**: what the grill set: the outcome, decisions, criteria, what is out of scope, and the risks. Stored as `spec` in `plan-commits.json`.
- **decision** (D1, D2, ...): a choice that the user made in the grill. A decision reopens only through the grill, before the first planned commit is made. After that, it is fixed, but the user can let a commit depart from it, in answer to a stop.
- **criterion** (AC1, ...): an acceptance criterion. Each criterion names the test that proves it.
- **planned commits**: the list of commits for the issue, stored as `commits` in `plan-commits.json`.
- **approval**: the user's yes to the stored specification and planned commits. `sy approve plan-commits` records it, and storing the file again removes it.
- **planned commit** (C1, ...): one item in that list, and the one git commit that you make from it.
- **fork point**: the commit where the issue branch left the base branch. `sy` finds it again on each command, so the user can rebase the branch onto the base branch, or merge the base branch into it, at any time. A merge from the base branch needs no entry.
- **check**: a command that must pass, for example typecheck, lint or unit tests. A commit check runs for each commit. A final check runs one time at the end.
- **deviation**: a difference between a commit and what `plan-commits.json` says for it, recorded in the commit's entry. A *flagged* deviation has impact `flag`: the user must see it.
- **entry**: what implement records about one commit, in `implement.json`: its planned commit or the review findings or failed final checks that it fixes, its TDD, its deviations, and who reviewed it. `sy record` makes it before the commit. An entry holds nothing that git knows, such as the SHA.
- **ID**: `<n>-<random suffix>`, for example `12-k7f2`. The line `Shipyard-Id: <ID>` in a commit message points to the commit's entry. `sy progress` finds that line anywhere in the message, so the ID moves with the commit through an amend, a rebase or a squash. An indented line, as `git merge --squash` writes it, does not count.
- **stage agent**: an agent that does the job of one stage and stores its work through `sy`. Its skill starts it, and talks to the user.
- **in-session stage**: a stage whose skill does the job itself, in the main session, because the job does not need independence. Plan-commits and implement are the two.
- **input**: what a stage agent, or the skill of an in-session stage, reads about the issue. `sy input <stage>` writes it to `.shipyard/<n>/<stage>-input.json`.
- **reviewer**: the `shipyard:reviewer` agent, the stage agent of review. It has a new context in each round, and reviews the result against the specification and planned commits. Shipyard reviews only a branch that has both.
- **finding** (R1, ...): one problem that the reviewer found.
- **fix commit**: a commit outside the planned commits that fixes one or more findings that the user named, or a failed final check. Its entry names each of them in `fixes` (`R<n>`, or `check <name>`), and has no `planned_commit`. The next review round checks each finding's claim; the check passing proves the other. A failed commit check needs no fix commit: fix it in the same commit.
- **commit made by hand**: a commit with no ID of the issue. It has no entry, and `sy progress` lists it in `by_hand`.
- **fix run**: a run of implement that makes fix commits for the findings that the user names, in place of the planned commits. Its mode (`autonomous` or `user-review`) works as in a planned run.
- **end**: the reason why a stage cannot start, or null when it can. `sy begin` gives it, from the first check that fails.
- **choice**: one way to go on when a run stopped, or an earlier run left something. `sy begin` says which choices the user has, or the skill does for a stop in the current run. The skill says what each one does.
- **stop**: the reason why implement cannot go on without the user, with its planned commit or findings, in `stop.json`.
- **answer**: what the user said about a stop. `sy stop --clear --answer` moves the stop to `answers.json` with it, and `sy input implement` gives it to later runs.
- **stage file**: one JSON file in `.shipyard/<n>/`, for example `plan-commits.json`. Each stage file has one owner.
- **report**: `.shipyard/<n>/report.html`. The script makes it again after each change. *Where the report is*: the `file://` URL that `sy render --issue <n>` prints. Give it on its own line, not in backticks, so the terminal makes it a link.
- **sy**: `python3 <plugin root>/scripts/sy.py`.
