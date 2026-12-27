// What was worked out from a sheet is not kept for long. Google's terms for AI tools allow 30 days, and nothing after disconnecting:
// https://workspace.google.com/terms/ai-tools/ What the person said about themselves is theirs, and stays until they erase it.
const DAYS = 29;

const plansOf = (state) => { try { return JSON.parse(state.plans ?? "{}"); } catch { return {}; } };

// Removes old notes and plans from `state`. `fresh` is a sheet whose note was just written. Returns whether anything changed.
export function expire(state, fresh = null, now = Date.now()) {
  const before = JSON.stringify(state), old = state.dates ?? {}, dates = {}, plans = plansOf(state), notes = state.memory?.sheets ?? {};
  for (const [kind, all] of [["note", notes], ["plan", plans]])
    for (const key of Object.keys(all)) {
      const id = `${kind} ${key}`, at = (kind === "note" && key === fresh ? null : old[id]) ?? now;
      if (now - at > DAYS * 86400000) delete all[key];
      else dates[id] = at;
    }
  state.dates = dates;
  if (state.plans) state.plans = JSON.stringify(plans);
  return JSON.stringify(state) !== before;
}

export async function tidy() {
  const { state } = await chrome.storage.local.get("state");
  if (state && expire(state)) await chrome.storage.local.set({ state });
}

export async function forgetSheets() {
  const { state } = await chrome.storage.local.get("state");
  if (!state) return;
  delete state.plans;
  delete state.dates;
  if (state.memory) state.memory.sheets = {};
  await chrome.storage.local.set({ state });
}
