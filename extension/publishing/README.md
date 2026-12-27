# Publishing Lumfinch in the Chrome Web Store

Rules and prices were checked on 26 December 2026. **Nothing here has been submitted, published or paid for.**

| In this folder | What it is |
|---|---|
| [`listing.md`](listing.md) | Text for the store page, reasons for each permission, answers about data |
| [`site/`](site/) | Home page and privacy policy, ready to put on a website |
| [`images/`](images/) | Store icon, three screenshots, small promotional image |
| `npm run package` | Makes the file to upload, `lumfinch-<version>.zip`, in `extension/` |

## Cost

| | |
|---|---|
| Chrome Web Store account | US$5, once |
| Domain name | About US$10 to 11 a year for a .com sold at cost; other sellers and endings differ |
| Website for two pages | Free plans are enough |
| Google's check of the app | No fee is mentioned in Google's guides. Lumfinch asks only for a permission that Google calls non-sensitive |
| Use of AI | Each person uses their own ChatGPT plan or OpenRouter credit |

## Must be settled first

1. **Programs written by the AI.** For some requests the AI writes a small Python program, and Lumfinch runs it inside the extension.
   The store [does not allow](https://developer.chrome.com/docs/webstore/program-policies/mv3-requirements) "building an interpreter to run
   complex commands fetched from a remote source". It makes an exception for code in an isolated, sandboxed page. Today the program runs in
   a worker of the extension, which is not such a page, so **a rejection is likely**. Move it to a sandboxed page, or leave this ability out
   of the store version. Even in a sandboxed page, the reviewer must be able to tell what the extension does.
2. **The repository is private.** OpenAI documents ChatGPT plan use for
   [open-source and locally hosted apps](https://developers.openai.com/siwc/token-sharing-open-source). Making the repository public is the
   clear way to fit that. For anything else, ask OpenAI through its
   [form](https://openai.com/form/sign-in-with-chatgpt-interest/). It is a preview, so its rules can change.
3. **Picking sheets with real Google.** This has been tested only with an imitation of Google. It must work with a real account first.
4. **The ChatGPT logo.** OpenAI wants its approved logo on **Continue with ChatGPT**. The button has the right words but no logo yet. The
   one-time note about plan use, the "Using ChatGPT plan" label and the **Manage usage** link are there.

## Keeping one extension ID

Google sends people back to an address that contains the extension ID. The present ID, `knmiolillcfndcnjinogljjgdaanbbpm`, comes from the place of the
folder on one computer, so the store will give a different one. It is given at the first upload and then stays the same for every update.

1. Upload the package as a draft. Do not submit it.
2. In the dashboard, open **Package > View public key**. Copy the text between the BEGIN and END lines, as one line.
3. Put it in `src/manifest.json` as `"key": "..."`. It is public, not a secret. From then on the unpacked copy has the store's ID too.
4. In the Google Cloud project, open the client of the type **Web application** and add the redirect URI
   `https://<store ID>.chromiumapp.org/google`. The client ID stays the same.
5. Build, reload, and check that the ID in `chrome://extensions` is the store's. Then try both sign-ins again.
6. Raise the version in `package.json`, run `npm run package`, and upload that.

`npm run package` leaves the `key` out, because developers report that the store refuses it in a first upload. The ChatGPT and OpenRouter
sign-ins do not depend on the ID.

## Order of work

1. Settle the points above.
2. Buy a domain. Google wants the home page on [a domain you own and have verified](https://support.google.com/cloud/answer/13807376). A free
   `github.io` address is [reported to be refused](https://discuss.google.dev/t/google-oauth-domain-not-found-for-verified-github-pages-domain/404025).
3. Fill in the blanks, which are written `[LIKE THIS]`, and put `site/` online. Check that the site opens without signing in.
4. Verify the domain in Google Search Console, with an account that owns the Google Cloud project.
5. Open the store account and pay the fee. Use an email address you will keep; it cannot be changed later.
6. Upload the draft and follow "Keeping one extension ID".
7. In Google Cloud, fill in **Branding**, remove the old permission for all spreadsheets under **Data Access**, set the app to
   **In production**, and choose **Verify Branding**. Google says this usually takes minutes, or 2 to 3 business days if a person has to look.
   Google asks for proof that you own the domains used by the app. It is not clear from its guides how it treats `chromiumapp.org`, which
   belongs to Chrome extensions, so watch for a question about that.
8. Fill in the store page from `listing.md` and submit. Most reviews take a few days, some a few weeks. New developers and sensitive
   permissions get a closer look.

Before the repository becomes public, check its whole history for keys, and for names or sheets that should not be seen.
