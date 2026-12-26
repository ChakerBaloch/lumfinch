---
name: fix-sheet
description: Read when something is wrong or broken - errors like #REF! or #N/A, totals that look off, a formula or dropdown that stopped working, or a request to check a sheet for mistakes.
metadata:
  command: fix
  example: The total at the bottom looks wrong
---

# Find the cause, then fix it

1. **Reproduce it.** Find the exact cell they mean. Read its value and its formula
   (`sheet read RANGE --formulas`). If they gave no cell, start with `sheet audit`.
2. **Trace upstream.** Follow references to the first cell that is wrong. Ten errors often have one cause;
   fix that one, not the ten symptoms.
3. **Test before touching anything.** `sheet try` runs formulas in a temporary tab and removes it:
   `echo '["=SUM(Data!C2:C40)", "=SUM(Data!C2:C41)"]' | sheet try`
4. **Fix the smallest thing** with `sheet write CELL --overwrite`. Keep layout, formats and neighbors.
   A broken formula is repaired, never replaced by a typed number or hidden with `IFERROR`.
5. **Check** the cell, everything that depends on it, and `sheet audit` again.
6. **Report:** what was wrong, why, what you changed (cell, before, after), and what you only noticed.

| Symptom | Usual cause |
|---|---|
| `#REF!` | A row, column or tab was deleted, or a spilled result has no room |
| `#N/A` from a lookup | Stray spaces, text against number, or a key that is truly missing |
| `#VALUE!` | Text where a number belongs |
| `#DIV/0!` | Empty or zero divisor |
| `#NAME?` | Misspelled function, or text without quotes |
| `#ERROR!` | Syntax; `,` against `;` for the locale |
| Total too low | Range stops before the last rows, or numbers are stored as text |
| Total too high | Subtotals or duplicates are counted as well |
| One row behaves differently | A number was typed over the formula, or the reference moved |
| No error but wrong | A rate or date typed inside the formula, or an approximate lookup without `FALSE` |

If the right value depends on a decision of theirs (which tax rate?), ask; do not choose one.
For "check everything", fix clear errors, and list judgment calls for them to decide.
