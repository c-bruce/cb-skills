# Shipyard

A Claude Code plugin that takes a GitHub issue from a grill to a reviewed branch.

| Skill | Does | Writes |
|---|---|---|
| `/shipyard:plan-commits` | Grills the user about the issue until the specification is settled, then plans the commits. If an earlier run left a draft or a stored file, asks the user how to go on. Asks the user to approve the specification and the planned commits together, unless told not to. | `plan-commits.json` |
| `/shipyard:implement` | The `shipyard:implementer` agent makes each planned commit, with TDD where it applies. In a fix run, it makes a fix commit for each review finding that the user names. Autonomous, or user-review per commit: then no commit is made before the user approves it. In one session, the same agent does the later fix runs. | `implement.json`, commits |
| `/shipyard:review` | The `shipyard:reviewer` agent, with a new context, reviews the branch against the specification and planned commits, and stores its review. Needs both: for a branch made outside Shipyard, use a general code review. Each review is a new round; only the user accepts a finding (`sy resolve`). | `review.json` |

Typical use: `/shipyard:plan-commits #1234`, then `/shipyard:implement` and `/shipyard:review` on the issue branch. Plan-commits grills the user first. To act on the review, fix the findings you choose with `/shipyard:implement #1234 fix R1 R3`, accept the others, and run `/shipyard:review` again: the next round checks each fix commit's claim.

The grill in the plan-commits skill is a fork of [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) by Matt Pocock (MIT): see `skills/plan-commits/grilling.md` and its license.

The four phases of the reviewer's `code-review` method are adapted from [code-review-skill](https://github.com/awesome-skills/code-review-skill) by awesome-skills (MIT).

## Files

Each issue has a folder `.shipyard/<n>/`, excluded from git through `.git/info/exclude`.

- `work.json`: issue, base, branch and checks. Written by `sy init`.
- One stage file for each skill. Each stage file has one owner.
- `stop.json`: why implement stopped, and the planned commit or findings it stopped on. Written by `sy stop`, removed by `sy stop --clear`.
- `answers.json`: what the user said about each stop. Written by `sy stop --clear --answer`.
- `approval.json`: the user's approval of the commit in progress. Written by `sy approve implement`, removed by `sy input implement`.
- `final-checks.json`: the commit that the final checks passed on. Written by `sy finish implement`.
- `<stage>-input.json`: what the stage's agent reads. Written by `sy input`.
- `implement-1.json`, `review-1.json`, `answers-1.json`, ...: the entries, the review and the answers from before each start over, under one number. Written by `sy start-over`.
- `report.html`: made again after each change.

Each stage file has `schema` (for example `shipyard/plan-commits@1`). The review is stale when HEAD is no longer the commit that its latest round reviewed.

`implement.json` has one entry for each commit that implement makes: `planned_commit` or `fixes`, `tdd`, `deviations` and `reviewed_by`. `sy record <draft> --issue <n>` checks an entry before the commit, saves it, and prints the line for the commit message, for example `Shipyard-Id: 12-k7f2`. With `--id 12-k7f2` it replaces that entry. Changing an entry does not make the review stale. The file holds nothing that git knows, such as a SHA, so an amend, a rebase or a squash cannot put it out of date. The exception is `git merge --squash` onto the issue branch: its default message indents the ID lines, so `sy` lists the commit as made by hand, and puts the newest commit first. Before you commit, write the ID lines without the indent, in the order of the planned commits.

`sy begin <plan-commits|implement|review> --issue <n>` prints, as JSON, whether a stage can start, and changes nothing. `end` is null, or the reason why the stage cannot start; `choices` names what the user must choose first. The other keys are what the stage's skill needs, for example `next`, `keep` and `key` for implement, or the `round` that a review will get, and they are left out when `end` is set. For a fix run, add `--fix R1 R3`, or `--fix` alone to list the open findings. The command fails only when it cannot work out the answer, for example when a stage file is corrupt.

`sy input review --issue <n>` writes what the reviewer reads to `review-input.json`, deletes the draft of an earlier review, and prints the path. It makes the same checks as `sy begin review`, and fails when one fails.

