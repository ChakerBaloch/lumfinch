// Opens the sandboxed page and makes it look like a worker to the panel.
const TEXT = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide-lock.json"], DATA = ["pyodide.asm.wasm", "python_stdlib.zip"];
const PYTHON = ["program.py", "edits.py", "design.py", "review.py"];

async function files() {
  const get = async (path, how) => (await fetch(chrome.runtime.getURL(path)))[how]();
  const [worker, all, ...rest] = await Promise.all([get("isolated.worker.js", "text"), get("files.json", "json"),
    ...TEXT.map((n) => get(`pyodide/${n}`, "text")), ...DATA.map((n) => get(`pyodide/${n}`, "arrayBuffer"))]);
  return { "isolated.worker.js": worker, python: Object.fromEntries(PYTHON.map((n) => [n, all[`tools/${n}`]])),
    ...Object.fromEntries([...TEXT, ...DATA].map((n, i) => [n, rest[i]])) };
}

export async function isolate() {
  const frame = Object.assign(document.createElement("iframe"), { src: "isolated.html", hidden: true });
  const box = { onmessage: null, onerror: null, postMessage: (x) => frame.contentWindow.postMessage(x, "*"),
    terminate() { removeEventListener("message", heard); frame.remove(); } };
  const heard = (e) => { if (e.source === frame.contentWindow) box.onmessage?.({ data: e.data }); };
  const loaded = new Promise((done) => { frame.onload = done; });
  document.body.append(frame);
  addEventListener("message", heard);
  const [content] = await Promise.all([files(), loaded]);
  box.files = content;
  return box;
}
