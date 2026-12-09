# cb-skills

A Claude Code marketplace with two plugins:

- **cb-skills**: generic skills for Claude Code.
- **shipyard**: takes a GitHub issue from a grill to a draft PR. See its [README](plugins/shipyard/README.md).

## Install

```bash
claude plugin marketplace add c-bruce/cb-skills
claude plugin install cb-skills@cb-skills
claude plugin install shipyard@cb-skills
```

Update with `claude plugin marketplace update cb-skills`, then `claude plugin update <plugin>@cb-skills`.

## Skills

| Skill | Use it to |
|---|---|
| [`worktree`](skills/worktree/SKILL.md) | Set up a git worktree to start an issue, work on a PR or review one, and remove it when done. Configured per user and per repo: see [CONFIG.md](skills/worktree/CONFIG.md). |

## Shipyard

| Skill | Use it to |
|---|---|
| [`/shipyard:grill`](plugins/shipyard/skills/grill/SKILL.md) | Interview the human about an issue until the specification is settled. |
| [`/shipyard:plan`](plugins/shipyard/skills/plan/SKILL.md) | Plan small, reviewable commits from the grill. |
| [`/shipyard:implement`](plugins/shipyard/skills/implement/SKILL.md) | Make each planned commit, with TDD where it applies. |
| [`/shipyard:review`](plugins/shipyard/skills/review/SKILL.md) | Review the branch with a separate agent that has a fresh context. |
| [`/shipyard:draft-pr`](plugins/shipyard/skills/draft-pr/SKILL.md) | Push the branch and open or update a draft PR. |
| [`/shipyard:launch`](plugins/shipyard/skills/launch/SKILL.md) | Run plan, implement, review and draft-pr in sequence. |
