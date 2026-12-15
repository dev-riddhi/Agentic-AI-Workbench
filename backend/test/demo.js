// Playwright CLI runs this between the authenticated checks and the fresh installation.
async page => {
  const origin = "http://127.0.0.1:__PORT__";
  await page.goto(origin + "/welcome");
  const link = name => page.getByRole("link", { name, exact: true });
  const button = name => page.getByRole("button", { name, exact: true });
  const box = name => page.getByRole("checkbox", { name, exact: true });
  const see = text => page.getByText(text).first().waitFor({ state: "visible" });
  const absent = async text => {
    if (await page.getByText(text).count()) throw Error("Unexpected demo content " + text);
  };
  const fit = async () => {
    // A viewport change can precede the next layout of viewport-relative text.
    await page.evaluate(() => document.fonts.ready);
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth, null, { timeout: 2000 });
  };
  const storage = () => page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
  const cookies = async () => JSON.stringify(await page.context().cookies());
  await link("Try the demo").waitFor();
  const before = await storage();
  const existing = await cookies();
  if (!before.includes("workbench_session") || !existing.includes("workbench_refresh")) throw Error("Expected signed-in fixture");

  const unexpected = [];
  const guard = async route => {
    const url = new URL(route.request().url());
    // Next prefetches console links until the new document commits.
    if (page.url() === origin + "/welcome" && !route.request().isNavigationRequest()) {
      return route.fallback();
    }
    if (url.origin === origin && (url.pathname === "/" || url.pathname === "/demo" || ["/favicon.ico", "/icon.svg", "/apple-icon.png"].includes(url.pathname) ||
        ["/tour/deskloom.mp4", "/tour/deskloom.vtt"].includes(url.pathname) ||
        /^\/tour\/[a-z]+\.webp$/.test(url.pathname) || url.pathname.startsWith("/_next/static/")) && route.request().method() === "GET") {
      return route.continue();
    }
    unexpected.push(route.request().resourceType() + " " + url.pathname);
    return route.abort();
  };
  await page.addInitScript(() => {
    if (!["/", "/demo"].includes(location.pathname)) return;
    window.demoViolations = [];
    document.addEventListener("securitypolicyviolation", event => window.demoViolations.push(event.effectiveDirective));
    const get = Storage.prototype.getItem;
    Storage.prototype.getItem = function (key) {
      if (key.startsWith("workbench_") || key.endsWith("_token")) window.demoViolations.push("session read");
      return get.call(this, key);
    };
  });
  const verify = async () => {
    const blocked = await page.evaluate(() => window.demoViolations);
    if (unexpected.length || blocked.length) throw Error("Demo isolation failed " + [...unexpected, ...blocked]);
    if (await storage() !== before || await cookies() !== existing) throw Error("Demo modified browser state");
    await fit();
  };

  // Neither public document should initialize the signed-in workspace.
  await page.route("**/*", guard);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const home = await page.goto(origin + "/");
  if (!home.headers()["content-security-policy"]?.includes("connect-src 'none'")) throw Error("Missing homepage policy");
  await button("Play motion").waitFor();
  await verify();
  for (const width of [320, 768, 860, 1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await fit();
  }
  await button("Menu").click();
  await link("Integrations").click();
  await button("Slack").click();
  await see(/messages in a connected channel/);
  await page.getByRole("group", { name: "Sample source" }).getByRole("button", { name: "GitHub" }).click();
  await see(/The date picker now works/);
  for (const type of ["Individual", "Team"]) {
    await button(type).click();
    const contacts = await page.locator("a[href^='mailto:']").evaluateAll(links => links.map(a => a.href));
    if (new Set(contacts).size !== 2 || contacts.some(href => !href.endsWith("DeskLoom%20" + type + "%20inquiry"))) {
      throw Error("Missing contacts for " + type);
    }
  }
  const workflow = page.getByRole("group", { name: "Illustrated workflow" });
  await workflow.getByRole("button", { name: "Research" }).click();
  await see(/original page/);
  await button("Inbox").click();
  await see(/Review a local draft/);
  await workflow.getByRole("button", { name: "Briefing" }).click();
  if (await page.locator("video").count()) throw Error("Unrequested video");
  await button("Watch walkthrough").click();
  await page.waitForFunction(() => document.querySelector("video")?.readyState >= 2, null, { timeout: 12000 });
  await button("Close video").click();
  await page.locator("video").waitFor({ state: "detached" });
  await button("Zoom in on Agents").click();
  await button("Zoom out").click();
  await button("Next screen").click();
  await see("Give it a specific job");
  await button("Full screen").click();
  await page.keyboard.press("ArrowRight");
  await page.getByRole("dialog").getByText("Make it a routine").waitFor();
  await page.keyboard.press("Escape");
  await page.getByRole("group", { name: "Workspace screens" }).getByRole("button", { name: "Teams" }).click();
  await button("Replay tour").click();
  await page.getByRole("group", { name: "Explore architecture" }).getByRole("button", { name: /API/ }).click();
  await see(/FastAPI validates/);
  await button("Stack layers").click();
  await button("Expand layers").click();
  await button("Play motion").click();
  await button("Pause motion").click();
  await verify();
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.setViewportSize({ width: 1366, height: 945 });
  const response = page.waitForResponse(r => r.url() === origin + "/demo" && r.request().isNavigationRequest());
  await link("Try the demo").click();
  if (!(await response).headers()["content-security-policy"]?.includes("connect-src 'none'")) throw Error("Missing demo policy");
  await see("Source preview");
  await verify();
  await box("Local notes").uncheck();
  await absent(/Mira/);
  await button("Run demo agent").click();
  await see("Your briefing");
  await page.locator("#result:focus").waitFor();
  await page.locator("summary").filter({ hasText: "GitHub" }).press("Enter");
  await see(/The date picker now works/);
  await button("Review draft").click();
  await see(/give the keyboard navigation fix/);
  await absent(/Mira/);
  await button("Approve draft").click();
  await see("Draft approved");
  await verify();

  await page.setViewportSize({ width: 360, height: 800 });
  await link("Reset demo").click();
  await see("Source preview");
  await see(/Mira/);
  await fit();
  await box("Simulate a GitHub outage").check();
  await button("Run demo agent").click();
  await see(/Read 2 of 3/);
  await page.locator("#result:focus").waitFor();
  await absent(/date picker/);
  await button("Review draft").click();
  await see(/hold the announcement/);
  await absent(/PR #42/);
  await fit();
  await button("Reject draft").click();
  await see("Draft rejected");
  await button("Try another run").click();
  await box("Calendar").uncheck();
  await box("Local notes").uncheck();
  await button("Run demo agent").click();
  await see(/No sources responded/);
  await absent("Review draft");
  await button("Change sources").click();
  await box("GitHub").uncheck();
  if (await button("Run demo agent").isEnabled()) throw Error("Empty run allowed");
  await verify();
  await button("New sample agent").click();
  const editor = page.getByRole("group", { name: "New sample agent" });
  await editor.getByLabel("Sample agent name").fill("Launch coordinator");
  await editor.getByLabel("Report format").selectOption("checklist");
  if (await button("Create sample agent").isEnabled()) throw Error("Missing permission allowed");
  await editor.getByLabel("Calendar").check();
  await button("Create sample agent").click();
  await button("Run demo agent").click();
  await box("Complete Calendar task").check();
  await button("Review draft").click();
  await button("Approve draft").click();
  await see("Run 3 · Launch coordinator · Approved");
  await verify();
  await link("Reset demo").click();
  await see("Source preview");
  await absent(/Launch coordinator/);
  await verify();
  await page.unroute("**/*", guard);
  await page.setViewportSize({ width: 1366, height: 945 });
  await link("Exit demo").click();
  await page.waitForURL(origin + "/agents");
  return "passed demo";
}
