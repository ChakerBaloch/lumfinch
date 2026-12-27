# Text for the Chrome Web Store

Blanks are written `[LIKE THIS]`. Labels in the dashboard may differ a little.

## Store page

**Name:** Lumfinch for Google Sheets

**Summary:** Ask in plain words. Lumfinch answers questions about your Google Sheet, makes changes and checks them.

**Category:** Workflow & Planning

**Language:** English

**Detailed description:**

> Lumfinch is a panel beside your Google Sheet. Say what you want in plain words. It answers questions about the sheet and makes changes for you.
>
> WHAT YOU CAN ASK
> • "Who has not confirmed yet?"
> • "Remove Ben from the schedule"
> • "Make a page that sums this up"
>
> YOU STAY IN CHARGE
> • Lumfinch asks before it removes entries, replaces many cells or builds a page.
> • After a change it reads the page again and tells you whether it came out as planned.
> • You can undo any change with File > Version history in Google Sheets.
>
> WHAT YOU NEED
> • A Google account with a Google Sheet. Excel files must first be saved as Google Sheets.
> • A ChatGPT account whose plan can be used in other apps. What you ask counts toward your plan. You can instead use GPT, Claude or Gemini with paid credit from OpenRouter.
>
> YOUR DATA
> • The AI you choose receives what you type and the parts of the sheet needed for it. This can include names and other details in the sheet.
> • Google's permission covers all your spreadsheets. Lumfinch opens only the one in front of you, and only when you ask for something.
> • Lumfinch has no server, no ads and no tracking.
>
> AI can make mistakes. Check important results.
>
> Lumfinch is an independent, open-source project. It is not made or endorsed by Google, OpenAI, Anthropic or OpenRouter.

Say "open-source" only once the repository is public.

**Website:** `https://[DOMAIN]/` · **Support:** `[CONTACT EMAIL]`

**Images:** `images/icon-128.png`, `images/screenshot-1.png` to `screenshot-3.png`, `images/promo-440x280.png`. The screenshots show the real
panel. The sheet and the people in it are invented, and the AI's words were written for the picture.

## Privacy practices

**Single purpose:** Lumfinch lets a person ask questions about the Google Sheet they have open, and change it, in plain words.

| Permission | Reason |
|---|---|
| `sidePanel` | Lumfinch is a panel beside the sheet. This is its whole interface. |
| `storage` | Keeps the person's settings, sign-ins and what they asked Lumfinch to remember, in their own Chrome. |
| `identity` (all sheets) | Signs the person in to Google, so that Lumfinch can read and change the spreadsheet in front of them when they ask. Also used for the optional OpenRouter sign-in. |
| `identity` (picked sheets) | Signs the person in to Google, so that Lumfinch can read and change the spreadsheets they picked. Also used for the optional OpenRouter sign-in. |
| `declarativeNetRequestWithHostAccess` | Used only during the ChatGPT sign-in. OpenAI returns the person to an address on their own computer (127.0.0.1). One temporary rule sends that single address to a page inside the extension, and is removed when the sign-in ends. |
| `https://docs.google.com/spreadsheets/*` | Reads the address and title of the open spreadsheet, so that Lumfinch works on the right one. It adds nothing to the page and does not read the page. |
| `https://auth.openai.com/*` | Signs the person in to ChatGPT and out again. |
| `https://api.openai.com/*` | Sends the person's request to ChatGPT under their own plan. |
| `http://127.0.0.1/*` | Receives the answer of the ChatGPT sign-in, as described above. Nothing else on the computer is contacted. |

**Remote code:** Do not answer this until point 1 in [`README.md`](README.md) is settled. All of Lumfinch's own code, with Python for the browser,
is in the package. But the AI can write a small program that Lumfinch then runs, and this must be told to the reviewers.

**Data that is handled:**

| Kind | Tick | Why |
|---|---|---|
| Personally identifiable information | Yes | The email address of the ChatGPT account; names and other details in a sheet |
| Authentication information | Yes | Sign-ins for Google, ChatGPT and OpenRouter |
| Website content | Yes | The contents of the sheet, and what the person types |
| Health, financial, personal communications, location | Your decision | Not asked for, but a sheet can contain them. Ticking them is the careful choice |
| Web history, user activity | No | Not collected |

**Statements to certify:** data is not sold; it is not used for anything outside the single purpose; it is not used for credit or lending. All three
match the code.

**Privacy policy:** `https://[DOMAIN]/privacy.html`

**Note for the reviewers:** `[A TEST ACCOUNT, OR HOW TO TRY IT]`. Lumfinch needs a Google Sheet and a ChatGPT account.

## Google's review of the sign-in

**App name:** Lumfinch · **Support email:** `[CONTACT EMAIL]` · **Domain:** `[DOMAIN]`

**Reason, all sheets** (`https://www.googleapis.com/auth/spreadsheets`):

> Lumfinch is a panel beside Google Sheets. The user opens any of their spreadsheets and asks, in plain words, a question or for a change. Lumfinch reads that spreadsheet, answers, and writes the change the user asked for. Read-only access is not enough, because it edits cells, rows and pages. It opens only the spreadsheet in the active tab, and only when the user makes a request.

Google may ask why `drive.file` is not enough. An honest answer: people would have to pick each spreadsheet in a second window, although they
already have it open. Google may not accept this.

**Reason, picked sheets** (`https://www.googleapis.com/auth/drive.file`):

> Lumfinch reads and changes only the spreadsheets that the user picks for it.

**Video, for all sheets:** show the Google permission page with the app's name, then a question about a sheet, then a change with its "Go ahead". Use a
sheet with invented data.
