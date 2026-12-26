---
name: build-dashboard
description: Read when the goal involves a dashboard, KPIs, charts, a summary or report, or letting people filter by a dropdown.
metadata:
  command: dashboard
  example: Show how sales are going, by region
---

# Build a dashboard that answers a question

Write the 2 or 3 questions it must answer. Each block answers one; delete any that answers none.

## Structure

- **Dashboard tab:** title, `controls`, 3 to 6 `kpis`, 1 to 4 `charts`, then a short `view` of the rows
  behind the numbers.
- **Data tab:** one clean `table`, one row per record. Everything is calculated from it.
- **Summary tab** (e.g. "Calc"): small tables that feed the charts, one row per category.
  Keep it visible unless the user wants it hidden.

## Dropdowns that really work

A dropdown must change the cards, the charts and the view, or it is decoration. Include "All":

```
=IF({control.region}="All", SUM({sales.Amount}), SUMIFS({sales.Amount},{sales.Region},{control.region}))
=IFERROR(FILTER({{sales.Date},{sales.Item}}, ({control.region}="All")+({sales.Region}={control.region}), {sales.Item}<>""), "No matches")
```

- With `options_from`, "All" must be a row of that table; a fixed `options` list is simpler.
- Good filters have 2 to 12 values. One or two dropdowns are enough.
- SUMIFS and COUNTIFS treat `*`, `?` and a leading `<`, `>` or `=` in a criterion as special.
- A chart broken down by the filtered category collapses to one bar. Leave that chart unfiltered.
- Say in a `note` what the dropdown affects.

## Choose the chart

| Question | Chart |
|---|---|
| Change over time | `line` |
| Compare categories | `bar` (long labels) or `column` (8 or fewer short ones), sorted by value |
| Composition across categories | `stacked`, or `stacked100` to compare shares |
| Two measures with different units | `combo`; name both units in the title |
| Share of a whole, 2 to 4 parts | `donut`; otherwise `bar` |

- With fewer than 3 points, or when all values are equal, use a card instead of a chart.
- Title it with the message or measure and its unit: "Revenue by region (USD)".
- More than 10 categories: top 9 plus "Other".
- Do not mix units on one axis.

## Verify

Work out each card and two chart values independently in Python from the source rows and compare.
Then set the dropdown to another value with `sheet write ... --overwrite`, read the cards again,
check them, and set it back.
