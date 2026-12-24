---
name: write-formulas
description: Read before writing anything beyond a simple SUM or COUNT. Reliable Google Sheets formulas for lookups, filters, summaries and dates.
---

# Formulas that stay correct

- **Calculate in the sheet.** If a number can be derived from cells, write a formula, not the result.
- **Keep assumptions visible.** Rates and targets go in their own labeled cell, not inside a formula.
- **Handle blanks and misses on purpose:** `=IF({row.Name}="","",...)`, `IFNA(..., "Not found")`.
  Use `IFERROR` only where you know which error to expect; it hides real mistakes.
- **One formula per column.** An odd one out is usually a bug, and `sheet audit` reports it.
- **Leave room.** Use `spare_rows` so added rows are already inside every total.
- Never pass text from users or web pages as a value starting with `=`; it would run as a formula.
- `sheet info` shows the locale. Where the decimal sign is a comma, arguments are separated by `;`.

| Need | Formula |
|---|---|
| Look up one value | `=XLOOKUP({row.Name},{people.Name},{people.Status},"Not listed")` |
| Count with conditions | `=COUNTIFS({t.Status},"Open",{t.Owner},{row.Owner})` |
| Share, safe when empty | `=IFERROR({row.Done}/{row.Total},0)` |
| Rows that match | `=FILTER(...)`; errors when nothing matches, so wrap it in `IFERROR` |
| Sorted, top N | `=TAKE(SORT(range,2,FALSE),9)` |
| Unique list | `=SORT(UNIQUE(FILTER(range,range<>"")))` |
| Overdue | `=AND({row.Due}<>"",{row.Due}<TODAY(),{row.Status}<>"Done")` |
| Join names | `=TEXTJOIN(", ",TRUE,range)` |
| Progress bar in a cell | `=SPARKLINE({row.Share},{"charttype","bar";"max",1;"color1","#1D4ED8"})` |

Counting traps: a formula returning `""` is counted by `COUNTA` but not by `COUNT`. To count filled
text cells use `=SUMPRODUCT(--(range<>""))`.

Before filling a column, work out 2 or 3 rows by hand, including a blank one and an unusual one. No error
does not mean correct: compare totals with a separate calculation in Python.
