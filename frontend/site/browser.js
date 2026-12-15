// Playwright CLI exercise of the exported files. No console, API or model is running.
// eslint-disable-next-line @typescript-eslint/no-unused-expressions -- the CLI evaluates this function
async page => {
  const home = page.url();
  const issues = [];
  page.setDefaultTimeout(9000);
  page.on("pageerror", error => issues.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400) issues.push(response.url());
  });
  page.on("console", message => {
    if (message.type() === "error") issues.push(message.text());
  });
  await page.route("**/*", route => {
    const request = route.request();
    if (request.method() === "GET" && request.url().startsWith(home) &&
        !["fetch", "xhr"].includes(request.resourceType())) return route.continue();
    issues.push(request.url());
    return route.abort();
  });
  const button = name => page.getByRole("button", { name, exact: true });
  const link = name => page.getByRole("link", { name, exact: true }).first();
  const fit = () => page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  await button("Play motion").waitFor();
  const project = JSON.parse(await page.locator('script[type="application/ld+json"]').textContent());
  if (project.name !== "DeskLoom" || project.url !== await page.locator('link[rel="canonical"]').getAttribute("href")) {
    throw Error("Structured data does not match the project page");
  }
  if (await page.locator('a[href*="/start"], a[href*="/login"]').count()) throw Error("Hosted login link");
  for (const width of [1440, 768, 320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await fit();
  }
  await page.screenshot({ path: "home-mobile.png", animations: "disabled" });
  await link("Install locally").click();
  await page.waitForURL(home + "#install");
  const guide = await link("Login and signup guide (PDF)").evaluate(a => a.href);
  if (guide !== home + "account-guide.pdf") throw Error("Guide outside the site");
  await page.locator("#install").screenshot({ path: "install.png", animations: "disabled" });
  await link("Contact the maintainers").click();
  await page.waitForURL(home + "#contact");
  for (const audience of ["Team", "Individual"]) {
    await button(audience).click();
    const links = await page.locator('a[href^="mailto:"]').evaluateAll(items => items.map(a => a.href));
    if (new Set(links).size !== 2 || links.some(href => !href.endsWith("DeskLoom%20" + audience + "%20inquiry"))) {
      throw Error("Missing contact link");
    }
  }
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.locator("#install").screenshot({ path: "install-wide.png", animations: "disabled" });
  await button("Next screen").click();
  await page.getByAltText(/DeskLoom Instructions/).first().scrollIntoViewIfNeeded();
  await page.waitForFunction(() => document.querySelector('img[alt*="DeskLoom Instructions"]')?.naturalWidth > 0);
  await button("Watch walkthrough").click();
  await page.waitForFunction(() => document.querySelector("video")?.readyState >= 2);
  await button("Close video").click();
  await link("Try the demo").click();
  await page.waitForURL(home + "demo/");
  await page.screenshot({ path: "demo.png", animations: "disabled" });
  await button("Run demo agent").click();
  await page.getByText("Your briefing", { exact: true }).first().waitFor();
  await link("Exit demo").click();
  await page.waitForURL(home);
  await button("Play motion").waitFor();
  if (issues.length) throw Error(issues.join(", "));
  return "Public site passed";
}
