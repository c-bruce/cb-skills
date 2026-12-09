---
name: grill
description: Interview (grill) the human about a GitHub issue, one question at a time, until the outcome, decisions, acceptance criteria, scope and risks are all settled. Writes grill.json for the plan skill.
disable-model-invocation: true
---

# Grill

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/references/terms.md` first.

**Input:** an issue number, for example `/shipyard:grill #1234`. **Output:** `grill.json`.

## 1. Prepare

1. If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/references/setup.md`.
2. Read the issue: `gh issue view <n> --comments`.
3. Read the repo documents that set conventions (README, ARCHITECTURE, CLAUDE.md, AGENTS.md) and the code that the issue touches.

## 2. Interview

Find each decision that the issue needs. Then settle them one by one.

- Ask one question at a time.
- With each question, give your recommended answer and the reason for it.
- If the code can answer a question, read the code. Do not ask the human.
- Ask first the questions whose answers other questions depend on.
- If an answer is vague, or disagrees with an earlier answer or with the code, say so and ask again.
- When a decision is settled, record it with its rationale and the alternatives that the human did not accept.

Continue until all of these are settled:

- **outcome**: what is true when the issue is complete;
- **decisions**: each choice that the work needs;
- **criteria**: each acceptance criterion, with the test that proves it;
- **out of scope**: what this issue does not do;
- **risks**: what can go wrong.

## 3. Confirm

Show a short summary: the outcome, then each decision, criterion, out-of-scope item and risk on one line. Ask the human to confirm or correct it. Apply the corrections.

## 4. Store

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json` with `source` set to `grill`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft, correct it and run the command again.

Tell the human that the next step is `/shipyard:plan #<n>`.
