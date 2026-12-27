# Lumfinch for Chrome

A panel beside your Google Sheet. Open a spreadsheet, click the Lumfinch icon, and say what you want.

> **Status:** early version, not in the Chrome Web Store. It works with Google Sheets, not with Excel files. An Excel file opened
> in Google Sheets first has to be saved as a Google Sheet.

## How it differs from the terminal version

| | Terminal | Chrome |
|---|---|---|
| Set up | Container, Google key, sharing the sheet | Two sign-ins |
| Which sheet | The one you connected | The one in front of you, and the page you are on |
| AI | ChatGPT or Claude plan, or OpenRouter | GPT, Claude or Gemini, through OpenRouter |
| Edits, questions, small programs | Yes | Yes, with the same code |
| New pages and dashboards | Full agent, which also looks at pictures of the result | One design, checked by code before it is built |
| Memory | `workspace/` | This Chrome profile. The two do not share it |

ChatGPT and Claude subscriptions cannot be used here. With OpenRouter each person signs in once and pays for their own use.

## Build it

You need Node.js. From this folder:

```sh
npm install
npm run build
```

1. Open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick `extension/dist`.
2. Copy the ID that Chrome shows for Lumfinch.
3. In a Google Cloud project, turn on the **Google Sheets API** and set up the OAuth consent screen. While it is in testing, add yourself
   as a test user.
4. Create an **OAuth client ID** of the type **Chrome Extension**, with the ID from step 2.
5. Copy `config.example.json` to `config.json`, put the client ID in it, run `npm run build` again, and press the reload button in
   `chrome://extensions`.

The ID depends on the place of the folder, so moving it needs a new client ID.

## How it works

| File | Does |
|---|---|
| `src/panel.js` | The chat. Holds the sign-ins and carries messages between you, the AI and the engine |
| `src/engine.worker.js` | Runs the project's Python (`agent/planner.py`, `tools/`) inside Chrome, and reaches Google Sheets |
| `src/program.worker.js` | Runs programs written by an AI. It has no sign-ins, and is ended after 15 seconds |
| `engine/desk.py` | Takes a request from start to end |
| `engine/memory.py` | What it remembers, with the rules of `agent/learning.py` |

- Removing entries, replacing more than 25 cells, and building pages ask for a yes first. The page is read again after the yes.
- After a change may have reached Google, nothing is tried again by itself.
- The AI's key never reaches the Python code, and the Google sign-in never reaches the AI.
- Both sign-ins and the memory are kept by Chrome on this computer. Anyone who can use this Chrome profile can use them.

`tests/test_extension.py` covers the engine and runs with the other tests.

## Before it can go in the Chrome Web Store

- Google must verify the app, because it asks to see and change spreadsheets. This needs a home page and a privacy policy.
- A Web Store developer account, a listing with screenshots, and answers about how data is used.
- The Web Store gives the extension a new ID, which needs its own OAuth client ID.
