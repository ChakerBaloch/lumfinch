---
name: answer-question
description: Read when the person asks something about their data or how a sheet works - how many, which, why, compare, explain. Gives an answer without changing the sheet.
metadata:
  command: ask
  example: Which speakers have not replied yet?
---

# Answer a question about the data

Read only. Do not create or change tabs unless they ask to keep the result.

1. **Pin down the question:** which rows count, which period, and what the word means here. "Active", "late"
   or "customer" may have a definition in the sheet; look for it before choosing your own.
2. **Calculate in Python** from `sheet read`, never by eye. Use real values, not rounded ones.
3. **Check it a second way:** parts add up to the total, the row count is right, blanks and duplicates are
   handled on purpose.
4. **Answer first, in one sentence**, with the number and its unit. Then only what helps: the names behind it,
   the definition you used, and anything that makes it less certain.

- "Why did it change?" Compare the two periods, split the difference by each category, and report what explains
  most of it. That shows where a change happened, not what caused it; say so.
- "Explain this sheet": say what it is for, what goes in, what is calculated, and where to edit. Describe two
  or three key formulas in words, with their cell addresses.
- If the data cannot answer it, say what is missing. Never fill the gap with a guess.
- If the table would be useful to keep, offer it in one line.
