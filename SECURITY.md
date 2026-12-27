# Security

Please report a security problem privately, with **Report a vulnerability** under the **Security** tab of this repository. Do not open a
public issue for it. Never include a real key, sign-in or private sheet in a report.

## What protects you in the Chrome extension

- It can open only the sheets you pick, through Google's own server for AI tools.
- Google and ChatGPT sign-ins are held in memory. The Python code never gets the AI's sign-in, and the AI never gets Google's.
- The AI cannot act by itself. It proposes steps from a fixed list, a program that is checked first, or a design that code builds.
- Programs from an AI run in a sandboxed page without network, storage or sign-ins, for 15 seconds at most.
- Formulas that could carry data out of the sheet are refused when they are proposed, and again before anything is sent to Google.
- Text from a sheet or an AI is shown as text, never as a web page.

## What remains

- Text in a sheet can still mislead an AI, for example into a wrong answer or a small wrong change. Removing entries, replacing more than 25
  cells and building pages ask you first. **File > Version history** in Google Sheets undoes a change.
- The AI company you choose receives the parts of the sheet that a request needs.
- An OpenRouter key and what Lumfinch remembers are stored in your Chrome profile, readable by whoever can use it.
- The terminal version is weaker: its agent has an open network and could read its own sign-ins and your Google key. Its limits are in the
  [README](README.md#privacy-and-security).
