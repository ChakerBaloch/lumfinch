Steps are done in order: {"op": NAME, "args": {...}}. Name columns by their heading. Leave out arguments you do not need.

ROWS is "header", "title", "groups" (group headings), "data" (all entries), "all" (headings and entries), {"numbers": [12, 13]} (row numbers
on the sheet) or {"where": W}. W is {"column": C, TEST: value}, or a list of them that must all hold. TEST is one of
is, contains, above, below, empty (true/false).
COLOR is red, orange, yellow, green, blue, purple, pink, gray, white, black or "#RRGGBB".

- space_groups {rows: 1, by: C} blank rows after each group. Leave out `by` when the page has group_headings; else a new group starts where C changes
- insert_rows {row: N, count: 1, side: "above"|"below"}
- remove_blank_rows {}
- add_entry {values: {C: value}, group: "part of a group heading"} new entry, styled like its neighbors
- delete_rows {rows: ROWS, one: true} the person confirms before it happens
- set_values {rows: ROWS, column: C, value, one: true}
- replace_text {find, replace, columns: [C]}
- add_column {name, after: C}
- rename_column {column: C, name}
- hide_columns {columns: [C], hidden: true|false}
- sort {by: [C], descending: false, first: "Till"} must be the last step; `first`: the value they want at the top, required if they named one; stays inside each group Only A to Z (Floor before Till), small to large or early to late, or the reverse. Check that this really gives the order they asked for; any other order needs a program.
- style {rows: ROWS, columns: [C], bold, italic, underline, strike, size: POINTS, text_color: COLOR, fill: COLOR, align: "left"|"center"|"right", wrap}
- number_format {columns: [C], kind: "date"|"time"|"currency"|"percent"|"number"}
- highlight {where: W (a single one), fill: COLOR, columns: [C]} colors matching entries, and keeps doing so when values change
- dropdown {column: C, options: [...]}
- checkboxes {column: C}
- borders {on}, freeze_header {on}, filter {on}
- width {columns: [C], size: "fit"|PIXELS}
- rename_page {name}

`one: true` means a single entry was meant; use it whenever the person names one person or thing.