`sy input implement --issue <n>` does the same for the implementer, in `implement-input.json`. Its options are the options of the run: `--mode user-review`, and `--fix R1 R3`. It also fails while the implementation is stopped, and deletes an approval from an earlier run.

`key`, from `sy begin implement`, is a short hash of the specification, the planned commits and the number of start overs. The skill resumes an implementer only while its key is the same.

`sy approve implement --issue <n>` stores that the user approved the commit in progress, with a fingerprint of the staged changes, the draft entry and the message. In a user-review run, `sy record` refuses an entry without an approval that matches, and sets `reviewed_by` from it. It cannot stop a commit made without `sy record`: `sy progress` lists that one in `by_hand`.

`sy finish implement --issue <n>` stores that the final checks passed on HEAD. It refuses when a planned commit is missing, the commits have errors, the working tree is not clean or the implementation is stopped. `final_checks_passed` in `sy progress` is true while that commit is still HEAD. `sy` does not run the checks itself.

`sy progress` finds the ID lines in the commit messages, matches each commit to its entry and planned commit, and prints the next commit. It lists a commit with no ID, such as one made by hand, in `by_hand`. It gives an error for an ID of the issue with no entry, the same ID on two commits, two commits for one planned commit, and planned commits out of order. An entry with no commit is ignored.

You can rebase the issue branch onto its base branch, or merge the base branch into it, at any time. `sy` finds the fork point again on each command, from the local `<base>` and `origin/<base>`, without a fetch. A merge from the base branch needs no entry: `sy progress` lists it in `merges`, and the reviewer checks its conflict fixes. Either update makes the review stale.

`sy start-over` prints what starting over would remove: the first commit with an ID of the issue and everything after it. With `--confirm <preview>` it resets the branch, archives `implement.json`, the review and the answers, and clears the stop, but only while the branch and the list of uncommitted files are as that preview showed them. Untracked files stay.

Run `python3 scripts/sy.py template <plan-commits|implement|review>` to see a format.

## Repo config (optional)

`.shipyard.json` in the repo root:

```json
{"checks": [{"name": "test", "cmd": "npm test"}, {"name": "e2e", "cmd": "npm run e2e", "when": "final"}]}
```

## Requirements

`python3` 3.9 or later (stdlib only), `git` and `gh`.

## Maintenance

- Skills never write stage files or HTML. All changes go through `scripts/sy.py`.
- `scripts/sy.py` is a thin command line over the `scripts/shipyard/` package:
  - `schemas.py` and `status.py`: pure. The stage file formats and their validation, and the state of each stage.
    Each format is a dataclass in `schemas.py`. `load` checks a draft or stage file against it, and `sy template`
    prints the templates generated from the drafts' classes.
  - `findings.py`: pure. The findings of a review, their state across its rounds, and the verdict they give.
  - `store.py` and `git.py`: file, git and gh input/output.
  - `stages/`: one module for each stage. Each registers its own subcommands, the kinds it stores through `sy put`,
    its checks for `sy begin`, and the input of its agent for `sy input`.
  - `report/`: `render.py` (pure) makes the HTML, inside `page.html` and styled by `report.css`.
- A check that decides whether a stage can start goes in the `begin` function of the stage's module, not in the
  skill. The skill has only what to do for each choice.
- The version that `sy` and the report show comes from `.claude-plugin/plugin.json`.
- `shared/` holds the plugin-level docs: `terms.md` and `rules.md`, which every skill and stage agent reads first, `setup.md`, the setup for an issue, and `start-agent.md`, how a skill starts or resumes a stage agent. Docs that only one skill reads, when it needs them, go in that skill's own `references/`.
- `agents/` holds the stage agents. Each does the job of one stage, and follows one pattern. **Agents store their work, skills record the user's decisions.**
  - The agent file is the whole prompt. It finds the plugin through `${CLAUDE_PLUGIN_ROOT}`, and has these sections, then its methods:
    - **Input:** run `sy input <stage>`, and what its fields mean.
    - **Job:** the steps, and the methods that they use.
    - **Output:** store the result through `sy`, in the format that `sy template <stage>` prints, and correct it if `sy` rejects it.
    - **Report:** reply only `stored`, or `stopped: <reason>`. An agent whose work the user approves in steps also replies `user_review`, with what the user must see in the stored files.
  - The skill has four steps: check with `sy begin`, start the agent as `start-agent.md` says, show the summary from the stored state, and record what the user decides. It checks in the stored state that the work was stored, and does not rely on the reply. It says when it resumes an agent and when it starts a new one.
  - The task message is only the issue number and the options of the run. The skill passes no model or effort, because they would override the agent file.
  - To add a stage agent: write `agents/<name>.md`, add the stage's input to `INPUT` in its module, with the options of the run on its `sy input` parser, and add the agent to `SKILLS` in `test_agents.py`.
