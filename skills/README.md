# Built-in skills

Guides the agent reads when a goal calls for them. They are part of the image, so run `./sandbox build`
after editing one. The agent's own scripts are separate, in `workspace/skills/`.

The text and code here are original. Ideas came from:

- openai/plugins, `google-sheets`: ground edits in exact ranges, atomic batches, verify by rendering
- anthropics/knowledge-work-plugins (Apache-2.0), `explore-data`: column roles, grain, quality checks
- anthropics/skills (Apache-2.0), `xlsx`: formulas over fixed results, visible assumptions, input colors
- alanhoff/sheets-mcp (ISC): framing a task before choosing a tool, diagnosis before mutation, scratch formula tests
- atc07/sheets-mcp (MIT): dry runs, undo, checking for errors after each write
- yogaibhh/claude-build-dashboard-skill (MIT): JSON layouts, dropdown-driven formulas, chart choice
- robin900/gspread-formatting (MIT): coverage of formats and conditional rules
- RUCKBReasoning/SpreadsheetBench-2: judge the finished workbook; debugging, template and chart task types
- cmudig/draco2 (MIT): hard limits kept apart from weighted preferences, and ranking possible designs by their cost
- posit-dev/great-tables (MIT): the parts of a table: heading, row groups and their labels, column labels, body, totals
