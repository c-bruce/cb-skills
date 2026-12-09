---
name: launch
description: Take a GitHub issue from grill to draft PR. Runs the shipyard skills plan, implement (autonomous), review and draft-pr in sequence. The user is present only for the grill at the start and the report at the end.
---

# Launch

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first. Read it once: when a stage skill below says to read it, you have already done so.

**Input:** an issue number, for example `/shipyard:launch #1234`. **Output:** a draft PR and the report.

Run the stages below in sequence. Run each one by invoking its skill with the Skill tool and `#<n>`. If a skill cannot be invoked, read `<plugin root>/skills/<name>/SKILL.md` and do all of its steps.

1. **plan** (status key `plan`; the `grill` key is settled inside it). It grills the user, unless `grill.json` exists from an earlier run. This is the last point where you can ask the user questions. Ask for plan approval only if the user asked for it.
2. **implement** (key `implement`), in `autonomous` mode.
3. **review** (key `review`). Any verdict counts as done, including `changes_requested`: the PR shows the findings.
4. **draft-pr** (key `pr`).

Before each stage, run `sy status --issue <n>` and act on the stage's state:

- `done`: skip it.
- `not_started`, or `stale` for plan, review or draft-pr: run it.
- `in_progress`: an earlier implement was interrupted. Run implement; it carries on from the first commit that is not done.
- `stopped`, or `stale` for implement: stop. Tell the user the stage and the detail from `sy status`, and that they must choose whether to start it again.

After each stage, run `sy status --issue <n>` again. Go on to the next stage only when this one is `done`. Otherwise stop, and tell the user the stage, its state and detail, and the choice that they must make.

Between stages, skip each stage skill's closing message to the user and go straight on. The only messages to the user are the grill, plan approval if they asked for it, a stop, and the final report.

At the end, tell the user:

- the verdict, and the number of blocking and should-fix findings;
- the flagged deviations and the questions from the reviewer;
- the PR link, and the report: its published URL if there is one, otherwise `.shipyard/<n>/report.html`.
