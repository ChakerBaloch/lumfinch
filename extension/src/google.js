// The person's own Google sign-in, for the sheets they pick and no others (the permission "drive.file").
// Google shows its permission page and its file picker in one go: https://developers.google.com/workspace/drive/picker/guides/desktop-mobile-picker
//
// The token lasts an hour and is held in memory only. A new one is fetched without a page while the person is signed in to Google.
// On disk: which sheets were picked, and the email address, so that Google does not have to ask which account.
import { GOOGLE_CLIENT } from "./client.js";

const SCOPE = "https://www.googleapis.com/auth/drive.file";
const local = chrome.storage.local, memory = chrome.storage.session;

export const googleAccount = async () => (await local.get("google")).google ?? { sheets: [], email: "" };

async function visit(more, interactive) {
  const state = crypto.randomUUID();
  const back = await chrome.identity.launchWebAuthFlow({ interactive, url: "https://accounts.google.com/o/oauth2/v2/auth?" + new URLSearchParams({
    client_id: GOOGLE_CLIENT, redirect_uri: chrome.identity.getRedirectURL("google"), response_type: "token", scope: SCOPE, state, ...more,
  }) });
  const { search, hash } = new URL(back), said = new URLSearchParams([...new URLSearchParams(search), ...new URLSearchParams(hash.slice(1))]);
  if (said.get("state") !== state) throw new Error("the answer belongs to another sign-in");
  if (said.get("error")) throw new Error(said.get("error"));
  const token = said.get("access_token");
  if (!token) throw new Error("no token");
  await memory.set({ google: { token, until: Date.now() + (Number(said.get("expires_in")) || 3600) * 1000 } });
  return { token, picked: (said.get("picked_file_ids") ?? "").split(",").filter(Boolean) };
}

const hint = ({ email }) => (email ? { login_hint: email } : {});

function explain(e) {
  console.warn("Google sign-in:", e.message);     // the exact reason, for whoever looks into it
  const why = /not approve|denied|cancel|closed/i.test(e.message) ? "It was not allowed on Google's page. You can try again whenever you like."
    : /could not be loaded|network|connection/i.test(e.message) ? "I could not reach Google. Check your internet connection and try again."
    : "Google is not ready for Lumfinch right now. Please try again a little later.";
  return new Error(`Google was not connected. ${why}`);
}

// A token that still works, without showing anything; null if Google wants to see the person.
export async function googleToken() {
  const { google } = await memory.get("google"), known = await googleAccount();
  if (google?.until > Date.now() + 60000) return google.token;
  if (!known.sheets.length) return null;
  try {
    return (await visit({ prompt: "none", ...hint(known) }, false)).token;
  } catch {
    return null;
  }
}

export async function reconnect() {
  try {
    return (await visit(hint(await googleAccount()), true)).token;
  } catch (e) {
    throw explain(e);
  }
}

// Google's permission page, then its picker, showing only the sheet that is open.
export async function chooseSheet(id, another = false) {
  const known = await googleAccount();
  let got;
  try {
    if (!GOOGLE_CLIENT) throw new Error("this build has no client ID");
    got = await visit({ prompt: another ? "select_account consent" : "consent", trigger_onepick: "true", file_ids: id,
      mimetypes: "application/vnd.google-apps.spreadsheet", ...(another ? {} : hint(known)) }, true);
  } catch (e) {
    throw explain(e);
  }
  const email = await fetch("https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)", { headers: { Authorization: `Bearer ${got.token}` } })
    .then((r) => (r.ok ? r.json() : {})).then((x) => x.user?.emailAddress ?? "").catch(() => "");
  const before = known.email === email ? known.sheets : [];       // another account cannot open the sheets of the last one
  await local.set({ google: { email, sheets: [...new Set([...before, ...got.picked])] } });
  if (!got.picked.includes(id)) throw new Error("This sheet was not chosen. Try again and pick it in Google's window. If it is not there, use another Google account.");
  return got.token;
}

export const dropToken = () => memory.remove("google");
export const disconnectGoogle = () => Promise.all([memory.remove("google"), local.remove("google")]);

// Which spreadsheet and page a tab shows, or null.
export function sheetIn(tab) {
  const m = /^https:\/\/docs\.google\.com\/spreadsheets\/(?:u\/\d+\/)?d\/([\w-]{20,})/.exec(tab?.url ?? "");
  if (!m) return null;
  const gid = /[?#&]gid=(\d+)/.exec(tab.url.split("#")[1] ? "#" + tab.url.split("#")[1] : tab.url);
  return { id: m[1], gid: gid ? Number(gid[1]) : null, title: (tab.title ?? "").replace(/ [-–] Google .*$/, "") };
}
