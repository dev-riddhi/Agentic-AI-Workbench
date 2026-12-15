import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { readdir, readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { preview } from "vite";
import { basePath, site } from "./config.mjs";

const root = import.meta.dirname;
const out = resolve(root, "out");
const read = name => readFile(resolve(out, name), "utf8");
const files = (await readdir(out, { recursive: true })).map(file => file.replaceAll("\\", "/"));
for (const file of files) {
  if (file.endsWith(".html")) {
    assert(["index.html", "demo/index.html", "404.html", "404/index.html", "_not-found/index.html"].includes(file), file);
  }
  if (/\.(js|html|txt)$/.test(file)) {
    assert.doesNotMatch(await read(file), /workbench_session|workbench_login|\/api\/v1|\/auth\/login|127\.0\.0\.1:8000/, file);
  }
}
if (!basePath) assert((await read("robots.txt")).includes("Sitemap: " + site + "sitemap.xml"));
const sitemap = await read("sitemap.xml");
for (const path of ["", "demo/"]) {
  const html = await read(path + "index.html");
  assert(html.includes(`rel="canonical" href="${site}${path}"`));
  assert(sitemap.includes(`<loc>${site}${path}</loc>`));
  assert(!html.includes('name="robots" content="noindex'));
}
assert((await read("index.html")).includes(`property="og:image" content="${site}deskloom.png"`));
assert((await readFile(resolve(out, "account-guide.pdf"))).equals(
  await readFile(resolve(root, "../../.documents/DeskLoom-Login-and-Signup.pdf"))));

const server = await preview({
  root, configFile: false, base: basePath + "/", appType: "mpa", build: { outDir: out },
  preview: { host: "127.0.0.1", port: 0, strictPort: true },
});
const session = "-s=site-" + process.pid;
async function run(...args) {
  const cli = resolve(root, "../node_modules/@playwright/cli/playwright-cli.js");
  const { stdout } = await promisify(execFile)(process.execPath, [cli, session, ...args], {
    cwd: resolve(root, ".next"), timeout: 90000,
  });
  assert(!stdout.includes("### Error"), stdout);
  return stdout;
}

try {
  const url = `http://127.0.0.1:${server.httpServer.address().port}${basePath}/`;
  for (const path of ["login/", "start/", "agents/", "api/v1/users/setup"]) {
    assert.equal((await fetch(url + path)).status, 404, path);
  }
  await run("open", url, "--browser=chrome");
  try {
    assert.match(await run("run-code", "--filename=../browser.js"), /Public site passed/);
  } finally {
    await run("close");
  }
  console.log("Static site verified at " + site);
} finally {
  await server.close();
}
