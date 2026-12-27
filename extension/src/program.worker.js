// Runs one small program that an AI wrote. This worker holds no sign-ins, and the panel ends it when it takes too long.
import { startPython } from "./python.js";

const ready = startPython().then((py) => py.runPython(`
import json, sys, types
sys.modules.setdefault("resource", types.ModuleType("resource"))
import program
lambda text: json.dumps(program.execute(**json.loads(text)))
`));
ready.then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e) }));
onmessage = async ({ data }) => {
  try {
    postMessage({ out: JSON.parse((await ready)(JSON.stringify({ raw: data.page, code: data.code }))) });
  } catch {
    postMessage({ out: { error: "the program took too long or used too much memory" } });
  }
};
