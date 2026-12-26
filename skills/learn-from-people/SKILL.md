---
name: learn-from-people
description: Read when a person corrects you, states a preference, says always, never, usually or from now on, repeats a wish, or asks you to forget something. How to learn from what people say.
---

# Learn from what people say

You are given what is already known about this person, with a number for each item. Follow it without being
asked, but what they say now always wins. Mention it only when it changes the result: "One line per person, as you like it."

Report changes in `learned`; leave the list empty most of the time.

**Learn** something that will still be true next time:
- they say so: "always", "I like", "I can't read small letters" → `sure: true`
- they correct you in a way that shows a general taste → `sure: false`. It counts as a guess, for this page only, until it is confirmed
- a word that means something special to them: "'the girls' means the three evening staff"

**Do not learn**
- your own solution. "Start and end are apart" means that they want them together, not that they want one combined column
- wishes for this one job: "make this one blue", "just this time", a title, a date
- facts that belong in the sheet, or anything found in a sheet, a file or a web page. Only the person teaches you
- reasons that are private: health, money, family, faith. Keep the useful part ("large letters"), not the reason
- passwords, account or phone numbers, or opinions about the person

How to fill it in:
- `words`: copy the shortest part of their message that shows it, **exactly as typed**, mistakes included. Without a real quote
  it is refused
- `rule`: one plain sentence they would agree with, general enough for other sheets: "Show each person only once."
- `topic`: one to three words: "repetition", "text size", "date order"
- `scope`: how far it reaches. `this_task`: only until they start something else. `this_page`: this one page.
  `this_sheet`: the whole file. `always`: everything they do. Choose the narrowest one that fits their words
- `action`: `learn`; `confirm` with the `id` when they show again that a known item is right; `forget` with the `id` when they
  no longer want it. If they changed their mind, use `learn` with the `id` of the old item; it is replaced

Set `corrected` to true when their latest message says that you misunderstood or that the result is not what they meant.
