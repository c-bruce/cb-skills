---
name: launch
description: Take a GitHub issue from grill to draft PR. Runs the shipyard skills plan, implement (autonomous), review and draft-pr in sequence. The user is present only for the grill at the start and the report at the end.
---

# Launch

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first. Read it once: when a stage skill below says to read it, you have already done so.

**Input:** an issue number, for example `/shipyard:launch #1234`. **Output:** a draft PR and the report.

Do the skills below in sequence. Before each skill, run `sy status --issue <n>`. Skip a stage that is `done`. Do a stage again if it is `stale`.

1. **plan.** It grills the user, unless `grill.json` exists from an earlier run. This is the last point where you can ask the user questions. Ask for plan approval only if the user asked for it.
2. **implement**, in `autonomous` mode.
3. **review.**
4. **draft-pr.**

If a stage stops or fails, stop. Do not do the next stage. Tell the user what stopped and the choice that they must make.

At the end, tell the user:

- the verdict, and the number of blocking and should-fix findings;
- the flagged deviations and the questions from the reviewer;
- the PR link and the report.
