// The person's own Google sign-in, handled by Chrome. No service account, key file or sharing is needed.
export async function googleToken(interactive) {
  try {
    const got = await chrome.identity.getAuthToken({ interactive });
    return got?.token ?? null;
  } catch (e) {
    if (!interactive) return null;
    if (/client.?id|bad client/i.test(e.message)) throw new Error("This build has no working Google client ID yet. See extension/README.md.");
    throw new Error("Google was not connected. " + (/not approve|denied|cancel/i.test(e.message) ? "You can try again whenever you like." : e.message));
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
