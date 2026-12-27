// The side panel: shows the chat, holds the sign-ins, and carries messages between the person, the AI and the engine.
import { CHOICES, signIn, think } from "./ai.js";
import { disconnectGoogle, dropToken, googleToken, sheetIn } from "./google.js";

const $ = (id) => document.getElementById(id);
const PROGRAM_SECONDS = 15;
const store = chrome.storage.local;
let saved = {}, sheet = null, token = null, engine = null, runner = null;
let busy = null;        // the request in progress: { stop: AbortController, sheet }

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
  const ready = saved.key && token && sheet;
  $("send").hidden = Boolean(busy && !answer);
  $("stop").hidden = !busy;
  $("text").disabled = !ready || Boolean(busy && !answer);
  $("send").disabled = $("text").disabled;
  $("new").disabled = Boolean(busy);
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

async function runProgram(job) {
  runner ??= await start("program.worker.js");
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

async function work(message) {
  const here = busy.sheet;
  engine ??= await start("engine.worker.js");
  saved = await store.get();
  let reply = await call(engine, { token, message: { type: "start", sheet: here.id, gid: here.gid, state: saved.state ?? {}, ...message } });
  for (;;) {
    const job = reply.out;
    if (job.do === "done") {
      await store.set({ state: reply.state });
      saved.state = reply.state;
      return job;
    }
    let value = null;
    if (job.do === "status") status(job.text);
    else if (job.do === "model") value = await think({ key: saved.key, choice: saved.choice, job, signal: busy.stop.signal });
    else if (job.do === "run") value = await runProgram(job);
    else {
      status("");
      value = job.do === "ask" ? await askPerson(job.question) : await confirmChange(job);
    }
    if (busy.stop.signal.aborted) throw new DOMException("stopped", "AbortError");
    if (job.do === "ask" || job.do === "confirm") token = (await googleToken(false)) ?? token;    // they may have taken a while
    if (job.do === "status" && /change|Building/.test(job.text)) busy.sent = true;
    reply = await call(engine, { token, message: { type: "resume", value } });
  }
}

async function request(text, study = false) {
  if (busy || !sheet) return;
  busy = { stop: new AbortController(), sheet: { ...sheet } };
  if (!study) say(text, "me");
  mode();
  status("Starting");
  try {
    token = (await googleToken(false)) ?? token;
    let done = await work(study ? { study } : { text });
    if (done.sign_in) {         // Google's sign-in had expired and nothing was changed yet
      await dropToken(token);
      token = await googleToken(false);
      if (token) done = await work(study ? { study } : { text });
    }
    status("");
    say(done.reply, done.problem ? "problem" : "");
    offer(done.next);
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

async function guarded(b, action) {
  b.disabled = true;
  try {
    await action();
    welcome();
  } catch (e) {
    b.disabled = false;
    say(e.message, "problem");
  }
}

function welcome() {
  if (busy) return;
  $("chat").replaceChildren();
  mode();
  const card = make("div", { className: "card" });
  const step = (title, text, ...rest) => card.append(make("h2", {}, title), ...paragraphs(text), ...rest);
  if (!saved.key) {
    const choices = make("div", { className: "row" }, ...CHOICES.map((c) => button(c.name, (e) => guarded(e.target, async () => {
      const key = await signIn();
      await store.set({ key, choice: c.key });
      saved = await store.get();
    }), "main")));
    step("Which AI should do the thinking?", "You sign in on OpenRouter, a service that offers all three. You pay for what you use from your own credit there, and you can switch later.\n\n" +
      "The AI you choose, and OpenRouter, receive what you type and the parts of the sheet needed for it. This can include names and other details in the sheet.", choices);
  } else if (!token) {
    step("Connect Google Sheets", "Google will ask you to let Lumfinch see and change your spreadsheets. It opens only the one in front of you, and only when you ask for something.",
      button("Connect Google", (e) => guarded(e.target, async () => { token = await googleToken(true); }), "main"));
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
  $("choices").replaceChildren(...CHOICES.map((c) => {
    const b = button(c.name, async () => { await store.set({ choice: c.key }); saved.choice = c.key; settings(); });
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(c.key === (saved.choice ?? CHOICES[0].key)));
    return b;
  }));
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
  $("forget-all").disabled = $("ai-out").disabled = $("google-out").disabled = Boolean(busy);
}

function toggle(open) {
  $("settings").hidden = !open;
  $("chat").hidden = $("ask").hidden = open;
  $("open-settings").textContent = open ? "Close" : "Settings";
  $("open-settings").setAttribute("aria-expanded", String(open));
  if (open) settings();
}

$("open-settings").onclick = async () => { saved = await store.get(); toggle($("settings").hidden); };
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
$("ai-out").onclick = async () => { await store.remove("key"); delete saved.key; toggle(false); welcome(); };
$("google-out").onclick = async () => { await disconnectGoogle(); token = null; toggle(false); welcome(); };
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

saved = await store.get();
token = saved.key ? await googleToken(false) : null;
await locate();
welcome();
