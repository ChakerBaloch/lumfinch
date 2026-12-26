---
name: complete-template
description: Read when a sheet already has a structure and the person wants it filled in or finished - budgets, forecasts, financial models, forms, reports with empty cells.
metadata:
  command: complete
  example: Finish the forecast columns using the assumptions tab
---

# Complete someone else's structure

The layout is theirs. Success is that it looks as if they had finished it themselves.

1. **Map it first.** Read all related tabs with values and `--formulas`. Mark inputs, calculated cells, empty
   cells to fill, and cells to leave. Look for a legend: input cells often have their own color.
2. **Learn its conventions** from the finished parts: signs (are costs negative?), units, rounding, period
   direction, how neighbors write the same formula. Follow them even if you would do it differently.
3. **List what will be filled and from where** before writing. An empty cell with no source stays empty and is
   reported. Never invent an assumption; ask, or point to the labeled cell that needs a value.
4. **Write formulas, not results,** that refer to the assumption cells. Try the first one with `sheet try`, check
   it by hand, then fill the row. Work in order of dependency: inputs, calculations, totals, ratios.
5. **Only fill the target cells.** Use `sheet write` on exact ranges. No `sheet build`, no restyling, no moved rows.
6. **Check the logic, not only errors:** totals equal their parts, balance checks are zero, closing equals the
   next opening, the first and last period work, and a changed assumption flows through.
   Restore any value you change for a test.

Financial models: growth and margins as fractions, the same formula across every period, and sources noted for
typed numbers. If a circular reference is intended (interest on average debt), say so and do not break it silently.
