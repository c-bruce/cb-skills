# cb-skills

A Claude Code marketplace with two plugins:

- **cb-skills**: generic skills for Claude Code.
- **shipyard**: takes a GitHub issue from a grill to a reviewed branch. See its [README](plugins/shipyard/README.md).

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
| [`/shipyard:grill`](plugins/shipyard/skills/grill/SKILL.md) | Grill the user about an issue until the specification is settled. |
| [`/shipyard:plan-commits`](plugins/shipyard/skills/plan-commits/SKILL.md) | Plan small, reviewable commits from the grill. |
| [`/shipyard:implement`](plugins/shipyard/skills/implement/SKILL.md) | Make each planned commit, with TDD where it applies, and fix the review findings you name. |
| [`/shipyard:review`](plugins/shipyard/skills/review/SKILL.md) | Review the branch against its grill and planned commits with a separate agent that has a fresh context. |
