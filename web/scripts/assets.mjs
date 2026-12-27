// Copies the artwork next to the pages, notes the API version of this build, and collects the licences.
import { copyFile, mkdir, readdir, readFile, writeFile } from "node:fs/promises";

const web = new URL("../", import.meta.url);
await mkdir(new URL("public/", web), { recursive: true });
await copyFile(new URL("../assets/icon.svg", web), new URL("public/icon.svg", web));
const { info } = JSON.parse(await readFile(new URL("openapi.json", web), "utf8"));
await writeFile(new URL("public/mosaic-build.json", web), JSON.stringify({ api_version: Number(info.version) }));

// The build contains code by others, and their licences ask for the text to go with it.
const { packages } = JSON.parse(await readFile(new URL("package-lock.json", web), "utf8"));
const texts = [];
for (const [path, p] of Object.entries(packages)) {
  if (!path || p.dev || p.devOptional || p.optional || p.peer) continue; // not part of the pages
  const folder = new URL(`${path}/`, web);
  const file = (await readdir(folder).catch(() => [])).find((f) => /^(licen[cs]e|copying)/i.test(f));
  const text = file ? (await readFile(new URL(file, folder), "utf8")).trim() : `Licence: ${p.license}`;
  texts.push(`${path.replace(/^.*node_modules\//, "")} ${p.version} (${p.license})\n\n${text}`);
}
await writeFile(new URL("public/third-party-licences.txt", web), texts.join(`\n\n${"-".repeat(80)}\n\n`) + "\n");
