// The AI that does the thinking: the person's own ChatGPT plan (chatgpt.js), or another AI paid through OpenRouter.
// Anthropic and Google do not offer their plans to other apps, so Claude and Gemini are only there through OpenRouter.
import { askChatGPT } from "./chatgpt.js";

const ROUTER = "https://openrouter.ai";
const SPEND_LIMIT = 10;     // dollars, suggested on OpenRouter's page; the person can change it there

export const CHOICES = [
  { key: "gpt", name: "GPT", company: "OpenAI", model: "~openai/gpt-terra-latest" },
  { key: "claude", name: "Claude", company: "Anthropic", model: "~anthropic/claude-sonnet-latest" },
  { key: "gemini", name: "Gemini", company: "Google", model: "~google/gemini-flash-latest" },
];

const base64url = (bytes) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

export async function signIn() {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = base64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
  const url = `${ROUTER}/auth?` + new URLSearchParams({
    callback_url: chrome.identity.getRedirectURL("openrouter"), code_challenge: challenge, code_challenge_method: "S256",
    key_label: "Lumfinch for Chrome", limit: SPEND_LIMIT,
  });
  const back = await chrome.identity.launchWebAuthFlow({ url, interactive: true });
  const code = back && new URL(back).searchParams.get("code");
  if (!code) throw new Error("The sign-in was not finished.");
  const r = await fetch(`${ROUTER}/api/v1/auth/keys`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, code_verifier: verifier, code_challenge_method: "S256" }),
  });
  const key = r.ok && (await r.json()).key;
  if (!key) throw new Error("OpenRouter did not accept the sign-in. Please try again.");
  return key;
}

const TROUBLE = {
  401: "Your AI sign-in is no longer valid. Open Settings and sign in again.",
  402: "Your OpenRouter credit has run out. Add credit at openrouter.ai, or choose a cheaper AI in Settings.",
  403: "The AI company refused this request. Try another AI in Settings.",
  429: "The AI is busy right now. Please try again in a minute.",
};

// One call. Returns { result } or { error }, where the error is a sentence for the person.
export async function think({ saved, job, signal }) {
  let again = "";
  for (let n = 0; n < 2; n++) {
    const prompt = job.prompt + again;
    const out = saved.choice === "chatgpt" ? await askChatGPT({ model: saved.model, job, prompt, signal }) : await askRouter({ saved, job, prompt, signal });
    if (out.error) return out;
    try {
      const result = JSON.parse(out.text.replace(/^\s*```(?:json)?\s*|\s*```\s*$/g, ""));
      if (job.schema.required.every((k) => k in result)) return { result };
    } catch { /* asked once more below */ }
    again = "\n\nYour last answer was not complete JSON. Answer again, shorter, following the schema exactly.";
  }
  return { error: "The AI gave an answer I could not read. Please try again, or choose another AI in Settings." };
}

async function askRouter({ saved, job, prompt, signal }) {
  const ai = CHOICES.find((c) => c.key === saved.choice) ?? CHOICES[0];
  let r, body;
  try {
    r = await fetch(`${ROUTER}/api/v1/chat/completions`, {
      method: "POST", signal,
      headers: { Authorization: `Bearer ${saved.key}`, "Content-Type": "application/json", "X-Title": "Lumfinch" },
      body: JSON.stringify({
        model: ai.model,
        max_tokens: job.stage === "design" ? 32000 : 12000,
        messages: [
          { role: "system", content: [{ type: "text", text: job.instructions, cache_control: { type: "ephemeral" } }] },
          { role: "user", content: prompt },
        ],
        response_format: { type: "json_schema", json_schema: { name: job.stage, strict: true, schema: job.schema } },
        provider: { require_parameters: true, data_collection: "deny" },     // only companies that do not keep it for training
      }),
    });
    body = await r.json();
  } catch (e) {
    if (signal?.aborted) throw e;
    return { error: "I could not reach the AI. Check your internet connection and try again." };
  }
  const code = r.ok ? body.error?.code : r.status;
  if (code) return { error: TROUBLE[code] ?? `The AI could not answer: ${body.error?.message ?? code}` };
  return { text: body.choices?.[0]?.message?.content ?? "" };
}
