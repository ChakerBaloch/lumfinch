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

**Google sign-in.** Google ties a client ID to one extension ID, and Chrome works out the ID of an unpacked extension from the place of
its folder. The client ID in `src/manifest.json` belongs to `knmiolillcfndcnjinogljjgdaanbbpm`. If Chrome shows another ID for your copy:

1. In a Google Cloud project, turn on the **Google Sheets API** and set up the OAuth consent screen, with yourself as a test user.
2. Create an **OAuth client ID** of the type **Chrome Extension**, with the ID that Chrome shows.
3. Copy `config.example.json` to `config.json`, put the client ID in it, and build again.

## How it works

| File | Does |
|---|---|
| `src/panel.js` | The chat. Holds the sign-ins and carries messages between you, the AI and the engine |
| `src/engine.worker.js` | Runs the project's Python (`agent/planner.py`, `tools/`) inside Chrome, and reaches Google Sheets |
| `src/program.worker.js` | Runs programs written by an AI. It has no sign-ins, and is ended after 15 seconds |
| `src/chatgpt.js` | Signs in to ChatGPT and uses the person's plan |
| `engine/desk.py` | Takes a request from start to end |
| `engine/memory.py` | What it remembers, with the rules of `agent/learning.py` |

- Removing entries, replacing more than 25 cells, and building pages ask for a yes first. The page is read again after the yes.
- After a change may have reached Google, nothing is tried again by itself.
- The AI's key never reaches the Python code, and the Google sign-in never reaches the AI.
- The ChatGPT sign-in is held in memory only, because OpenAI asks apps to keep it out of browser storage. An OpenRouter key and what
  Lumfinch remembers are kept by Chrome on this computer. Anyone who can use this Chrome profile can use them.
- OpenAI sends the browser back to an address on this computer. An extension cannot listen there, so Chrome opens `callback.html`
  instead. Only an answer to the sign-in that the panel started is accepted.

`tests/test_extension.py` covers the engine and runs with the other tests.

## Before it can go in the Chrome Web Store

- OpenAI offers plan use to open-source and locally hosted apps. This repository has to be public for that, and a paid version needs
  [OpenAI's approval](https://openai.com/form/sign-in-with-chatgpt-interest/). The button also needs OpenAI's official logo.
- Google must verify the app, because it asks to see and change spreadsheets. This needs a home page and a privacy policy.
- A Web Store developer account, a listing with screenshots, and answers about how data is used.
- The Web Store gives the extension a new ID, which needs its own OAuth client ID.
