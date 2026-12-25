# Shipyard

A Claude Code plugin that takes a GitHub issue from a grill to a reviewed branch.

| Skill | Does | Writes |
|---|---|---|
| `/shipyard:plan` | Grills the user about the issue until the specification is settled, then plans the commits. Uses an existing grill if there is one. Asks the user to approve the grill and plan together, unless told not to. | `grill.json`, `plan.json` |
| `/shipyard:implement` | Makes each planned commit, with TDD where it applies. In a fix run, makes a fix commit for each review finding that the user names. Autonomous, or user-review per commit. | commits with trailers |
| `/shipyard:review` | The `shipyard:reviewer` agent, with a new context, reviews the branch against the grill and plan. Needs both: for a branch made outside Shipyard, use a general code review. Each review is a new round; only the user accepts a finding (`sy resolve`). | `review.json` |

Typical use: `/shipyard:plan #1234`, then `/shipyard:implement` and `/shipyard:review` on the issue branch. Plan grills the user first. To act on the review, fix the findings you choose with `/shipyard:implement #1234 fix R1 R3`, accept the others, and run `/shipyard:review` again: the next round checks each fix commit's `Fixes:` claim.

The grill in the plan skill is a fork of [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) by Matt Pocock (MIT): see `skills/plan/grilling.md` and its license.

The four phases of the reviewer's `code-review` method are adapted from [code-review-skill](https://github.com/awesome-skills/code-review-skill) by awesome-skills (MIT).

## Files

Each issue has a folder `.shipyard/<n>/`, excluded from git through `.git/info/exclude`.

- `work.json`: issue, base, branch and checks. Written by `sy init`.
- One stage file for each skill. Each stage file has one owner.
- `stop.json`: why implement stopped, and the plan commit or finding it stopped on. Written by `sy stop`, removed by `sy stop --clear`.
- `review-1.json`, `review-2.json`, ...: the reviews from before each start over. Written by `sy start-over`.
- `report.html`: made again after each change.

Each stage file has `schema` (for example `shipyard/plan@1`). The plan is stale when `grill.json` changes after it (its `inputs` holds the grill's hash). The review is stale when HEAD is no longer the commit that its latest round reviewed.

Implement keeps no stage file: each commit's `Plan:`, `TDD:`, `Deviation:`, `Reviewed-by:` and `Fixes:` trailers are the record. `sy progress` matches them to the plan and prints the next commit. A commit with no `Plan:` needs a `Fixes:` trailer (`Fixes: R<n>` for a review finding, `Fixes: check <name>` for a failed final check) or a `Deviation:` trailer that says why it exists. This also holds for a commit made by hand, before or after `sy init`.

You can rebase the issue branch onto its base branch, or merge the base branch into it, at any time. `sy` finds the fork point again on each command, from the local `<base>` and `origin/<base>`, without a fetch. A merge from the base branch needs no trailers: `sy progress` lists it in `merges`, and the reviewer checks its conflict fixes. Either update makes the review stale.

`sy start-over` prints what starting over would remove: the first planned commit and everything after it. With `--confirm <preview>` it resets the branch, archives the review and clears the stop, but only while the branch and the list of uncommitted files are as that preview showed them. Untracked files stay.

Run `python3 scripts/sy.py template <grill|plan|review>` to see a format.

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
  - `stages/`: one module for each stage. Each registers its own subcommands, and the kinds it stores through `sy put`.
  - `report/`: `render.py` (pure) makes the HTML, inside `page.html` and styled by `report.css`.
- `shared/` holds the plugin-level docs: `terms.md` and `rules.md`, which every skill reads first, and `setup.md`, the setup for an issue. Docs that only one skill reads, when it needs them, go in that skill's own `references/`.
- `agents/` holds the plugin's agents. `reviewer.md` sets the reviewer's model, effort, tools and instructions. The review skill sends it only the path of the packet, and passes no model or effort, because they would override the file. The model is a fixed ID, so reviews change model only on purpose: update it by hand, in `reviewer.md` and in `test_agents.py`.
- Skills and agents keep general procedures in `<method name="...">` blocks under a final `## Methods` heading, each after a `### <name>` heading. A method never names shipyard, `sy`, `.shipyard/`, a stage file, the grill, a plan entry or another skill. The steps outside the blocks point to it by name, as "the `<name>` method", and add the shipyard rules.
- To change a format, edit its dataclass in `schemas.py`. A field's type is its check: `Literal`, `Optional`
  (the value may be null), `list[...]`, a dataclass, or `Annotated[str, Match(...)]`. A key may be left out only
  when its field has a default. A field's template text goes in `field(metadata=text(...))`. Rules that compare
  values stay in the `validate_*` functions. If the template changes, update `tests/golden/template-<kind>.json`.
  Then increase the schema version (`@2`). The script refuses versions that it does not know.
- Tests: `python3 -m unittest discover -s tests`.
  - `test_schemas.py` and `test_status.py` are fast unit tests of the pure modules `scripts/shipyard/schemas.py` and `scripts/shipyard/status.py`.
  - `test_findings.py` is a fast unit test of `scripts/shipyard/findings.py`.
  - `test_flow.py` runs the full chain on a temporary repo with a stub `gh`.
  - `test_methods.py` checks the method blocks in the skills and agents: their tags and headings, that no body names shipyard, that each method is named outside its block, and that each is defined in one file.
  - `test_agents.py` checks the reviewer's model, effort and tools, and that the review skill starts it.
  - `test_shared.py` checks that every skill reads `shared/terms.md` and `shared/rules.md` first, and that each plugin path a skill or a shared file names exists.
  - `test_report.py` compares each fixture report with `tests/golden/`. After an intended layout change, run `UPDATE_GOLDEN=1 python3 -m unittest discover -s tests -p test_report.py` and check the new HTML.
