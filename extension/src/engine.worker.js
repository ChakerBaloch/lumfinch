// Runs the agent. It gets the Google token for the length of a request, and never the key of the AI.
import { sheets } from "./mcp.js";
import { startPython } from "./python.js";

let token = "", sheet = "", chosen;

const send = (method, url, body) => sheets({ method, url, body, sheet, token: () => token, approve: (ask) => new Promise((resolve) => {
  chosen = resolve;
  postMessage({ approve: ask });
}) });

// Python waits for Google here, and for the person if Google wants an approval.
const ready = startPython().then((py) => py.runPython(`
import desk
from pyodide.ffi import run_sync
lambda send: desk.engine(lambda *a: run_sync(send(*a)))
`)(send));
ready.then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e) }));

onmessage = async ({ data }) => {
  if (data.token) token = data.token;
  if ("choice" in data) return chosen?.(data.choice);
  try {
    const engine = await ready;
    if (data.message.sheet) sheet = data.message.sheet;
    postMessage(JSON.parse(await engine.callPromising(JSON.stringify(data.message))));
  } catch (e) {
    postMessage({ failed: String(e) });
  }
};
