// Runs one small program at a time, in Python, inside the sandboxed page. tools/program.py also checks every program before it runs.
const HOME = "https://files.invalid/";      // no such place: only the files below exist here
let run;

async function start(files) {
  const script = (name) => import(URL.createObjectURL(new Blob([files[name]], { type: "text/javascript" })));
  self.fetch = async (url) => {
    const name = String(url).slice(HOME.length);
    if (!String(url).startsWith(HOME) || !files[name]) throw new Error("there is no network here");
    return new Response(files[name], { headers: { "Content-Type": name.endsWith(".wasm") ? "application/wasm" : "application/octet-stream" } });
  };
  const [{ loadPyodide }, module] = await Promise.all([script("pyodide.mjs"), script("pyodide.asm.mjs")]);
  const py = await loadPyodide({ indexURL: HOME, createPyodideModule: module.default, lockFileContents: files["pyodide-lock.json"] });
  py.FS.mkdirTree("/app");
  for (const [path, text] of Object.entries(files.python)) py.FS.writeFile(`/app/${path}`, text);
  run = py.runPython(`
import json, sys, types
sys.path.insert(0, "/app")
sys.dont_write_bytecode = True
sys.modules.setdefault("resource", types.ModuleType("resource"))
import program
lambda text: json.dumps(program.execute(**json.loads(text)))
`);
}

onmessage = async ({ data }) => {
  if (data.files) return start(data.files).then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e) }));
  try {
    postMessage({ out: JSON.parse(run(JSON.stringify({ raw: data.page, code: data.code }))) });
  } catch {
    postMessage({ out: { error: "the program took too long or used too much memory" } });
  }
};
