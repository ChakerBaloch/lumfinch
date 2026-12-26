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
- A name that is already on the page keeps its spelling: "give it to lily" writes "Lily".

## First version, 2026-12-23

- An agent in an isolated container that designs Google Sheets, with five guides.
