# Changelog

## Unreleased

### Added
- Thirteen guides in all, including understanding loose requests, plain language, cleaning data, trackers, templates and repairs.
- Commands to start a message with: `/ask`, `/clean`, `/fix`, `/design`, `/track`, `/dashboard`, `/complete`, `/review`.
- Chat mode, and `plan`, which shows what would be done without changing anything.
- Memory: learns lasting wishes from your own words, shows them, and forgets on request.
- A choice of AI: ChatGPT, Claude, and others through OpenRouter.
- Quick paths for common edits, simple questions and short written programs, each checked by code.
- `usage`, which shows AI calls, tokens and time for each request.
- Test suites for understanding, learning, planning and unseen requests.
- The Apache License 2.0.
- An early Chrome extension: a panel beside the open Google Sheet, using the same planner, edits and checks.
- In the extension: "Continue with ChatGPT", which uses your own ChatGPT plan. OpenRouter is now only an option in Settings.
- In the extension: Lumfinch opens only the Google Sheets you pick, each picked once on Google's own page.
- Formulas that could carry data out of a sheet are recognized in every spelling, and the extension checks everything it sends once more.
- In the extension: Google Sheets is reached through Google's MCP server, as Google requires of AI tools from 1 February 2027. Google's
  own approval questions are shown in the panel. Notes about sheets are erased after 29 days and on **Disconnect Google**.
- In the extension: programs written by the AI run in a sandboxed page, without network, sign-ins or access to the extension.
- In the extension: `npm run package`, which makes the file for the Chrome Web Store.
- Texts, pictures and a checklist for publishing the extension, in `extension/publishing/`.

### Changed
- The project is now called **Lumfinch**, and its command is `./lumfinch`.
- `sheet-setup` and `sheet-remove` are now `sheet connect` and `sheet disconnect`.
- `forget` and `misreads` are now `memory forget` and `memory mistakes`.
- `eval`, `eval-learning`, `eval-plans` and `eval-unseen` are now `eval understanding`, `learning`, `plans` and `unseen`.
- `AGENT_MODEL` and `PLANNER_MODEL` are now `LUMFINCH_MODEL` and `LUMFINCH_PLANNER_MODEL`.

### Fixed
- `usage` counted Claude's tool uses as AI calls. It now counts the calls themselves.
- Pages with similar names, such as "Rent 2027" and "Rent 2027 sums", are no longer mixed up.
- When Google's per-minute limit is reached, Lumfinch waits and tries again instead of stopping.
- When the connection drops during a quick edit, the agent is told that the change may already be there, so it is not made twice.
- Codes such as 02139 and phone numbers such as +1555... keep their first zero or plus sign.
- Adding or changing a number, date or time and then sorting is no longer reported as a mistake.
- Saying that a reused plan was wrong now forgets that plan, and no other.
- Replacing more than 25 cells asks first, whichever way it is done.
- A written program cannot get around its limits by renaming a column.
- Text that starts with a plus or minus sign is never turned into a formula.
- Raw requests that make a page smaller need `--allow-risky`.
- Merged headings that are not bold are still found after rows have moved.
- "Change to N/A" no longer switches the AI. Exact `maker/model` names need `/model`.
- Count totals no longer include section titles.
- `/forget everything` also removes the lessons and the work journal, which could repeat earlier requests.

## First version, 2026-12-23

- An agent in an isolated container that designs Google Sheets, with five guides.
