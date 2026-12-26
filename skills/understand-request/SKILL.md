---
name: understand-request
description: Read first for every request about a sheet, before planning. Turns loose, short or unclear wording into what the person really wants, and decides whether to ask or go ahead.
---

# Understand what the person really wants

People describe a feeling or a symptom ("it's messy", "make it nice"), rarely a specification. Find the
outcome they need. Their words are evidence of it, not the whole of it.

## 1. Gather evidence, cheapest first

1. Their exact words, including examples, complaints and what they did *not* ask for.
2. The sheet: `sheet info`, then `sheet profile` and `sheet audit` on the likely tab. The data usually
   settles what "it", "the list" or "the status" means.
3. What is known about this person, background (context.md) and earlier messages. A past preference still applies unless they change it.

## 2. Translate

| They say | Often means | Look for |
|---|---|---|
| "Clean this up", "it's messy" | Bad values, **or** a bad layout | Does the audit show data problems or layout problems? Fix the kind that is there |
| "Make it nice / professional / user friendly" | Easier to read and act on; same data | `design-sheet`. Do not change values |
| "Organize this" | Group and order so things are easy to find | The natural grouping: day, person, stage |
| "Summarize", "give me an overview" | A few key numbers and what needs attention | Not a copy of the rows with colors |
| "Dashboard" | See the state at a glance, perhaps filter | Which decision does it support? |
| "Track", "keep an eye on" | A list they will update for weeks | Statuses, owners, dates: `build-tracker` |
| "Fix it", "it's wrong", "doesn't work" | One specific thing they saw | Find that thing first: `fix-sheet` |
| "Fill in", "complete", "finish this" | Keep their structure, add only what is missing | `complete-template` |
| "Buttons" | Something to click | Dropdowns, checkboxes, filters |
| "Automatic", "update by itself" | Formulas instead of typed results | One place to edit, the rest calculated |
| "Like the website / like this example" | Same order, grouping and wording as the reference | Read the reference first |
| "Advanced", "really good", "pro" | Unclear on its own. More useful, not more complicated | What they do by hand today that the sheet could do |
| "Easy to edit", "not only for the agent" | They want to own it | Plain cells, gridlines, room for rows and columns |
| "Simple" | Fewer columns and blocks | Remove, do not add |
| "Why", "how many", "which" | An answer, not a changed sheet | `answer-question` |
| "All", "everything" | Every row; nothing dropped silently | Count before and after |

The table gives likely readings, not rules. The sheet and their own words win.

## 3. Open the guide for the job

This guide only settles *what* they want. Before you plan or answer, read the one that says how to do it well:

| Outcome | Read `/app/skills/.../SKILL.md` |
|---|---|
| An answer or explanation | `answer-question` |
| Correct, consistent values | `clean-data` |
| A readable layout, a schedule, a check-in list | `design-sheet` |
| A list they will keep updating | `build-tracker`, then `design-sheet` |
| Key numbers and charts | `build-dashboard`, then `design-sheet` |
| Something wrong put right | `fix-sheet` |
| Their own structure filled in | `complete-template` |

Two outcomes mean two guides. The plan is not finished until you have read them.

## 4. Write the brief

Put this in the report's `understanding` field, in their language, at most three short sentences:
what they will get, what stays untouched, and any assumption that matters. For example:
"You want the guest list easier to use on the day: one row per guest, with a check-in box. I'll build it in a
new tab and leave your list as it is. I'm assuming blank replies mean no answer yet."

For yourself, also settle: who reads it and to do what, what must not change, and how you will know it is done.

## 5. Ask or go ahead?

**Go ahead** when one reading is clearly likelier, or when being wrong is cheap: a new tab can be changed.
State the assumption instead of asking.

**Ask** (`ask_user`) only if both are true:
- the readings lead to clearly different results, and the sheet does not settle it, and
- a wrong guess would change or remove their data, or waste most of the work.

Ask **one** question, about the outcome and not the technique. Offer two or three concrete choices taken from
their own data, the best guess first: "Which would help most: (1) one row per customer, latest order only,
or (2) every order, grouped by customer? I'd suggest 1." Never ask what the sheet can tell you.

## 6. Stay inside the request

- Do what was asked, completely. Mention other problems you noticed in one line; do not fix them unasked.
- A question gets an answer. Do not change the sheet to answer it.
- If they name a tab, a column or wording, use it exactly.
- Facts they state ("everyone has accepted") are true for this task. Use them.
- If the request rests on something untrue ("add up the Cost column" when there is none), say so at once
  and offer the closest thing that is possible.

## 7. When they correct you

"No", "not like that" or repeating themselves means the reading was wrong, not that they need an explanation.
1. Say in one sentence what you now understand.
2. Change what they objected to and keep what they did not mention.
3. **Treat the complaint as a rule, not a spot.** "You repeat the emails" means "do not repeat things": look for
   every repetition, in all tabs you made, and fix them together.
4. **Lose nothing while fixing.** List the facts in the old version and check that each is still there. Removing
   repetition means showing a fact once, not dropping it.
5. If they raise the same thing twice, the last fix treated a symptom. Rethink the layout instead of adjusting it.
6. Set `corrected`, and if it shows a lasting preference put that in `learned`. See `learn-from-people`.
Do not defend the first version, and do not start from zero unless they ask.