- The model of each stage agent is a fixed ID, so it changes only on purpose: update it by hand, in the agent file and in `test_agents.py`. The reviewer has the Write tool for its draft only. The implementer has no `tools` field, because a repo can need any tool.
- Skills and agents keep general procedures in `<method name="...">` blocks under a final `## Methods` heading, each after a `### <name>` heading. A method never names shipyard, `sy`, `.shipyard/`, a stage file, the grill, a planned commit or another skill. The steps outside the blocks point to it by name, as "the `<name>` method", and add the shipyard rules.
- To change a format, edit its dataclass in `schemas.py`. A field's type is its check: `Literal`, `Optional`
  (the value may be null), `list[...]`, a dataclass, or `Annotated[str, Match(...)]`. A key may be left out only
  when its field has a default. A field's template text goes in `field(metadata=text(...))`. Rules that compare
  values stay in the `validate_*` functions. If the template changes, update `tests/golden/template-<kind>.json`.
  Then increase the schema version (`@2`). The script refuses versions that it does not know.
- Tests: `python3 tests/run.py`. It runs every test in parallel, and `-j N` sets the number of processes. It fails when a test fails or does not run. `python3 -m unittest discover -s tests` runs the same tests one after another.
  - `test_schemas.py` and `test_status.py` are fast unit tests of the pure modules `scripts/shipyard/schemas.py` and `scripts/shipyard/status.py`.
  - `test_findings.py` is a fast unit test of `scripts/shipyard/findings.py`.
  - `flow_case.py` is the base class of the flow tests, which run `sy` on a temporary repo with a stub `gh`. It holds their shared helpers, and no tests:
    - `test_flow.py`: the full chain.
    - `test_begin.py`: `sy begin` for each stage, and that it changes no file.
    - `test_commit_ids.py`: commits made by hand, text after the ID line, rewritten commits and a squash.
    - `test_fork_point.py`: rebases, merges and offline use.
    - `test_start_over.py`: `sy start-over`.
    - `test_implement.py`: `sy input implement`, `sy approve`, `sy record`, `sy stop` and `sy finish`.
    - `test_review.py`: what a review needs, its input, a finding fixed again, and a HEAD or a working tree that changes during a review.
    - `test_bad_input.py`: bad or old stage files, bad config and a dirty working tree.
  - `test_methods.py` checks the method blocks in the skills and agents: their tags and headings, that no body names shipyard, that each method is named outside its block, and that each is defined in one file.
  - `test_agents.py` checks the model, effort and tools of each stage agent, the sections of each stage agent, that it gets its format from `sy template`, that its skill starts it through `start-agent.md`, and that the skill leaves the job to the agent.
  - `test_shared.py` checks that every skill reads `shared/terms.md` and `shared/rules.md` first, that each plugin path a skill, an agent or a shared file names exists, that each skill runs `sy begin` for its own stage and has a row for each choice that `sy` can offer, and that no doc describes the old commit format, from before `implement.json`.
  - `test_report.py` compares each fixture report with `tests/golden/`, rendered with a fixed version so that a release does not change them. After an intended layout change, run `UPDATE_GOLDEN=1 python3 -m unittest discover -s tests -p test_report.py` and check the new HTML. It also fails when `render.py` has an inline style: put styles in `report.css`.
  - `real_run.py` is not a unit test, and `run.py` does not start it. `python3 tests/real_run.py --create-repo <name>` creates a private repo on your GitHub account, runs real implementers on it, plays the user and prints a table of results. It costs tokens. Run it after a change to the implementer or its skill, and delete the repo afterwards.
