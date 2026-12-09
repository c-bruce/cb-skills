# Shipyard

A Claude Code plugin that takes a GitHub issue from a grill to a draft PR.

| Skill | Does | Writes |
|---|---|---|
| `/shipyard:plan` | Grills the user about the issue until the specification is settled, then plans the commits. Uses an existing grill if there is one. Optional user approval. | `grill.json`, `plan.json` |
| `/shipyard:implement` | Makes each planned commit, with TDD where it applies. Autonomous, or user-review per commit. | `implementation.json` |
| `/shipyard:review` | A separate agent with a new context reviews the branch. | `review.json` |
| `/shipyard:draft-pr` | Pushes and opens or updates a draft PR. | `pr.json` |
| `/shipyard:launch` | Runs plan, implement, review and draft-pr in sequence. | all |

Typical use: `/shipyard:launch #1234`. Plan grills the user first, unless the issue already has a grill from an earlier run.

The grill in the plan skill is a fork of [grilling](https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md) by Matt Pocock (MIT): see `skills/plan/grilling.md` and its license.

## Files

Each issue has a folder `.shipyard/<n>/`, excluded from git through `.git/info/exclude`.

- `work.json`: issue, base, branch and checks. Written by `sy init`.
- One stage file for each skill. Each stage file has one owner.
- `events.jsonl`: the log of all changes.
- `report.html`: made again after each change.

Each stage file has `schema` (for example `shipyard/plan@1`) and `inputs` (the hashes of the stage files that it was made from). If an input changes, the report shows the stage as stale.

Run `python3 scripts/shipyard.py template <grill|plan|review>` to see a format.

## Repo config (optional)

`.shipyard.json` in the repo root:

```json
{"checks": [{"name": "test", "cmd": "npm test"}, {"name": "e2e", "cmd": "npm run e2e", "when": "final"}]}
```

## Requirements

`python3` (stdlib only), `git` and `gh`.

## Maintenance

- Skills never write stage files or HTML. All changes go through `scripts/shipyard.py`.
- The report layout is only in `render()`.
- To change a format, increase the schema version (`@2`). The script refuses versions that it does not know.
- Tests: `python3 -m unittest discover -s tests`.
  - `test_flow.py` runs the full chain on a temporary repo with a stub `gh`.
  - `test_report.py` compares each fixture report with `tests/golden/`. After an intended layout change, run `UPDATE_GOLDEN=1 python3 -m unittest discover -s tests -p test_report.py` and check the new HTML.
