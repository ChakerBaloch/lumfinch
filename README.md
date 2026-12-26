# GPT sandbox agent

An agent that runs in a locked-down container and works with the AI you choose: ChatGPT, Claude, Gemini and others.

```sh
podman machine start agent-sandbox   # after a reboot; not needed with Docker
./sandbox build
./sandbox model                      # pick an AI and sign in once
./sandbox run "Write and test a CSV to JSON converter"
```

Or talk with it, keeping the whole conversation:

```sh
./sandbox chat              # /new starts over, /quit leaves, Ctrl-C stops current work
./sandbox chat --continue   # pick up the last chat
```

Put background the agent should always know in `workspace/context.md`; `chat` and `run`
both read it at the start.

### Ask in your own words

"this is a mess, can you clean it up" is enough. The agent looks at the sheet, says what it understood
("Understood: ..."), and asks one question only when a wrong guess would cost you something.
If you know what you want, start with a command, in `chat` or `run`:

| Command | For |
|---|---|
| `/ask` | A question about your data; changes nothing |
| `/clean` | Duplicates, mixed spellings, numbers stored as text |
| `/fix` | Errors and totals that look wrong |
| `/design` | A layout that is easy to read and use |
| `/track` | A list you will keep updating |
| `/dashboard` | Key numbers and charts |
| `/complete` | Filling in a structure you already have |
| `/review` | A check before you share it |

Replies use everyday words (`skills/speak-plainly`). Add `--details` to see every step and command.
`./sandbox plan "..."` shows what it understood and would do, without changing the sheet.
`./sandbox eval` tests its understanding on loosely worded requests and practice sheets
(`evals/requests.json`); it uses your ChatGPT plan unless you name another AI.

### Change the AI

Type `/model` in chat (or "switch to Claude") and pick a number. The chat, your sheet and what the agent has
learned about you carry on. When a plan runs out in the middle of a chat, the menu opens by itself.
Outside chat: `./sandbox model`, or `./sandbox run --model claude "..."` for one run.

| AI | Runs on | Paid by |
|---|---|---|
| ChatGPT | OpenAI's Codex CLI | Your ChatGPT plan |
| Claude | Anthropic's Claude Code, unmodified, with its own sign-in | Your Claude account |
| Gemini, Grok, DeepSeek, or any `maker/model` name | Codex CLI through OpenRouter | Your OpenRouter credit |

The chosen company receives what you type and the sheet contents the agent reads. After a switch, the last ten messages
go to the new one. `AGENT_MODEL=claude ./sandbox eval` tests understanding with another AI.
The list is in `agent/models.py`. Before offering this to others, read
https://code.claude.com/docs/en/legal-and-compliance : each person must use their own Claude account.

### It learns how you like things

Say "always big letters" once and later sheets follow it. The agent tells you when it learns something.
A wish can hold everywhere, in one sheet, on one page, or only for the present task.
`./sandbox memory` lists what it knows and the words you said; `./sandbox forget 2` erases one item,
`./sandbox forget everything` erases all. In chat, use `/memory` and `/forget`.

The program, not the model, enforces the rules (`agent/learning.py`): nothing is learned without a real quote from
you, so text inside a sheet cannot teach it; the newest answer replaces the old one; forgetting also cleans
backups. The AI apps' own records of a conversation are separate: they stay in the sandbox's login volume.
`./sandbox misreads` lists misunderstandings, to turn into tests. `./sandbox eval-learning` tests all this.

Device-code sign-in may first need enabling in ChatGPT under Settings > Security.
Results appear in `workspace/`. Options for `run`: `--model`, `--max-steps`, `--timeout`.
Other commands: `shell`, `test`, `logout`. Force an engine with `ENGINE=docker`.

## How a request is handled

The cheapest way that does the job properly is tried first (`agent/planner.py`):

| Request | Handled by | Model use |
|---|---|---|
| Same words on the same kind of page as before, or "insert 2 rows below row 10" | Code | None |
| Common edits: rows, values, colors, sorting, lists to choose from... | One small call makes a plan; `tools/edits.py` carries it out | About 7,000 tokens |
| Simple questions: who, when, how many | One small call to plan, one to answer | About 14,000 |
| How one page looks or is arranged | The designer: one call to route, one for the whole design; code does the rest | About 15,000 |
| Everything else | The full agent, with the fitting guides already opened | 60,000 and up |

A ChatGPT plan runs through Codex, which adds about 4,700 tokens to every call.

- **Checked by code.** Each edit predicts the whole page, applies all changes at once, reads the page again and compares contents,
  looks and choices. A difference, or anything it cannot do safely, goes to the full agent. Removing entries asks first.
- **Less is sent.** Planning sees headings, group names and short lists of choices, not entries. A simple question sends only the
  columns it needs. The full agent can still read whole pages, and looks at pictures after building or restyling one.
- **Reused plans** (`workspace/.agent/plans.json`) hold no requests or names. One is dropped when you say it was wrong.
- **Only fitting lessons and scripts** are told to the agent.

