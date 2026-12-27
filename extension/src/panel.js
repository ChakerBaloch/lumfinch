// The side panel: shows the chat, holds the sign-ins, and carries messages between the person, the AI and the engine.
import { CHOICES, signIn, think } from "./ai.js";
import { USAGE, account, lastAccount, models, signInChatGPT, signOutChatGPT } from "./chatgpt.js";
import { isolate } from "./isolate.js";
import { expire, forgetSheets, tidy } from "./keep.js";
import { chooseSheet, disconnectGoogle, dropToken, googleAccount, googleToken, reconnect, sheetIn } from "./google.js";

const $ = (id) => document.getElementById(id);
const PROGRAM_SECONDS = 15;
const store = chrome.storage.local;
let saved = {}, sheet = null, token = null, engine = null, runner = null;
let plan = null, before = null;     // the ChatGPT account that is signed in, and the one used last
let google = { sheets: [] };       // the sheets the person picked
let busy = null;        // the request in progress: { stop: AbortController, sheet }

const thinking = () => (saved.choice === "chatgpt" ? Boolean(plan) : Boolean(saved.key));     // is there an AI to ask?

async function refresh() {
  [saved, plan, before, google] = await Promise.all([store.get(), account(), lastAccount(), googleAccount()]);
}

// --- Showing things. Only text is ever inserted, never HTML from an AI or a sheet ---

function make(tag, props = {}, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children);
  return e;
}

function paragraphs(text) {
  return String(text).trim().split(/\n{2,}/).map((part) =>
    make("p", {}, ...part.split(/\*\*(.+?)\*\*/g).map((x, i) => (i % 2 ? make("strong", {}, x) : x))));
}

function show(element) {
  $("chat").append(element);
  element.scrollIntoView({ block: "end" });
  return element;
}

const say = (text, kind = "") => show(make("div", { className: `said ${kind}` }, ...paragraphs(text)));
const button = (label, onclick, className = "") => make("button", { type: "button", onclick, className }, label);

function status(text) {
  document.querySelector(".status")?.remove();
  if (text) show(make("div", { className: "status" }, text));
}

function offer(next = []) {
  if (!next.length) return;
  show(make("div", { className: "next" }, ...next.map((n) => {
    const b = button(n.label, () => request(n.request));
    b.title = n.request;
    return b;
  })));
}

// A card that waits for the person. Resolves to null if the request is stopped.
function wait(build) {
  return new Promise((resolve) => {
    const finish = (value) => { stop.removeEventListener("abort", cancel); card.querySelectorAll("button").forEach((b) => { b.disabled = true; }); resolve(value); };
    const cancel = () => finish(null), stop = busy.stop.signal;
    const card = make("div", { className: "card" });
    card.append(...build(finish));
    stop.addEventListener("abort", cancel);
    show(card);
  });
}

const confirmChange = ({ title, lines }) => wait((finish) => [
  make("p", {}, title), make("ul", {}, ...lines.map((x) => make("li", {}, x))),
  make("div", { className: "row" }, button("Go ahead", () => finish(true), "main"), button("Cancel", () => finish(false))),
]);

let answer = null;      // set while a question is open; the message box then answers it
function askPerson(question) {
  say(question);
  mode();
  $("text").focus();
  return new Promise((resolve) => {
    const finish = (value) => { answer = null; busy.stop.signal.removeEventListener("abort", cancel); resolve(value); mode(); };
    const cancel = () => finish("");
    busy.stop.signal.addEventListener("abort", cancel);
    answer = (text) => { say(text, "me"); finish(text); };
    mode();
  });
}

function mode() {       // what the message box can do now
  const ready = thinking() && token && sheet && google.sheets.includes(sheet.id);
  $("send").hidden = Boolean(busy && !answer);
  $("stop").hidden = !busy;
  $("text").disabled = !ready || Boolean(busy && !answer);
  $("send").disabled = $("text").disabled;
  $("new").disabled = Boolean(busy);
  $("plan").hidden = !(saved.choice === "chatgpt" && plan) || !$("settings").hidden;
  $("where").textContent = busy?.sheet.title || sheet?.title || "Lumfinch";
}

// --- Python, in two workers ---

