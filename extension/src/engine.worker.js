// Runs the agent. It gets the Google token for the length of a request, and never the key of the AI.
import { startPython } from "./python.js";

const SHEETS = "https://sheets.googleapis.com/v4/spreadsheets/";
let token = "";

function send(method, url, body) {      // waiting is fine here: a worker has no screen to freeze
  if (!url.startsWith(SHEETS)) throw new Error("only Google Sheets can be reached");
  const x = new XMLHttpRequest();
  try {
    x.open(method, url, false);
    x.timeout = 60000;
    x.setRequestHeader("Authorization", `Bearer ${token}`);
    if (body != null) x.setRequestHeader("Content-Type", "application/json");
    x.send(body ?? null);
    return [x.status, x.responseText];
  } catch {
    return [0, ""];
  }
}

const ready = startPython().then((py) => py.runPython("import desk; desk.engine")(send));
ready.then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e) }));

onmessage = async ({ data }) => {
  try {
    const engine = await ready;
    if (data.token) token = data.token;
    postMessage(JSON.parse(engine(JSON.stringify(data.message))));
  } catch (e) {
    postMessage({ failed: String(e) });
  }
};
