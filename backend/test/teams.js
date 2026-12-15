// Real workspace APIs, disposable accounts and a simulated local response.
async page => {
  const origin = "http://127.0.0.1:__PORT__";
  const password = "__PASSWORD__";
  const button = name => page.getByRole("button", { name, exact: true });
  const field = name => page.getByLabel(name, { exact: true });
  const see = text => page.getByText(text, { exact: true }).first().waitFor({ state: "visible" });
  const fit = async () => {
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth ||
      document.querySelector("#workspace").scrollWidth > document.querySelector("#workspace").clientWidth)) {
      throw Error("Workspace overflow");
    }
  };
  async function confirm() {
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Your current password", { exact: true }).fill(password);
    await dialog.getByRole("button", { name: "Confirm", exact: true }).click();
    await dialog.waitFor({ state: "hidden" });
  }
  async function switchUser(email) {
    await button("Sign out").click();
    await page.waitForURL(origin + "/auth/login");
    await field("Email address").fill(email);
    await field("Password").fill(password);
    await button("Sign in").click();
    await page.waitForURL(origin + "/agents");
    await page.getByRole("link", { name: "Workspaces", exact: true }).click();
  }

  await page.getByRole("link", { name: "Workspaces", exact: true }).click();
  if ("__GUIDE__" === "yes") await page.locator("form").filter({ has: field("Team name") })
    .screenshot({ path: "access-team.png", animations: "disabled" });
  await field("Team name").fill("Orbit Studio");
  await button("Create team").click();
  await see("Orbit Studio");
  const workspace = page.url();
  await button("New shared agent").click();
  await button("Copy personal instructions").click();
  await field("Personal agent").selectOption({ label: "Release notes" });
  if (await field("Shared instructions").inputValue() !== "Summarize") throw Error("Personal copy failed");
  await field("Agent name").fill("Launch editor");
  await field("Shared instructions").fill("Turn a list of release notes into a short update for our customers.");
  await button("Create shared agent").click();
  await see("Agent permissions");
  await button("People").click();
  if ("__GUIDE__" === "yes") await page.locator("form").filter({ has: field("Account email") })
    .screenshot({ path: "access-people.png", animations: "disabled" });
  await field("Account email").fill("peer@example.com");
  await button("Invite member").click();
  await confirm();
  await see("peer@example.com");
  await switchUser("peer@example.com");
  if ("__GUIDE__" === "yes") await page.locator("section").filter({ has: button("Join team") })
    .screenshot({ path: "access-join.png", animations: "disabled" });
  await button("Join team").click();
  await see("No shared agents yet");
  if (page.url() !== workspace || await button("Activity").count() || await button("New shared agent").count()) {
    throw Error("Unexpected team access");
  }
  await switchUser("owner@example.com");
  await page.getByRole("link", { name: /Orbit Studio/ }).click();
  await field("Access for peer").selectOption("run");
  await confirm();
  await see("Agent access updated.");
  await page.waitForFunction(() => document.querySelector('[aria-label="Access for peer"]')?.value === "run");
  await button("Activity").click();
  await see("Set access to run");
  await switchUser("peer@example.com");
  await page.getByRole("link", { name: /Orbit Studio/ }).click();
  await field("Your prompt").fill("Improved calendar navigation");
  await button("Run shared agent").click();
  await see("The calendar now supports keyboard navigation.");
  if (await button("Edit agent").count() || await button("Delete agent").count()) throw Error("Run allowed editing");
  await page.setViewportSize({ width: 360, height: 820 });
  await fit();
  await button("People").click();
  await see("Team members");
  await fit();
  if (await button("Invite member").count()) throw Error("Member could invite");
  await field("Switch workspace").selectOption("");
  await page.waitForURL(origin + "/agents");
  await page.setViewportSize({ width: 1366, height: 945 });
  await page.getByRole("region", { name: "Activity summary" }).waitFor();
  if (await page.getByText("Launch editor").count()) throw Error("Shared agent in personal workspace");
  return "passed teams";
}
