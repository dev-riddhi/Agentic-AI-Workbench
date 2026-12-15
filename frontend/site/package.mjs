import { copyFile, mkdir, writeFile } from "node:fs/promises";
import { site, basePath } from "./config.mjs";

// Explicit assets only. Never publish the console build, repository or a backend folder.
const out = new URL("./out/", import.meta.url);
async function copy(source, name) {
  await copyFile(new URL(source, import.meta.url), new URL(name, out));
}

await mkdir(new URL("tour/", out), { recursive: true });
for (const screen of ["agents", "briefing", "connections", "create", "permission", "research", "schedule", "team"]) {
  await copy(`../public/tour/${screen}.webp`, `tour/${screen}.webp`);
}
for (const file of ["deskloom.mp4", "deskloom.vtt"]) await copy("../public/tour/" + file, "tour/" + file);
for (const file of ["icon.svg", "apple-icon.png"]) await copy("../app/" + file, file);
await copy("../public/deskloom.png", "deskloom.png");
await copy("../../.documents/DeskLoom-Login-and-Signup.pdf", "account-guide.pdf");

await writeFile(new URL("sitemap.xml", out), `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>${site}</loc></url>
  <url><loc>${site}demo/</loc></url>
</urlset>
`);
// A project subdirectory cannot set the host's robots policy.
if (!basePath) await writeFile(new URL("robots.txt", out), `User-agent: *\nAllow: /\nSitemap: ${site}sitemap.xml\n`);
