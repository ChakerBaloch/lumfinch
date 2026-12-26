---
name: design-sheet
description: Read whenever you create, redesign or format a sheet for people. Covers choosing the layout and the design file format for `sheet build`.
metadata:
  command: design
  example: Make this agenda easy to follow for the event team
---

# Design a sheet people enjoy using

A person should understand the tab within five seconds and know what to do next.
Correct data in a confusing layout is a failed result.

## Workflow

1. **Understand.** `sheet info`, then `sheet profile TAB` on every source tab. See `understand-data`.
2. **Name the reader and their job** in one sentence: "The organizer checks who has not confirmed."
   Every block must serve that sentence. If two different jobs compete, use two tabs.
3. **Choose a pattern** below and write a design file. Generate it with a Python script when there
   are more than a few rows; never retype source data by hand.
4. `sheet build design.json --dry-run`, fix what it reports, then `sheet build design.json`.
5. **Look at it.** `sheet render TAB`, open the images, and follow `review-sheet`. Fix and rebuild.

## Choose the pattern

| The reader wants to | Build |
|---|---|
| Follow a schedule or program | Table with `section` rows, one line per item, breaks in `muted` style |
| Track work or people and update it | One table: status dropdowns, `input` columns, filter, count cards above |
| See how things are going | Dashboard: cards, dropdown, charts. See `build-dashboard` |
| Look things up from a long list | A `control` dropdown and a `view` that filters the list |
| Enter data | Few columns, dropdowns, `spare_rows`, notes on unclear headers |

## Rules that make it good

- **Say each fact once.** `sheet profile` lists `repeated_facts`. A value shared by the whole tab goes in
  the subtitle; a value shared by a group goes in its section row; facts about a person or product go
  in one lookup table. Do not make people read the same date 27 times.
- **When people have several roles or items,** give each person one row, with their details once and one column per
  role or item (or a short list). Each may have its own status column. No detail disappears in the process.
- **One line per thing.** Do not spread one item over several rows for each role. Put the
  people together in one cell ("Panel: A. Khan, R. Lee") unless each needs a separate status.
- **One source of truth.** A status is edited in exactly one place; everywhere else shows it by formula.
- **Order columns by reading:** what it is, when, who, status, then details. Aim for 4 to 8 columns.
- **What belongs together stands side by side:** start and end, first and last name, amount and unit. In a schedule the time comes first.
- **Keep real values.** Times, dates and amounts stay numbers that can be sorted and calculated. Do not turn them into text or
  join two of them in one cell for looks; put two narrow columns beside each other.
- **Help people get around a long page:** links to its sections at the top, kept in view, once there are about four sections.
- **Natural order.** Schedules start with the first event of the day. Lists start with what needs action.
- **Show what needs attention.** A card such as "Still to confirm" beats a card that is always 100%.
- **Color means something.** Only status tones carry color. Never use emoji as status.
- **No empty spacer columns, no repeated header rows, no merged data cells.** Use widths and sections.
- **Do not invent.** Leave unknown values blank or "TBD", and count them. A status such as "Accepted" must come
  from the source or from the user. What the user tells you counts as a source; otherwise use "Pending" and say so.
- **It belongs to the user, not to you.** They must be able to edit cells, add rows and add columns by hand
  without breaking it. Tabs with a `table` keep gridlines and free columns for that. Ask of each formula:
  would typing here be more natural? Calculate only what nobody should have to type.
- **Build it as a careful person would by hand.** If one tab can hold it, use one tab.
- Existing formatting the user made wins over these defaults. Change it only if they asked.

## Design file

```json
{"theme": "ocean", "tabs": [{"tab": "Tasks", "blocks": [
  {"type": "title", "text": "Launch plan", "subtitle": "Owner: Ops team"},
  {"type": "kpis", "items": [{"label": "Open", "value": "=COUNTIF({tasks.Status},\"Open\")", "tone": "warn"}]},
  {"type": "table", "name": "tasks", "spare_rows": 10,
   "columns": [
     {"name": "Task", "type": "text", "width": 260},
     {"name": "Due", "type": "date"},
     {"name": "Status", "type": "status", "options": {"Open": "warn", "Done": "good"}},
     {"name": "Days left", "type": "integer", "formula": "=IF({row.Due}=\"\",\"\",{row.Due}-TODAY())"}],
   "rows": [["Book venue", "2027-01-10", "Open"]]}]}]}
```

Themes: ocean, forest, plum, slate, amber. A tab may set `freeze_columns` (not with kpis).

**References.** Never type cell addresses for things you build; use names, across tabs too:
`{tasks.Status}` is a whole column, `{row.Due}` the same row, `{control.owner}` a dropdown's cell.

| Block | Fields |
|---|---|
| `title` | `text`, `subtitle` |
| `note` | `text`: one short instruction, e.g. what to edit |
| `kpis` | `items`: `label`, `value`, `type` (default integer), `tone`, `pattern`. Use 3 to 6 |
| `controls` | `items`: `name`, `label`, `value`, and `options` or `options_from` ("{table.Column}"), `help` |
| `table` | `name`, `title`, `columns`, `rows`, `spare_rows`, `highlight`, `totals`, `filter` (default true) |
| `view` | `name`, `title`, `columns`, `formula` (one spilling formula), `max_rows`, `highlight` |
| `charts` | `items`: `kind` (bar, column, stacked, stacked100, line, area, combo, donut), `title`, `table`, `x`, `y` (name or list). A combo draws the last `y` as a line on its own right-hand axis |

**Columns:** `name`, `type`, `width`, `align`, `note` (hover help), `pattern` (number format), plus
- types: text, longtext, integer, number, currency, percent (0.25 = 25%), date (2027-01-30),
  time (8:15 AM), datetime, checkbox, link, `choice` (`options` list), `status` (`options` with tones
  good, warn, bad, info, neutral)
- `formula`: fills every row, including spare ones, so handle blanks. The user is warned before editing it.
- `input: true`: text in the accent color, meaning "you edit this". Use it where a tab mixes editable and
  calculated columns; when everything is editable, say so in the subtitle instead
- `dim_repeats: true`: fades a value equal to the one above; the data stays filterable
- `scale: true`: shades numbers from low to high

**Rows** are lists holding only the columns without a `formula`, in order. Also:
`{"section": "Morning", "detail": "Chair: A. Khan"}` and `{"cells": [...], "style": "muted"}` (or `"strong"`).
Section rows turn the filter off, because sorting would scramble them.

**Highlight** tints whole rows: `[{"when": "{row.Due}<TODAY()", "tone": "bad"}]`.
**Totals:** `{"Cost": "sum"}` (sum, average, count).

Examples to adapt: `examples/schedule.json` (program plus people) and `examples/tracker.json`
(list, dropdown-driven dashboard and charts).

## Changing an existing tab

- Prefer a new tab, unless the user asked to change that one.
- `--replace` redesigns a tab in place and keeps a hidden backup. First read its current values and carry
  over everything people typed, statuses above all. Tell the user the backup's name.
- For a small change use `write` or `batch`, not a rebuild.
- `sheet batch` takes raw Sheets API requests for anything the design format lacks.