function call(worker, message, seconds) {
  return new Promise((resolve, reject) => {
    const timer = seconds && setTimeout(() => reject(new Error("too long")), seconds * 1000);
    const stop = busy?.stop.signal, end = (f) => (x) => { clearTimeout(timer); stop?.removeEventListener("abort", halt); f(x); };
    const halt = end(() => reject(new DOMException("stopped", "AbortError")));
    stop?.addEventListener("abort", halt);
    worker.onmessage = end(({ data }) => (data.failed ? reject(new Error(data.failed)) : resolve(data)));
    worker.onerror = end((e) => reject(new Error(e.message || "a part of the extension could not start")));
    if (message) worker.postMessage(message);
  });
}

async function start(file) {
  const worker = new Worker(file, { type: "module" });
  try {
    await call(worker);     // says when Python is ready
  } catch (e) {
    worker.terminate();
    throw e;
  }
  return worker;
}

async function startIsolated() {
  const box = await isolate();
  try {
    await call(box, { files: box.files }, 60);
  } catch (e) {
    box.terminate();
    throw e;
  }
  delete box.files;
  return box;
}

async function runProgram(job) {
  runner ??= await startIsolated();
  try {
    return (await call(runner, { page: job.page, code: job.code }, PROGRAM_SECONDS)).out;
  } catch (e) {
    runner.terminate();
    runner = null;
    if (e.name === "AbortError") throw e;
    return { error: "the program took too long or used too much memory" };
  }
}

// --- One request ---

// Google's own question before a change, for example to a shared sheet. The answer goes to Google and never to the AI.
const askForGoogle = ({ message, title, choices }) => wait((finish) => [
  make("p", {}, make("strong", {}, "Google Sheets asks")), ...paragraphs(message.replace(/ {2}\n/g, "\n\n")), make("p", {}, title),
  make("div", { className: "row" }, ...choices.map((c, i) => button(c.label, () => finish(c.value), i ? "" : "main"))),
]);

async function turn(message) {
  let reply = await call(engine, { token, message });
  while (reply.approve) {
    status("");
    if (!busy.allowed) busy.sent = false;       // Google does nothing before the answer
    const choice = await askForGoogle(reply.approve);
    if (busy.stop.signal.aborted) throw new DOMException("stopped", "AbortError");
    busy.sent = busy.allowed = true;
    token = (await googleToken()) ?? token;     // they may have taken a while
    reply = await call(engine, { token, choice });
  }
  return reply;
}

async function work(message) {
  const here = busy.sheet;
  engine ??= await start("engine.worker.js");
  saved = await store.get();
  let reply = await turn({ type: "start", sheet: here.id, gid: here.gid, state: saved.state ?? {}, ...message });
  for (;;) {
    const job = reply.out;
    if (job.do === "done") {
      expire(reply.state, message.study ? here.id : null);
      await store.set({ state: reply.state });
      saved.state = reply.state;
      return job;
    }
    let value = null;
    if (job.do === "status") status(job.text);
    else if (job.do === "model") {
      value = await think({ saved, job, signal: busy.stop.signal });
      busy.usage ||= value.usage;
      busy.signIn ||= value.signIn;
    }
    else if (job.do === "run") value = await runProgram(job);
    else {
      status("");
      value = job.do === "ask" ? await askPerson(job.question) : await confirmChange(job);
    }
    if (busy.stop.signal.aborted) throw new DOMException("stopped", "AbortError");
    if (job.do === "ask" || job.do === "confirm") token = (await googleToken()) ?? token;    // they may have taken a while
    if (job.do === "status" && /change|Building/.test(job.text)) busy.sent = true;
    reply = await turn({ type: "resume", value });
  }
}

async function request(text, study = false) {
  if (busy || !sheet) return;
  busy = { stop: new AbortController(), sheet: { ...sheet } };
  if (!study) say(text, "me");
  mode();
  status("Starting");
  try {
    token = (await googleToken()) ?? token;
    let done = await work(study ? { study } : { text });
    if (done.sign_in) {         // Google's sign-in had expired and nothing was changed yet
      await dropToken();
      token = await googleToken();
      if (token) done = await work(study ? { study } : { text });
    }
    status("");
    say(done.reply, done.problem ? "problem" : "");
    offer(done.next);
    if (done.sign_in && !token) show(make("div", { className: "row" }, againButton()));
    if (done.no_access) show(chooseButtons("Choose this sheet again"));
    if (busy.usage) show(make("div", { className: "row" }, button("Manage usage", () => chrome.tabs.create({ url: USAGE }), "main")));
    if (busy.signIn) {
      await refresh();
      show(make("div", { className: "row" }, chatgptButton()));
    }
  } catch (e) {
    status("");
    engine?.terminate();        // it may be in the middle of something
    engine = null;
    const maybe = busy.sent ? " A change may already have been made, so please look at the page before you ask again." : " Nothing was changed.";
    say((e.name === "AbortError" ? "Stopped." : `Something went wrong inside Lumfinch: ${e.message}.`) + maybe, e.name === "AbortError" ? "" : "problem");
  } finally {
    busy = null;
    mode();
    await locate();
  }
}

