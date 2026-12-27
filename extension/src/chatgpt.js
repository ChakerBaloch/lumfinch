// Uses the person's own ChatGPT plan, through OpenAI's "Sign in with ChatGPT" for open-source apps:
// https://developers.openai.com/siwc/token-sharing-open-source
//
// OpenAI sends the browser back to an address on this computer (127.0.0.1). An extension cannot listen there, so Chrome is told to
// open callback.html instead, before anything is sent to that address.
//
// OpenAI asks apps to keep tokens out of browser storage. They are held in chrome.storage.session, which is memory only and is
// emptied when Chrome closes. What stays on disk is no secret: the ID of this installation, the client ID, and the email address.
const ISSUER = "https://auth.openai.com", AUTH = `${ISSUER}/api/accounts`, API = "https://api.openai.com/v1";
const PLAN = "chatgpt.tokens.use.direct";
const SCOPE = `openid profile email offline_access resource.invoke ${PLAN}`;
const RULE = 1, MINUTES = 10;
export const USAGE = "https://chatgpt.com/settings/usage";

const local = chrome.storage.local, memory = chrome.storage.session;
const base64url = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const bytes = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const random = () => base64url(crypto.getRandomValues(new Uint8Array(32)));
const reach = (...a) => fetch(...a).catch(() => { throw new Error("I could not reach ChatGPT. Check your internet connection and try again."); });
const form = (url, fields) => reach(url, { method: "POST", body: new URLSearchParams(fields) });

export const account = async () => (await memory.get("chatgpt")).chatgpt ?? null;      // signed in now, or null
export const lastAccount = async () => (await local.get("chatgptClient")).chatgptClient ?? null;     // used before on this computer

// --- Signing in ---

async function hostId() {
  let { chatgptHost } = await local.get("chatgptHost");
  if (!chatgptHost) await local.set({ chatgptHost: (chatgptHost = `urn:uuid:${crypto.randomUUID()}`) });
  return chatgptHost;
}

// Opens OpenAI's page in a tab and resolves to what it sends back.
async function visit(url, port, state) {
  const [before] = await chrome.tabs.query({ active: true, currentWindow: true });
  await chrome.declarativeNetRequest.updateSessionRules({
    removeRuleIds: [RULE],
    addRules: [{
      id: RULE,
      condition: { regexFilter: `^http://127\\.0\\.0\\.1:${port}/auth/callback\\?(.*)$`, resourceTypes: ["main_frame"] },
      action: { type: "redirect", redirect: { regexSubstitution: `${chrome.runtime.getURL("callback.html")}?\\1` } },
    }],
  });
  let tab, finish;
  const answer = new Promise((resolve, reject) => { finish = { resolve, reject }; });
  const heard = (message, sender) => {
    if (message?.type !== "chatgpt-callback" || sender.id !== chrome.runtime.id) return;
    const back = new URLSearchParams(message.query);
    if (back.get("state") === state) finish.resolve(back);      // anything else did not come from this sign-in
  };
  const closed = (id) => { if (id === tab?.id) finish.reject(new Error("The ChatGPT page was closed before you finished.")); };
  const timer = setTimeout(() => finish.reject(new Error("That took too long. Please try again.")), MINUTES * 60000);
  chrome.runtime.onMessage.addListener(heard);
  chrome.tabs.onRemoved.addListener(closed);
  try {
    tab = await chrome.tabs.create({ url });
    return await answer;
  } finally {
    clearTimeout(timer);
    chrome.runtime.onMessage.removeListener(heard);
    chrome.tabs.onRemoved.removeListener(closed);
    await chrome.declarativeNetRequest.updateSessionRules({ removeRuleIds: [RULE] });
    if (before) await chrome.tabs.update(before.id, { active: true }).catch(() => {});
    if (tab) await chrome.tabs.remove(tab.id).catch(() => {});
  }
}