**Requests without a ready-made step** get a small program. The first call sees only the outline of the page and fixes which
kinds of change and which columns are allowed. A second call sees the entries it needs and writes a short program with the functions in
`tools/program.md`. `tools/program.py` runs it on a copy, in a separate process without keys, files or internet, holds the
result to those limits, and only then is it applied and compared. Errors go back to the model, for at most three programs; after that
the full agent takes over. `./sandbox eval-unseen` measures this on 37 requests that nothing was made for (`evals/unseen.py`).

`/usage` or `./sandbox usage` shows what each request used: AI calls, new text, repeated (cached) text and written text. `./sandbox eval-plans` tests the planning; `PLANNER_MODEL=... ` tries
another model for it. To add an edit, write an `op_` method in `tools/edits.py` and describe it in `tools/edits.md`.

## How a page is designed

`agent/studio.py` designs an existing page with one model call; everything else is code:

1. **Look** (`tools/analyze.py`): what each column seems to be, which column settles which, what is repeated, which other pages use this one,
   and what must not move (merged or protected cells, formulas that count positions, and so on).
2. **Remember** (`tools/state.py`): the saved design of the page is compared with the live page. Columns that were renamed are recognized. What the
   person changed by hand, or said they like, is locked. No entries are stored, only short fingerprints.
3. **Specify**: the model says what the columns mean, what the reader needs, and what would make good headings and totals. It sees structure and short lists
   of values, not all entries; names, phone numbers and the like are only described.
4. **Rank** (`tools/layout.py`): code lists the possible layouts, drops those that break a *limit*, and scores the rest by weighted
   *preferences* (`WEIGHTS`), such as repetition, width, group sizes and how much is moved. The idea is Draco's; the parts of a table are those of Great Tables.
5. **Apply and prove**: all changes go in one step. The page is read again and compared cell by cell, totals are worked out a second time, and pages with
   formulas that read this one must show the same results. If anything differs, everything is put back. "undo" also puts it back later.
6. **Review only if needed**: if code finds cut-off text or a page that is too wide, the model gets a picture and may change sizes and widths, nothing else.

The request fixes the largest change allowed before any entry is seen (`LEVELS`): `targeted` (one look), `visual` (looks and widths), `structure`
(also grouping, order and hiding) or `redesign` (also a title, totals and lists to choose from).

New pages, dashboards and work on several pages stay with the full agent. It starts each job with a short state instead of the whole conversation, and
is sent back only when code finds a problem on the pages it changed. The `sheet` command then holds it to repairs on those pages.

`./sandbox eval-designs dev` measures designs on temporary pages, which are removed again. `evals/design_cases.py` holds the pages. The `SEALED` ones are for a
final measurement: do not tune against them.

## What is dynamic

After each step the model reports its status, progress, strategy and next step. The controller
(`agent/agent.py`) uses that to:

- set the reasoning effort of the next step
- force a different strategy after two steps without progress
- recover from failed or timed-out steps, and stop if they repeat
- ask you a question when a decision is yours
- send the agent back once if code finds problems on the pages it changed
- carry new tools (`workspace/skills/`) and lessons (`workspace/.agent/`) into later runs

## Isolation

Non-root, no capabilities, read-only system, and limits on memory, CPU and processes.
`workspace/` is the only folder of yours it can see.

Two limits to know about:

- **The network is open.** The agent needs it for the model and for downloads.
- **The agent can technically read its own sign-ins** in `/auth`; it is only
  instructed not to. Avoid goals that involve untrusted content, and do not put
  secrets in `workspace/`.

## Google Sheets

The agent can read and write one spreadsheet, using a Google service account that only
sees what you share with it.

1. In a Google Cloud project, enable the **Google Sheets API**.
2. Create a **service account** (no roles needed), then Keys > Add key > JSON.
3. `./sandbox sheet-setup ~/Downloads/key.json "https://docs.google.com/spreadsheets/d/..."`
4. Share the sheet with the address it prints, as **Editor**.
5. `./sandbox sheet info` should show the title and tabs.

### Sheets made for people

Built-in guides in `skills/` teach the agent to profile the data, pick a layout, build it, then look at a
picture of the result and fix it. Run `./sandbox build` after editing a guide.

| Command | Does |
|---|---|
| `./sandbox sheet profile TAB` | Columns, types and facts that are repeated needlessly |
| `./sandbox sheet audit TAB` | Errors and anything that makes the tab hard to use |
| `./sandbox sheet build FILE` | Builds designed tabs from a JSON file in `workspace/` (`--dry-run` to preview) |
| `./sandbox sheet render TAB --out pic.png` | Saves pictures of the tab in `workspace/` |

`build` refuses to touch an existing tab unless given `--replace`, which keeps a hidden backup tab.

The key is copied to `secrets/` (git-ignored). The agent can technically read it, so share
only this sheet with the service account. Sheet contents go to the AI you chose as part of the
agent's work. To undo edits, use File > Version history in Google Sheets. To revoke access,
unshare the sheet and run `./sandbox sheet-remove`.