// --- Getting started ---

async function connectChatGPT(another = false) {
  await signInChatGPT(another);
  const list = await models();
  if (!list.length) {
    await signOutChatGPT();
    throw new Error("ChatGPT did not say which models your plan can use. Please try again in a few minutes.");
  }
  const { model } = await store.get("model");
  await store.set({ choice: "chatgpt", models: list, model: list.some((m) => m.slug === model) ? model : list[0].slug });
  await refresh();
}

const chatgptButton = () => button("Continue with ChatGPT", (e) => guarded(e.target, () => connectChatGPT()), "chatgpt");

const againButton = () => button("Continue with Google", (e) => guarded(e.target, async () => { token = await reconnect(); }), "main");

function chooseButtons(label) {
  const choose = (another) => (e) => guarded(e.target, async () => {
    try {
      token = await chooseSheet(sheet.id, another);
    } finally {
      await refresh();
    }
  });
  const row = make("div", { className: "row" }, button(label, choose(false), "main"));
  if (google.sheets.length) row.append(button("Use another Google account", choose(true), "quiet"));
  return row;
}

async function guarded(b, action) {
  b.disabled = true;
  try {
    await action();
    leave();
  } catch (e) {
    b.disabled = false;
    toggle(false);
    say(e.message, "problem");
  }
}

function welcome() {
  if (busy) return;
  $("chat").replaceChildren();
  mode();
  const card = make("div", { className: "card" });
  const step = (title, text, ...rest) => card.append(make("h2", {}, title), ...paragraphs(text), ...rest);
  if (!thinking()) {
    const row = make("div", { className: "row" }, chatgptButton());
    if (before) row.append(button("Use another ChatGPT account", (e) => guarded(e.target, () => connectChatGPT(true)), "quiet"));
    step(before ? "Welcome back" : "Use your ChatGPT plan", (before ? `Connect ${before.email || "your ChatGPT account"} again. Lumfinch forgets the sign-in whenever Chrome closes.`
      : "Lumfinch thinks with the ChatGPT plan you already have. A ChatGPT page opens; allow Lumfinch there and you come back here.") +
      "\n\nChatGPT receives what you type and the parts of the sheet needed for it. This can include names and other details in the sheet.", row);
  } else if (saved.choice === "chatgpt" && !saved.planSeen) {
    step("You're using your ChatGPT plan", "What you ask here counts toward your ChatGPT plan. You can see and limit it in ChatGPT's settings.", make("div", { className: "row" },
      button("Got it", async () => { await store.set({ planSeen: true }); saved.planSeen = true; welcome(); }, "main"),
      button("Manage usage", () => chrome.tabs.create({ url: USAGE }))));
  } else if (sheet && !google.sheets.includes(sheet.id)) {
    step(google.sheets.length ? "Use Lumfinch with this sheet" : "Connect this sheet", "Google asks for your permission and then shows this sheet. Pick it there, and you come back here." +
      "\n\nLumfinch can open only the sheets you pick. You do this once for each sheet.", chooseButtons("Choose this sheet"));
  } else if (sheet && !token) {
    step("Continue with Google", "Google wants to check that it is you.", againButton());
  } else if (!sheet) {
    step("Open a Google Sheet", "Go to a tab with a spreadsheet, and I will work with that one.");
  } else {
    const about = saved.state?.memory?.sheets?.[sheet.id];
    if (about) step("What this sheet is for", about, make("div", { className: "row" }, button("Look at it again", () => request("", true))));
    else step("What would you like to do?", "Ask a question, or say what should change. I can also look through the sheet first and suggest where I could help.",
      button("Get to know this sheet", () => request("", true), "main"));
  }
  $("chat").append(card);
}

async function locate() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const now = sheetIn(tab), other = now?.id !== sheet?.id;
  sheet = now;
  mode();
  if (other && !busy) welcome();
}

// --- Settings ---