async function verified(token, client, nonce) {
  const [head, body, signature] = token.split(".");
  const read = (part) => JSON.parse(new TextDecoder().decode(bytes(part)));
  const { alg, kid } = read(head), claims = read(body);
  const { keys } = await (await reach(`${ISSUER}/.well-known/jwks.json`)).json();
  const jwk = keys.find((k) => k.kid === kid && k.kty === "RSA");
  const rsa = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
  const good = alg === "RS256" && jwk && await crypto.subtle.verify(rsa,
    await crypto.subtle.importKey("jwk", { kty: jwk.kty, n: jwk.n, e: jwk.e }, rsa, false, ["verify"]),
    bytes(signature), new TextEncoder().encode(`${head}.${body}`));
  if (!good || claims.iss !== ISSUER || ![claims.aud].flat().includes(client) || claims.nonce !== nonce || !claims.sub || !(claims.exp > Date.now() / 1000 - 60))
    throw new Error("ChatGPT's answer could not be verified, so you were not signed in. Please try again.");
  return claims;
}

const session = (t) => ({ access: t.access_token, refresh: t.refresh_token, until: Date.now() + (t.expires_in ?? 3600) * 1000 });

export async function signInChatGPT(another = false) {
  const known = another ? null : await lastAccount();
  const state = random(), nonce = random(), verifier = random();
  const port = 49152 + (crypto.getRandomValues(new Uint16Array(1))[0] % 16000), redirect = `http://127.0.0.1:${port}/auth/callback`;
  const back = await visit(`${AUTH}/authorize?` + new URLSearchParams({
    ...(known ? { client_id: known.client, login_hint: known.email } : { client_id: "dynamic_agent_client", agent_name_hint: "Lumfinch" }),
    ext_agent_host_id: await hostId(), response_type: "code", redirect_uri: redirect, scope: SCOPE, resource: API, state, nonce,
    code_challenge_method: "S256", code_challenge: base64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))),
  }), port, state);

  if (back.get("error") === "access_denied") throw new Error("ChatGPT was not connected, because it was not allowed there. You can try again whenever you like.");
  if (back.get("error")) throw new Error(`ChatGPT could not sign you in (${back.get("error")}). Try “Use another ChatGPT account”.`);
  const client = back.get("client_id") ?? known?.client;
  if (!client || client === "dynamic_agent_client" || (known && client !== known.client) || (back.get("iss") ?? ISSUER) !== ISSUER)
    throw new Error("ChatGPT did not finish the sign-in. Please try again.");
  const r = await form(`${AUTH}/oauth/token`, {
    grant_type: "authorization_code", client_id: client, code: back.get("code") ?? "", code_verifier: verifier, redirect_uri: redirect, resource: API,
  });
  const tokens = await r.json().catch(() => ({}));
  if (!r.ok || !tokens.access_token || !tokens.id_token) throw new Error("ChatGPT did not accept the sign-in. Please try again.");
  const claims = await verified(tokens.id_token, client, nonce);
  if (known && claims.sub !== known.sub) throw new Error("That is a different ChatGPT account. Choose “Use another ChatGPT account” to switch.");
  await local.set({ chatgptClient: { client, sub: claims.sub, email: claims.email ?? "" } });
  if (!(tokens.scope ?? "").split(" ").includes(PLAN))
    throw new Error("You are signed in, but ChatGPT did not allow Lumfinch to use your plan. Try again and allow it there.");
  await memory.set({ chatgpt: { ...session(tokens), client, email: claims.email ?? "" } });
  return !known;
}

export async function signOutChatGPT() {
  const now = await account();
  await memory.remove("chatgpt");
  if (!now?.refresh) return true;
  try {
    return (await form(`${AUTH}/oauth/revoke`, { token: now.refresh, token_type_hint: "refresh_token", client_id: now.client })).ok;
  } catch {
    return false;
  }
}

// A token that still works. Each renewal replaces the last one, so two windows must not renew at once.
async function access(refused = null) {
  return navigator.locks.request("chatgpt", async () => {
    const now = await account();
    if (!now) return null;
    if (now.until > Date.now() + 60000 && now.access !== refused) return now.access;
    const r = await form(`${AUTH}/oauth/token`, { grant_type: "refresh_token", client_id: now.client, refresh_token: now.refresh, resource: API });
    const fresh = await r.json().catch(() => ({}));
    if (r.ok && fresh.access_token) {
      const next = { ...now, ...session(fresh), refresh: fresh.refresh_token ?? now.refresh };
      await memory.set({ chatgpt: next });
      return next.access;
    }
    if (r.status < 500 && r.status !== 429) {       // signed out, or disconnected in ChatGPT's settings
      await memory.remove("chatgpt");
      return null;
    }
    throw new Error("busy");
  });
}

