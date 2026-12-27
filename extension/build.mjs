// Puts the extension together in dist/: the panel, the project's own Python files, and Python for the browser.
// Chrome does not allow an extension to fetch code later, so everything it runs is inside.
import { cp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url)), root = dirname(here), dist = join(here, "dist");
const python = join(here, "node_modules", "pyodide");
if (!existsSync(python)) {
  console.error("Python for the browser is missing. Run `npm install` in extension/ first.");
  process.exit(1);
}
const config = existsSync(join(here, "config.json")) ? JSON.parse(await readFile(join(here, "config.json"), "utf8")) : {};

await rm(dist, { recursive: true, force: true });
await cp(join(here, "src"), dist, { recursive: true });
await mkdir(join(dist, "pyodide"));
for (const name of await readdir(python))
  if (/^(pyodide\.mjs|pyodide\.asm\.(m?js|wasm)|python_stdlib\.zip|pyodide-lock\.json)$/.test(name))
    await cp(join(python, name), join(dist, "pyodide", name));

const files = {};
const take = async (path) => { files[path] = await readFile(join(root, path), "utf8"); };
for (const name of ["planner.py", "plan.schema.json", "program.schema.json", "answer.schema.json", "step.schema.json"]) await take(`agent/${name}`);
for (const name of ["design.py", "edits.py", "edits.md", "program.py", "program.md", "review.py", "sheet.py"]) await take(`tools/${name}`);
for (const name of ["desk.py", "memory.py"]) await take(`extension/engine/${name}`);
for (const d of await readdir(join(root, "skills"), { withFileTypes: true })) if (d.isDirectory()) await take(`skills/${d.name}/SKILL.md`);
await writeFile(join(dist, "files.json"), JSON.stringify(files));

const manifest = JSON.parse(await readFile(join(dist, "manifest.json"), "utf8"));
manifest.version = JSON.parse(await readFile(join(here, "package.json"), "utf8")).version;
if (config.google_client_id) manifest.oauth2.client_id = config.google_client_id;
else console.warn("No Google client ID in extension/config.json, so connecting to Google Sheets will not work yet. See extension/README.md.");
await writeFile(join(dist, "manifest.json"), JSON.stringify(manifest, null, 2));
await cp(join(root, "LICENSE"), join(dist, "LICENSE"));
await cp(join(root, "NOTICE"), join(dist, "NOTICE"));
console.log(`Built ${dist}`);
