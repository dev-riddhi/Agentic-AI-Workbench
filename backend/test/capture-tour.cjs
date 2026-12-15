// Run through python -m test.record_tour. No live workspaces, accounts or providers.
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("../../frontend/node_modules/playwright");
const sharp = require("../../frontend/node_modules/sharp");
const { origin, api, password, root, video } = JSON.parse(fs.readFileSync(0, "utf8"));
const out = path.resolve("public/tour");
const viewport = { width: 1366, height: 900 };

async function context(browser, options = {}) {
  const ctx = await browser.newContext({ viewport, colorScheme: "light", ...options });
  await ctx.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.continue();
    if (["http://localhost:8000", "http://127.0.0.1:8000"].includes(url.origin))
      return route.continue({ url: "http://127.0.0.1:" + api + url.pathname + url.search });
    return route.abort();
  });
  ctx.setDefaultTimeout(7000);
  return ctx;
}

async function capture(browser) {
  fs.mkdirSync(out, { recursive: true });
  const auth = await context(browser);
  const login = await auth.newPage();
  await login.goto(origin + "/login");
  await login.getByLabel("Email address").fill("owner@example.com");
  await login.getByLabel("Password", { exact: true }).fill(password);
  await login.getByRole("button", { name: "Sign in", exact: true }).click();
  await login.waitForURL(origin + "/agents");
  const state = await auth.storageState();
  await auth.close();
  const ctx = await context(browser, { storageState: state,
    ...(video ? { recordVideo: { dir: root, size: viewport } } : {}) });
  const page = await ctx.newPage();
  const start = Date.now();
  const cues = [];
  function cue(text) {
    if (video) cues.push([Date.now() - start, text]);
  }
  function timestamp(ms) {
    return new Date(ms).toISOString().slice(11, 23);
  }
  const button = name => page.getByRole("button", { name, exact: true });
  const link = name => page.getByRole("link", { name, exact: true });
  const field = name => page.getByLabel(name, { exact: true });
  const show = text => page.getByText(text, { exact: true }).first().waitFor();
  const beat = ms => page.waitForTimeout(video ? ms : 100);
  async function frame(name, duration = 2600) {
    await page.evaluate(() => document.fonts.ready);
    const hasToast = ["connections", "permission", "briefing"].includes(name);
    await page.waitForTimeout(!video && hasToast ? 4200 : 400);
    if (!video) {
      const bytes = await page.screenshot({ animations: "disabled" });
      await sharp(bytes).webp({ quality: 90 }).toFile(path.join(out, name + ".webp"));
      console.log("Captured", name);
    }
    await beat(duration);
  }

  if (video) {
    cue("DeskLoom · Local AI workspace. All data and model responses are simulated.");
    await page.goto(origin);
    await beat(3200);
  }
  cue("Review agents, schedules and recent results on the dashboard.");
  await page.goto(origin + "/agents");
  await show("Research assistant");
  await frame("agents");
  cue("Create a morning briefing agent. Ask it to cite each source.");
  await link("New agent").click();
  await beat(600);
  await page.getByPlaceholder(/Hydraulic/).fill("Morning briefing");
  await page.getByPlaceholder(/Briefly/).fill("Review today's calendar and open pull requests.");
  await page.getByPlaceholder(/Define step/).fill("List upcoming meetings, then open pull requests. Cite each source and flag anything unavailable.");
  await page.getByText("Model selection", { exact: true }).click();
  await frame("create");
  await button("Create agent").first().click();
  await page.waitForURL(url => !url.pathname.endsWith("/new"));
  cue("Confirm the daily schedule in UTC.");
  await page.goto(page.url().split("?")[0] + "?tab=config");
  await page.getByLabel("Schedule expression (UTC)").scrollIntoViewIfNeeded();
  await frame("schedule", 1400);
  cue("Choose a calendar and the level of access the agent needs.");
  await link("Connections").click();
  await button("Calendar").click();
  const select = page.getByRole("combobox", { name: "Agent", exact: true });
  await select.selectOption({ label: "Morning briefing" });
  await page.getByRole("checkbox", { name: /Team meetings/ }).check();
  await frame("connections");
  await button("Save access").click();
  await page.getByRole("group", { name: "Access for Morning briefing" }).waitFor();
  cue("Review the repository and confirm the two sources can be combined.");
  await button("GitHub").click();
  await select.selectOption({ label: "Morning briefing" });
  await page.getByRole("checkbox", { name: /design-system/ }).check();
  await page.getByRole("checkbox", { name: /Allow this agent to combine/ }).check();
  await frame("permission");
  await button("Save access").click();
  await page.getByRole("group", { name: "Access for Morning briefing" }).waitFor();
  cue("Evaluate a sample briefing and check its sources.");
  await link("Preview briefing").click();
  await show("Launch planning");
  await beat(1300);
  await button("Evaluate model").click();
  await show("4 of 4 checks passed");
  await frame("briefing");
  cue("For research, search selected files and inspect the matching lines.");
  await link("Documents").click();
  await button("Search contents").click();
  await page.getByRole("checkbox", { name: /Travel policy.docx/ }).check();
  await field("Find text").fill("approval budget");
  await page.getByRole("radio", { name: "Ranked" }).check();
  await button("Search").click();
  await show("[D1:L3]");
  await frame("research");
  cue("Create a team agent without sharing personal sources.");
  await link("Workspaces").click();
  await field("Team name").fill("Orbit Studio");
  await button("Create team").click();
  await show("Orbit Studio");
  await button("New shared agent").click();
  await field("Agent name").fill("Launch editor");
  await field("Shared instructions").fill("Turn release notes into a short update for our customers.");
  await button("Create shared agent").click();
  await show("Agent permissions");
  await frame("team");
  if (video) {
    cue("Try the demo without an account. Choose sources and run a sample agent.");
    await page.goto(origin + "/demo");
    await beat(2600);
    await button("Run demo agent").click();
    await beat(2600);
    cue("Inspect the draft and decide. Nothing is sent. Try it yourself in the demo.");
    await button("Review draft").click();
    await beat(2600);
    await button("Approve draft").click();
    await beat(2000);
  }
  await ctx.close();
  if (video) {
    await page.video().saveAs(path.resolve(".next", "deskloom.webm"));
    const end = Date.now() - start;
    const captions = cues.map(([at,text],i) =>
      timestamp(at) + " --> " + timestamp(cues[i+1]?.[0] ?? end) + "\n" + text);
    fs.writeFileSync(path.join(out, "deskloom.vtt"), "WEBVTT\n\n" + captions.join("\n\n") + "\n");
    console.log("Captured video", end/1000);
  }
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try { await capture(browser); }
  finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
