---
name: grill
description: "Shipyard: grill the user about a GitHub issue until its specification is settled, and store it for approval. Use when the user asks to grill an issue with shipyard, or to approve a stored grill or change one of its decisions."
---

# Grill

`<plugin root>` is `../..` from this skill's base directory. Read `<plugin root>/shared/terms.md` and `<plugin root>/shared/rules.md` first.

**Input:** an issue number, for example `/shipyard:grill #1234`, and optionally what to do with a stored grill, for example `/shipyard:grill #1234 change D3`. On a branch named `<n>-<slug>`, take the number from the branch name; otherwise ask the user. **Needs:** the GitHub issue. **Output:** `grill.json`.

## 1. Begin

1. If `.shipyard/<n>/work.json` does not exist, do `<plugin root>/shared/setup.md`.
2. If `grill.json` does not exist, go to **Read** for a new grill.
3. Otherwise, choose what to do with the stored grill. If the user's request already says which, do that. If not, tell the user whether the grill is approved (`sy status --issue <n>`), and ask them to choose:

| Choice | Offer when | Do |
|---|---|---|
| Approve it | it is not approved | Go to **Summary and approval**. |
| Change a decision | always | Ask which decision, unless the user named it. Go to **Read**. |
| New grill | always | Go to **Read**. It replaces the stored grill. |

Before a changed decision or a new grill, run `sy progress --issue <n>`. If any item in `commits` has a `sha`, the decisions are fixed: tell the user that `/shipyard:implement` can start over, and end.

## 2. Read

1. Read the issue: `gh issue view <n> --json title,body,comments`.
2. Read the code that the issue touches, and any design or architecture docs near it.
3. To change a decision, read `grill.json` too. For a new grill, do not: it starts from the issue alone.

## 3. Grill

Read `grilling.md` in this skill's folder, and grill the user as it says. The issue is the root of the design tree. Shipyard adds three rules:

- **Required branches.** The tree must settle every field of `sy template grill`: the outcome, each decision, each acceptance criterion with the test that proves it, what is out of scope, and the risks. The frontier is not empty while any of them is open.
- **Rejected alternatives.** When the user chooses an answer other than your recommendation, or an option you offered goes unchosen, record it as a rejected alternative of that decision, beside the rationale for the choice.
- **Changing a decision.** Take the stored grill as settled. Reopen only that decision, and each decision, criterion, scope item and risk that the new answer affects. Keep everything else as it is, word for word. Each item keeps its ID, and a new one takes the next free number.

Done when the frontier is empty. Go on to **Store the grill** without asking the user to confirm it: the user approves the stored grill in **Summary and approval**.

## 4. Store the grill

Run `sy template grill` to get the format. Write the draft `.shipyard/<n>/grill.draft.json`. Run `sy put grill .shipyard/<n>/grill.draft.json --issue <n>`. If the script rejects the draft's format, fix the draft and run the command again. If it asks for content that the grill did not settle, reopen that branch as **Grill** says, then store the grill again.

## 5. Summary and approval

Show this summary of `grill.json` as Markdown, outside any code block, with code names in backticks. Show the whole grill, even when this run changed only one decision:

```markdown
**Grill for #12: <issue title>**

**Outcome:** <one sentence>

**Decisions**
- **D1** <decision>
  - *Rejected:* <alternative>

**Criteria**
- **AC1** <criterion>
  - *Test:* <test>

**Out of scope**
- <item>

**Risks**
- <risk>
```

Leave out each section that would be empty.

If the user asked for no approval, do not ask for it: the grill stays not approved. Otherwise, ask the user to approve the grill or say what to change:

- **A change:** reopen that branch as **Grill** says, run **Store the grill** again, and show the summary again.
- **Approval:** run `sy approve grill --issue <n>`.

Done when the user approves the summary without changes, or at once when the user asked for no approval.

Tell the user whether the grill is approved, where the report is, and that the next step is `/shipyard:plan-commits #<n>`. Do not start it.
