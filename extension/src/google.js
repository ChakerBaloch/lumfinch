// The person's own Google sign-in, handled by Chrome. No service account, key file or sharing is needed.
export async function googleToken(interactive) {
  try {
    const got = await chrome.identity.getAuthToken({ interactive });
    return got?.token ?? null;
  } catch (e) {
    if (!interactive) return null;
    console.warn("Google sign-in:", e.message);     // the exact reason, for whoever looks into it
    const why = /not approve|denied|cancel|not granted|revoked/i.test(e.message) ? "It was not allowed on Google's page. You can try again whenever you like."
      : /not signed in|turned off/i.test(e.message) ? "Sign in to Chrome with the Google account that has your sheets, then try again."
      : /could not be loaded|network|connection/i.test(e.message) ? "I could not reach Google. Check your internet connection and try again."
      : "Google is not ready for Lumfinch right now. Please try again a little later.";
    throw new Error(`Google was not connected. ${why}`);
  }
}

export const dropToken = (token) => token && chrome.identity.removeCachedAuthToken({ token });
export const disconnectGoogle = () => chrome.identity.clearAllCachedAuthTokens();

// Which spreadsheet and page a tab shows, or null.
export function sheetIn(tab) {
  const m = /^https:\/\/docs\.google\.com\/spreadsheets\/(?:u\/\d+\/)?d\/([\w-]{20,})/.exec(tab?.url ?? "");
  if (!m) return null;
  const gid = /[?#&]gid=(\d+)/.exec(tab.url.split("#")[1] ? "#" + tab.url.split("#")[1] : tab.url);
  return { id: m[1], gid: gid ? Number(gid[1]) : null, title: (tab.title ?? "").replace(/ [-–] Google .*$/, "") };
}
