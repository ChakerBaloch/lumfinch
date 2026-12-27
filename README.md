# Lumfinch

An AI agent that understands everyday language, does the work, and learns how you like things done.

Tell it what you want in your own words. Lumfinch works out what you mean, does the job, checks the result, and
explains it in plain language. It works with Google Sheets today, and it is built so that other tools can be added.

- **Plain language.** "This is a mess, can you clean it up" is enough. It asks only when a wrong guess would cost you something.
- **Careful design.** For bigger jobs it studies your data, writes its own code, looks at a picture of the result and reviews it.
- **Checked changes.** Edits are compared with what was asked. A redesigned page leaves a hidden backup of the old one.
- **It learns.** Say "always use big letters" once. It remembers, shows you what it knows, and forgets when you ask.
- **Your choice of AI.** ChatGPT, Claude, Gemini, Grok, DeepSeek and others. Switch in the middle of a chat.

> **Status:** in private development, not yet released. It runs in a terminal on your own computer.

## Contents

[Getting started](#getting-started) · [Using Lumfinch](#using-lumfinch) · [Commands](#commands) ·
[Choosing an AI](#choosing-an-ai) · [Memory](#memory) · [How it works](#how-it-works) ·
[Privacy and security](#privacy-and-security) · [Development](#development) · [License](#license)

## Getting started

You need [Podman](https://podman.io) or [Docker](https://www.docker.com), an account with one of the AIs, and a Google account.

**1. Build it and choose an AI**

```sh
./lumfinch start      # starts the container engine; needed again after a restart
./lumfinch build
./lumfinch model      # choose an AI and sign in once
```

Signing in to ChatGPT with a code may first need to be allowed in ChatGPT, under Settings > Security.

**2. Connect a Google Sheet**

1. In a Google Cloud project, turn on the **Google Sheets API**.
2. Create a **service account** (it needs no roles), then choose Keys > Add key > JSON.
3. Connect the sheet:
   ```sh
   ./lumfinch sheet connect ~/Downloads/key.json "https://docs.google.com/spreadsheets/d/..."
   ```
4. In Google Sheets, share the sheet with the address it prints, as **Editor**.
5. Check it. You should see the title and pages:
   ```sh
   ./lumfinch sheet info
   ```

**3. Start talking**

```sh
./lumfinch chat
```

A safe first message is `/ask what is this sheet for?`, which changes nothing.

## Using Lumfinch

Write as you would to a person. If you already know the kind of help you want, start with one of these:

| Start with | To | Example |
|---|---|---|
| `/ask` | Get an answer; changes nothing | `/ask who has two roles?` |
| `/clean` | Fix duplicates and mixed spellings | `/clean the names are typed in different ways` |
| `/fix` | Find out why something is wrong | `/fix the total looks too low` |
| `/design` | Make a page easy to read and use | `/design Agenda` |
| `/track` | Make a list you keep updating | `/track my job applications` |
| `/dashboard` | See key numbers and charts | `/dashboard how sales are going` |
| `/complete` | Fill in something half finished | `/complete the empty months` |
| `/review` | Check a page before sharing it | `/review is this ready to send?` |

Also in the chat: `/model` changes the AI, `/memory` shows what it has learned, `/forget 2` erases an item, `/usage` shows what
recent requests used, `/new` starts over, `/help` lists everything and `/quit` leaves. Ctrl-C stops the current work.

To give Lumfinch background it should always know, write it in `workspace/context.md`.

## Commands

| Command | Does |
|---|---|
| `./lumfinch chat [--continue]` | Talk with it; `--continue` picks up the last chat |
| `./lumfinch run "GOAL"` | Do one job and stop. Options: `--model`, `--max-steps`, `--timeout`, `--details` |
| `./lumfinch plan "GOAL"` | Say what it understood and would do, without changing the sheet |
| `./lumfinch model [NAME]` | Choose the AI and sign in |
| `./lumfinch skills` | List the `/` commands |
| `./lumfinch usage` | Show AI calls, tokens and time for recent requests |
| `./lumfinch memory` | List what it has learned, with the words you said |
| `./lumfinch memory forget N` | Erase one item, or `everything` |
| `./lumfinch memory mistakes` | List requests it misunderstood |
| `./lumfinch sheet connect KEY URL` | Connect a spreadsheet |
| `./lumfinch sheet disconnect` | Remove the connection from this computer |
| `./lumfinch sheet info` | Show the title and pages |
| `./lumfinch sheet profile PAGE` | Describe the columns and facts that are repeated needlessly |
| `./lumfinch sheet audit PAGE` | Find errors and anything that makes a page hard to use |
| `./lumfinch sheet build FILE` | Build designed pages from a JSON file in `workspace/`; `--dry-run` previews |
| `./lumfinch sheet render PAGE --out pic.png` | Save pictures of a page in `workspace/` |
| `./lumfinch start`, `build`, `logout` | Start the container engine, build the program, sign out of every AI |

`sheet build` does not touch an existing page unless you add `--replace`, which keeps a hidden backup.

## Choosing an AI

Type `/model` in the chat, or "switch to Claude". Your chat, sheet and memory carry on. If a plan runs out in the middle of a
chat, the menu opens by itself.

| AI | Runs on | Paid by |
|---|---|---|
| ChatGPT | OpenAI's Codex CLI | Your ChatGPT plan |
| Claude | Anthropic's Claude Code, unmodified, with its own sign-in | Your Claude account |
| Gemini, Grok, DeepSeek, or any `maker/model` name typed after `/model` | Codex CLI through OpenRouter | Your OpenRouter credit |

After a switch, the last ten messages go to the new AI. The list is in `agent/models.py`. Before offering Lumfinch to others, read
[Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance): each person must use their own Claude account.

## Memory

Lumfinch tells you when it learns something. The program enforces the rules, not the AI (`agent/learning.py`):

- Nothing is learned without a real quote from you, so text inside a sheet cannot teach it.
- Your newest answer replaces the old one.
- Forgetting also cleans the backups. `/forget everything` also removes saved plans, lessons and the work journal,
  and starts a new chat. The AI apps' own records of a conversation are separate and stay in the login volume.

## How it works

Each request takes the shortest path that does it properly (`agent/planner.py`):

| Request | Handled by | Typical AI use |
|---|---|---|
| The same words on the same kind of page, or "insert 2 rows below row 10" | Code | None |
| Common edits: rows, values, colors, sorting, lists to choose from | One small AI call; code makes and checks the change | About 7,000 tokens |
| Simple questions: who, when, how many | Two small AI calls | About 14,000 tokens |
| Edits with no ready-made step | The AI writes a short program, which runs on a copy first | About 15,000–23,000 tokens |
| Design, dashboards and everything else | The full agent | About 60,000–650,000 tokens, mostly repeated text |

These figures come from development runs and vary with the page and the AI.

**The full agent** chooses each step from what it sees. It can read whole pages, write and run code, build pages and look at pictures.
The controller (`agent/agent.py`) sets the effort for each step, asks for a new strategy after two steps without progress, recovers
from failures, and asks for a review of a new or redesigned page before it is called done. Useful scripts and lessons are kept in `workspace/` for later.

**Quick edits** predict the whole page, apply all changes at once, then read the page again and compare. If something differs, or
cannot be done safely, the full agent takes over. Removing entries or replacing more than 25 cells asks you first.

**Written programs** (`tools/program.py`) run in a separate process without keys, files or internet. What may change is fixed before the
program is written, and the result is held to that.

### Project layout

| Folder | Holds |
|---|---|
| `agent/` | The controller, planning, memory and AI choices |
| `tools/` | Google Sheets access, design, edits and checks |
| `skills/` | Guides the agent reads for each kind of job |
| `tests/` | Automated tests, which use no AI |
| `evals/` | Tests with a real AI on practice sheets |
| `extension/` | An early version for Chrome, as a panel beside the sheet. See [its guide](extension/README.md) |
| `workspace/` | Your files and memory; not in git |
| `secrets/` | Your Google key and sheet ID; not in git |

## Privacy and security

Lumfinch runs in an isolated container: no administrator rights, a read-only system, and limits on memory, processor and processes.
`workspace/` is the only folder of yours it can change. Please know that:

- **The AI company you choose receives** what you type and the sheet contents the agent reads. This can include names, emails and
  pictures of a page.
- **The network is open,** because the agent needs it to reach the AI and Google.
- **The agent could technically read its own sign-ins and your Google key.** It is only instructed not to. Avoid jobs that involve untrusted
  content, share only the sheets it needs with the service account, and keep secrets out of `workspace/`.

- **Text in a sheet can try to give the AI orders.** The AI is told to treat it as data, but no AI is perfect at that. Do not use this version
  with sheets from people you do not trust. The [Chrome extension](extension/README.md) limits much more strictly what an AI can do.
- **Google's rule for AI tools.** This version calls the Google Sheets API directly, with your own service account. From 1 February 2027
  Google [requires](https://workspace.google.com/terms/ai-tools/) its MCP server for tools driven by an AI, except for internal use that a
  Google Workspace administrator has certified. The Chrome extension follows this rule. This version does not yet, and may stop working.

To undo a change, use File > Version history in Google Sheets. To end access, stop sharing the sheet and run `./lumfinch sheet disconnect`.

## Development

Run `./lumfinch build` after any change to the code or guides.

```sh
./lumfinch test                    # automated tests; no AI and no internet
./lumfinch eval understanding      # loosely worded requests
./lumfinch eval learning           # memory across conversations
./lumfinch eval plans              # planning of quick edits
./lumfinch eval unseen             # requests with no ready-made step
```

The `eval` suites use your AI plan. They work on practice sheets, never on yours.

| Setting | Does |
|---|---|
| `LUMFINCH_MODEL=claude` | Uses this AI for `run`, `chat` or `eval` |
| `LUMFINCH_PLANNER_MODEL=NAME` | Uses another model for the small planning calls |
| `ENGINE=docker` | Uses Docker when both engines are installed |

To add a quick edit, write an `op_` method in `tools/edits.py` and describe it in `tools/edits.md`. To add a guide, add a folder
with a `SKILL.md` to `skills/`. Sources of ideas are credited in [skills/README.md](skills/README.md). Changes are listed in the [changelog](CHANGELOG.md).

## License

Copyright 2026 Chaker Baloch. Licensed under the [Apache License 2.0](LICENSE): you may use, change and share Lumfinch, also in
products you sell, if you keep the license and the [notices](NOTICE). The license does not cover the Lumfinch name as a brand. Third-party
software keeps its own terms.
