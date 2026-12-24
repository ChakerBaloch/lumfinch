# GPT sandbox agent

An agent that runs in a locked-down container and uses your **ChatGPT subscription**
(through OpenAI's Codex CLI), not an API key.

```sh
podman machine start agent-sandbox   # after a reboot; not needed with Docker
./sandbox build
./sandbox login                      # asks permission, then shows a URL and code
./sandbox run "Write and test a CSV to JSON converter"
```

Device-code sign-in may first need enabling in ChatGPT under Settings > Security.
Results appear in `workspace/`. Options for `run`: `--model`, `--max-steps`, `--timeout`.
Other commands: `shell`, `test`, `logout`. Force an engine with `ENGINE=docker`.

## What is dynamic

After each step the model reports its status, progress, strategy and next step. The controller
(`agent/agent.py`) uses that to:

- set the reasoning effort of the next step
- force a different strategy after two steps without progress
- recover from failed or timed-out steps, and stop if they repeat
- ask you a question when a decision is yours
- review a changed sheet as its reader before finishing
- carry new tools (`workspace/skills/`) and lessons (`workspace/.agent/`) into later runs

## Isolation

Non-root, no capabilities, read-only system, and limits on memory, CPU and processes.
`workspace/` is the only folder of yours it can see.

Two limits to know about:

- **The network is open.** The agent needs it for the model and for downloads.
- **The agent can technically read its own ChatGPT login** in `/auth`; it is only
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
picture of the result and fix it. When a run changes the sheet, the controller asks for one such
review before accepting "done". Run `./sandbox build` after editing a guide.

| Command | Does |
|---|---|
| `./sandbox sheet profile TAB` | Columns, types and facts that are repeated needlessly |
| `./sandbox sheet audit TAB` | Errors and anything that makes the tab hard to use |
| `./sandbox sheet build FILE` | Builds designed tabs from a JSON file in `workspace/` (`--dry-run` to preview) |
| `./sandbox sheet render TAB --out pic.png` | Saves pictures of the tab in `workspace/` |

`build` refuses to touch an existing tab unless given `--replace`, which keeps a hidden backup tab.

The key is copied to `secrets/` (git-ignored). The agent can technically read it, so share
only this sheet with the service account. Sheet contents go to OpenAI as part of the
agent's work. To undo edits, use File > Version history in Google Sheets. To revoke access,
unshare the sheet and run `./sandbox sheet-remove`.
