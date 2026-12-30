# cb-skills

A Claude Code marketplace with two plugins:

- `cb-skills`: the repo root. Each skill is a folder under `skills/` with a `SKILL.md`.
- `shipyard`: `plugins/shipyard/`. Its skills share `shared/` and `scripts/sy.py`. See its README for
  maintenance notes.

- Bump `version` in the `.claude-plugin/plugin.json` of each plugin you change. Installed copies update only
  when the version changes.
- Add each new skill to its plugin's table in `README.md`.
- Before pushing, run `claude plugin validate .` and `claude plugin validate plugins/shipyard`. Done when each
  prints `Validation passed`.
- After a shipyard change, run `python3 plugins/shipyard/tests/run.py`.
- Name each function argument and local variable in full, for what it holds: `issue_dir`, not `d`. Short names
  are fine in a comprehension or a lambda, and for common uses such as `f` for an open file, `i` for an index and
  `ex` for an exception.
- Keep skills generic: no personal preferences and nothing that names a particular repo or project.
- To try a skill without reinstalling the plugin, symlink its folder into `~/.claude/skills/`, and remove the
  link when done. Shipyard skills find the script two folders above the skill, so try shipyard with
  `claude --plugin-dir plugins/shipyard` instead.
