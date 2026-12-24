---
name: understand-data
description: Read before reorganizing or summarizing existing data. How to profile a tab, find what each row means, and spot redundancy and quality problems.
---

# Understand the data before designing

Run `sheet profile TAB`. It is evidence, not a conclusion; read a sample of real rows as well.

Answer these before you design:

1. **Grain:** what is one row? (one session, one person, one payment). If rows mix two kinds of thing,
   they belong in two tables.
2. **Key:** which column identifies a row? Check that it is unique.
3. **Roles:** category columns become filters, sections and dropdowns; metrics become cards and charts;
   time columns set the order; free text needs width.
4. **Repeated facts:** "Chair never varies within Session" means Chair belongs to the session, not to every row.
5. **Lists inside cells** ("A; B; C"): keep them for reading, split them when each part needs its own status.

Then check quality, and handle each problem openly:

| Problem | Do |
|---|---|
| Same value spelled two ways | Unify in your output and say so |
| Numbers or dates stored as text | Convert to real values |
| Blank, TBD, N/A | Keep as unknown and count them; never fill in a guess |
| Duplicates | Report them; remove only if the user asked |
| Impossible values (end before start, percent over 100) | Report them; do not fix silently |

Do not edit the source tab to clean it. Build clean output next to it.

If the goal leaves out something that changes the design (who reads it, which measure matters), use
`ask_user` once, with a recommended default. Otherwise decide and state your assumption.
