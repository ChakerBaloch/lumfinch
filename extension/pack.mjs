// Builds the extension and makes the zip file for the Chrome Web Store. dist/ stays as it is, for trying it unpacked.
import { cp, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import "./build.mjs";

const here = dirname(fileURLToPath(import.meta.url)), work = await mkdtemp(join(tmpdir(), "lumfinch-"));
await cp(join(here, "dist"), work, { recursive: true });
const manifest = JSON.parse(await readFile(join(work, "manifest.json"), "utf8"));
delete manifest.key;        // keeps the ID of an unpacked copy; the store adds its own
await writeFile(join(work, "manifest.json"), JSON.stringify(manifest, null, 2));
const zip = join(here, `lumfinch-${manifest.version}.zip`);
await rm(zip, { force: true });
execFileSync("zip", ["-qrX", zip, ".", "-x", "*.DS_Store"], { cwd: work });
await rm(work, { recursive: true });
console.log(`Packed ${zip}`);
