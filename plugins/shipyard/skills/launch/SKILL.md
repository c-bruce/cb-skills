---
name: launch
description: "Run a GitHub issue from grill to draft PR with shipyard: plan, implement, review and draft-pr, with the user present only for the grill."
disable-model-invocation: true
---

# Launch

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first. Read it once: when a stage skill below says to read it, you have already done so.

**Input:** an issue number, for example `/shipyard:launch #1234`. **Output:** a draft PR and the report.

Run the stages below in sequence. Run each one by invoking its skill with the Skill tool and `#<n>`. If a skill cannot be invoked, read `<plugin root>/skills/<name>/SKILL.md` and do all of its steps.

1. **plan** (status key `plan`; ignore the `grill` key: plan handles it). Ask for plan approval only if the user asked for it.
2. **implement** (key `implement`), in `autonomous` mode.
3. **review** (key `review`). Any verdict counts as done, including `changes_requested`: the PR shows the findings.
4. **draft-pr** (key `pr`).

Run `sy status --issue <n>` at the start and after each stage. Before each stage, act on its state in the latest output:

- `done`: skip it.
- `not_started`, or `stale` for plan, review or draft-pr: run it.
- `in_progress`: an earlier implement was interrupted. Run implement; it carries on from the first commit that is not done.
- `stopped`, or `stale` for implement: end the run. Tell the user the stage and the detail from `sy status`, and that they must choose whether to start it again.

Go on to the next stage only when this one is `done`. Otherwise end the run, and tell the user the stage, its state and detail, and the choice that they must make.

When a stage skill says to stop or end, or to tell the user something, that ends the stage, not the run: go straight to `sy status`. After plan, ask the user nothing. When a stage skill would ask the user to choose, end the run and give them the choice instead. The only messages to the user are the grill, plan approval if they asked for it, the end of a run that could not finish, and the final report.

At the end, tell the user:

- the verdict, and the number of blocking and should-fix findings;
- the flagged deviations and the questions from the reviewer;
- the PR link, and the report: its published URL if there is one, otherwise `.shipyard/<n>/report.html`.