// --- Using it ---

const LIMIT = "You have reached a usage limit. It may be your ChatGPT plan's limit, or the one set for Lumfinch.";
const PROBLEMS = {
  subscription_sharing_usage_limit_exceeded: LIMIT,
  subscription_sharing_user_not_eligible: "This ChatGPT account or workspace cannot be used in other apps. Try another ChatGPT account.",
  subscription_sharing_usage_unavailable: "ChatGPT could not check your usage right now. Please try again in a few minutes.",
  subscription_sharing_user_unavailable: "ChatGPT is not available for your account right now. Please try again in a few minutes.",
};
const AGAIN = "Your ChatGPT sign-in has ended. Choose Continue with ChatGPT to connect again.";

const trouble = (status, error, detail) => ({
  error: PROBLEMS[error?.code] ?? (status === 401 ? AGAIN : status === 429 ? LIMIT : status === 503 ? "ChatGPT is not available right now. Please try again in a few minutes." :
    `ChatGPT could not answer: ${error?.message ?? (typeof detail === "string" ? detail : `error ${status}`)}`),
  usage: error?.code === "subscription_sharing_usage_limit_exceeded" || (status === 429 && !error?.code),
  signIn: status === 401,
});

export async function models() {
  try {
    const token = await access();
    const r = token && await fetch(`${API}/models`, { headers: { Authorization: `Bearer ${token}` } });
    return r?.ok ? ((await r.json()).models ?? []).filter((m) => m.visibility === "list").map((m) => ({ slug: m.slug, name: m.display_name ?? m.slug })) : [];
  } catch {
    return [];
  }
}

async function* events(body) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  for (let rest = ""; ;) {
    const { value, done } = await reader.read();
    const parts = (rest += (value ?? "").replace(/\r/g, "")).split("\n\n");
    rest = done ? "" : parts.pop();
    for (const part of parts) {
      const data = part.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trimStart()).join("\n");
      if (data && data !== "[DONE]") yield JSON.parse(data);
    }
    if (done) return;
  }
}

// One call. Returns { text }, or { error } with a sentence for the person.
export async function askChatGPT({ model, job, prompt, signal }) {
  let effort = { reasoning: { effort: job.stage === "design" || job.stage === "program" ? "medium" : "low" } }, refused = null;
  try {
    for (let n = 0; n < 3; n++) {
      const token = await access(refused);
      if (!token) return { error: AGAIN, signIn: true };
      const r = await fetch(`${API}/responses`, {
        method: "POST", signal, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          model, ...effort, store: false, stream: true, instructions: job.instructions, input: [{ role: "user", content: prompt }],
          text: { format: { type: "json_schema", name: job.stage, strict: true, schema: job.schema } },
        }),
      });
      if (!r.ok) {
        const { error, detail } = await r.json().catch(() => ({}));
        if (r.status === 401 && !refused) refused = token;      // renew it once
        else if (r.status === 400 && /^reasoning/.test(error?.param ?? "") && effort.reasoning) effort = {};
        else return trouble(r.status, error, detail);
        continue;
      }
      let text = "";
      for await (const e of events(r.body)) {
        if (e.type === "response.output_text.delta") text += e.delta;
        else if (e.type === "response.completed") return { text };
        else if (e.type === "response.failed") return trouble(0, e.response?.error);
        else if (e.type === "error") return trouble(0, e.error ?? e);
        else if (e.type === "response.incomplete") return { error: "ChatGPT stopped before its answer was complete. Please try again, or ask for something smaller." };
      }
      return { error: "The connection to ChatGPT broke off. Please try again." };
    }
    return { error: "ChatGPT could not answer. Please try again." };
  } catch (e) {
    if (signal?.aborted) throw e;
    return { error: "I could not reach ChatGPT. Check your internet connection and try again." };
  }
}
