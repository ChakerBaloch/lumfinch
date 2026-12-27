# Lumfinch for Chrome

A panel beside your Google Sheet. Open a spreadsheet, click the Lumfinch icon, and say what you want.

> **Status:** early version, not in the Chrome Web Store. It works with Google Sheets, not with Excel files. An Excel file opened
> in Google Sheets first has to be saved as a Google Sheet.

## How it differs from the terminal version

| | Terminal | Chrome |
|---|---|---|
| Set up | Container, Google key, sharing the sheet | Two sign-ins |
| Which sheet | The one you connected | The one in front of you, and the page you are on |
| AI | ChatGPT or Claude plan, or OpenRouter | ChatGPT plan; Claude, Gemini or GPT through OpenRouter |
| Edits, questions, small programs | Yes | Yes, with the same code |
| New pages and dashboards | Full agent, which also looks at pictures of the result | One design, checked by code before it is built |
| Memory | `workspace/` | This Chrome profile. The two do not share it |

**ChatGPT plan.** Choose **Continue with ChatGPT**, allow Lumfinch on the page that opens, and you are back in the panel. This uses
OpenAI's [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source), which is a preview. Use counts toward your
plan; see and limit it in [ChatGPT's settings](https://chatgpt.com/settings/usage). After Chrome restarts, one click connects again.

Anthropic and Google do not offer their plans to other apps. Claude and Gemini are in Settings, through OpenRouter, paid by use.

## Build it

You need Node.js. From this folder:

```sh
npm install
npm run build
```

Then open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick `extension/dist`. After a new build, press
the reload button there.

**Google.** People pick each sheet once, on Google's own page, and Lumfinch can open only those. This needs the client ID in
`src/client.js`. To set it up in a Google Cloud project:

1. Turn on the **Google Picker API**, the **Google Drive API** (the picker belongs to it), the **Google Sheets API** and the **Sheets MCP API**.
2. Under **Data Access**, add the permission `https://www.googleapis.com/auth/drive.file`.
3. Under **Clients**, create a client of the type **Web application**, with this authorized redirect URI:
   `https://<extension ID>.chromiumapp.org/google`. The extension ID is shown in `chrome://extensions`. Tick **Use this client for an
   AI-powered agent**: Google's Sheets server refuses clients without it. One of Google's guides says this cannot be changed later.
4. Put the client ID in `src/client.js`, or in a `config.json` like `config.example.json`, and build. The client secret is not needed.

## How it works

| File | Does |
|---|---|
| `src/panel.js` | The chat. Holds the sign-ins and carries messages between you, the AI and the engine |
| `src/engine.worker.js` | Runs the project's Python (`agent/planner.py`, `tools/`) inside Chrome, and reaches Google Sheets |
| `src/isolated.*`, `src/isolate.js` | Runs programs written by an AI, in a sandboxed page without network, sign-ins or access to the extension. Ended after 15 seconds |
| `src/mcp.js` | Reaches Google Sheets through Google's own MCP server, and passes on Google's questions before a change |
| `src/keep.js` | Erases what was worked out from a sheet after 29 days, or on **Disconnect Google** |
| `src/chatgpt.js` | Signs in to ChatGPT and uses the person's plan |
| `engine/desk.py` | Takes a request from start to end |
| `engine/memory.py` | What it remembers, with the rules of `agent/learning.py` |

- Removing entries, replacing more than 25 cells, and building pages ask for a yes first. The page is read again after the yes.
- Google [requires](https://workspace.google.com/terms/ai-tools/) tools driven by an AI to use its MCP server, and enforces this from
  1 February 2027. So the extension does not call the Sheets API itself. Google may ask for approval before a change, mostly in a shared
  sheet. That question is shown as Google wrote it, and the AI cannot answer it.
- After a change may have reached Google, nothing is tried again by itself.
- Google shows its permission page and its file picker together. The Google sign-in is held in memory only and renewed without a page.
- The AI's key never reaches the Python code, and the Google sign-in never reaches the AI.
- The ChatGPT sign-in is held in memory only, because OpenAI asks apps to keep it out of browser storage. An OpenRouter key and what
  Lumfinch remembers are kept by Chrome on this computer. Anyone who can use this Chrome profile can use them.
- OpenAI sends the browser back to an address on this computer. An extension cannot listen there, so Chrome opens `callback.html`
  instead. Only an answer to the sign-in that the panel started is accepted.

`tests/test_extension.py` covers the engine and runs with the other tests.

## Status

**26 December 2026:** Chaker Baloch tried the extension in Chrome with their own ChatGPT account and reported that it works. They did not list
the steps they tried. That build asked Google for all sheets. **Picking single sheets and the way through Google's MCP server came after it and have not been tried with real Google yet.**

| | Checked by |
|---|---|
| Signing in with a real ChatGPT account | Chaker Baloch, in Chrome |
| Picking a sheet, both sign-ins, questions, a written program, removing an entry, usage limits, expired sign-ins | Automatic checks in Chrome, with imitations of Google and the AI |
| The engine: edits, checks, memory | `tests/` |

Not confirmed one by one with real accounts: each kind of change, building new pages and dashboards, Claude and Gemini through OpenRouter.

**What it cannot do yet**

- Work with Excel files, or with a sheet that is not open in front of you.
- Answer many people on one day: Google allows 5,000 requests a day for all users of Lumfinch together. A question takes about 2, a change about 5.
- Look at a picture of a page it has built, as the terminal version does.
- Stay signed in to ChatGPT after Chrome restarts or the extension is reloaded. One click connects again.
- Be used by everyone: the Google sign-in is in testing, so only listed test users can connect.
- Share its memory with the terminal version or another computer.

## Publishing

It is not in the Chrome Web Store. What is needed, what it costs, and the texts and pictures are in [`publishing/`](publishing/README.md).
