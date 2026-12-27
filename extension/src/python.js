// Starts Python in a worker, with the project's own files in place.
import { loadPyodide } from "./pyodide/pyodide.mjs";

export async function startPython() {
  const [py, files] = await Promise.all([
    loadPyodide({ indexURL: new URL("./pyodide/", import.meta.url).href }),
    fetch(new URL("./files.json", import.meta.url)).then((r) => r.json()),
  ]);
  for (const [path, text] of Object.entries(files)) {
    const full = `/app/${path}`;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
    py.FS.writeFile(full, text);
  }
  py.runPython(`import sys; sys.path[:0] = ["/app/extension/engine", "/app/agent", "/app/tools"]; sys.dont_write_bytecode = True`);
  return py;
}
