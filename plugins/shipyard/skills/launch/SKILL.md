---
name: launch
description: "Run a GitHub issue from grill to draft PR with shipyard: plan, implement, review and draft-pr, with the user present only for the grill."
disable-model-invocation: true
---

# Launch

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first. Read it once: when a stage skill below says to read it, you have already done so.

**Input:** an issue number, for example `/shipyard:launch #1234`. **Output:** a draft PR and the report.

Run the stages below in sequence. Run each one by invoking its skill with the Skill tool and `#<n>`. If a skill cannot be invoked, read `<plugin root>/skills/<name>/SKILL.md` and do all of its steps.

1. **plan** (status key `plan`; ignore the `grill` key: plan handles it).
2. **implement** (key `implement`), in `autonomous` mode.
3. **review** (key `review`). Any verdict counts as done, including `changes_requested`: the PR shows the findings.
4. **draft-pr** (key `pr`).

Run `sy status --issue <n>` at the start and after each stage. Before each stage, act on its state in the latest output:

- `done`: skip it.
- `not_started`, or `stale` for plan, review or draft-pr: run it.
- `in_progress`: an earlier implement was interrupted. If its detail ends in `autonomous`, run implement; it carries on where the earlier run left off. If it ends in `user-review`, end the run; the choice is to finish it with `/shipyard:implement #<n>`.
- `stopped`: end the run with the `reason` from `sy status`; the choice is whether to start implement again.
- `stale` for implement: end the run with the files in `changed`, which changed after implementation began; the choice is whether to start implement again.

## Ending

A stage ends when its skill reaches its last step, or reaches a step that stops it after its last `sy` command. Then run `sy status` and go on to the next stage only if this one is `done`. Where a stage skill would ask the user to choose, end the run instead.

Talk to the user only:

- in the grill;
- for plan approval, if they asked for it;
- when you end a run that could not finish. Tell them the stage, its state, the error or question it ended with, and the choice they must make. To make it, they run `/shipyard:<stage> #<n>`, then `/shipyard:launch #<n>` to carry on.
- in the final report.

For the final report, publish the report first, as terms.md says. Then read `review.json`, `implementation.json`, `pr.json` and `work.json` in `.shipyard/<n>/`, and tell the user:

- the `verdict`, and the number of `blocking` and `should` findings;
- each deviation with impact `flag`, and each of the review's `questions`;
- the PR `url`, and where the report is.