function settings() {
  const using = saved.choice === "chatgpt" && plan, box = [];
  if (plan) {
    const pick = make("select", { onchange: async () => { await store.set({ model: pick.value }); saved.model = pick.value; } },
      ...(saved.models ?? []).map((m) => make("option", { value: m.slug, selected: m.slug === saved.model }, m.name)));
    box.push(make("p", {}, `ChatGPT: ${plan.email || "connected"}`), make("label", {}, "Model ", pick), make("div", { className: "row" },
      ...(using ? [] : [button("Use ChatGPT", async () => { await store.set({ choice: "chatgpt" }); await refresh(); settings(); }, "main")]),
      button("Manage usage", () => chrome.tabs.create({ url: USAGE })),
      button("Sign out", async () => {
        const ended = await signOutChatGPT();
        await refresh();
        leave();
        if (!ended) say("You are signed out here, but ChatGPT did not confirm it. You can also disconnect Lumfinch in ChatGPT's settings.");
      })));
  } else {
    box.push(make("p", {}, "Use the ChatGPT plan you already have."), chatgptButton());
  }
  $("chatgpt").replaceChildren(...box);
  $("choices").replaceChildren(...CHOICES.map((c) => {
    const b = button(c.name, (e) => guarded(e.target, async () => {
      if (!saved.key) await store.set({ key: await signIn() });
      await store.set({ choice: c.key });
      await refresh();
    }));
    b.setAttribute("aria-pressed", String(Boolean(saved.key) && c.key === saved.choice));
    return b;
  }));
  if (saved.key) $("choices").append(button("Sign out of OpenRouter", async () => {
    await store.remove("key");
    if (saved.choice !== "chatgpt") await store.remove("choice");
    await refresh();
    leave();
  }, "quiet"));
  $("google").textContent = google.sheets.length ? `${google.sheets.length} ${google.sheets.length === 1 ? "sheet" : "sheets"} picked` : "Not connected";
  $("google-out").hidden = !google.sheets.length;
  const memory = saved.state?.memory ?? {}, items = memory.items ?? [], sheets = Object.entries(memory.sheets ?? {});
  const line = (text, small, forget) => make("li", {}, make("span", {}, text, make("small", {}, small)), button("Forget", async () => {
    forget();
    await store.set({ state: saved.state });
    settings();
  }, "quiet"));
  $("memories").replaceChildren(
    ...items.map((m) => line(m.rule, `You said: “${m.words}”${m.place ? " (one sheet only)" : ""}`, () => { memory.items = items.filter((x) => x !== m); })),
    ...sheets.map(([id, about]) => line(about.replaceAll("**", ""), "Worked out from a sheet", () => { delete memory.sheets[id]; })));
  if (!items.length && !sheets.length) $("memories").append(make("li", {}, "Nothing yet. Tell me things like “always use large letters”."));
  for (const b of $("settings").querySelectorAll("button, select")) b.disabled = Boolean(busy);
}

function toggle(open) {
  $("settings").hidden = !open;
  $("chat").hidden = $("ask").hidden = open;
  $("open-settings").textContent = open ? "Close" : "Settings";
  $("open-settings").setAttribute("aria-expanded", String(open));
  if (open) settings();
  mode();
}

const leave = () => { toggle(false); welcome(); };

$("open-settings").onclick = async () => { await refresh(); toggle($("settings").hidden); };
$("forget-all").onclick = async () => {
  if ($("forget-all").dataset.sure !== "yes") {
    $("forget-all").dataset.sure = "yes";
    $("forget-all").textContent = "Press again to forget everything";
    return;
  }
  delete $("forget-all").dataset.sure;
  $("forget-all").textContent = "Forget everything";
  await store.remove("state");
  delete saved.state;
  engine?.terminate();      // it still holds this chat
  engine = null;
  welcome();
  settings();
};
$("google-out").onclick = async () => {
  await Promise.all([disconnectGoogle(), forgetSheets()]);
  token = null;
  engine?.terminate();      // it still holds what it read
  engine = null;
  await refresh();
  leave();
};
$("new").onclick = () => { engine?.terminate(); engine = null; toggle(false); welcome(); };
$("stop").onclick = () => busy?.stop.abort();

$("ask").onsubmit = (e) => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text || $("text").disabled) return;
  $("text").value = "";
  if (answer) answer(text);
  else request(text);
};
$("text").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("ask").requestSubmit(); }
};

chrome.tabs.onActivated.addListener(locate);
chrome.tabs.onUpdated.addListener((_, change) => { if (change.url || change.title) locate(); });

await tidy();
await refresh();
token = await googleToken();
await locate();
welcome();
