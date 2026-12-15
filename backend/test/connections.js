// Executed by playwright-cli against the disposable browser_connections fixture.
async page => {
  const phase = "__PHASE__";
  const origin = "http://127.0.0.1:__PORT__";
  page.setDefaultTimeout(8000);
  const button = name => page.getByRole("button", { name, exact: true });
  const row = page.getByRole("group", { name: "Access for Release notes" });
  const checkbox = name => page.getByRole("checkbox", { name });
  const radio = name => page.getByRole("radio", { name });
  const visible = locator => locator.waitFor({ state: "visible" });

  async function revoke() {
    await button("Revoke").click();
    await visible(page.getByText(/Schedules and saved/));
    await button("Revoke access").click();
    await row.waitFor({ state: "detached" });
    await visible(page.getByRole("combobox", { name: "Agent", exact: true }));
  }

  if (phase === "permissions") {
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin === origin) return route.continue();
      if (["http://localhost:8000", "http://127.0.0.1:8000"].includes(url.origin)) {
        return route.continue({ url: "http://127.0.0.1:__API__" + url.pathname + url.search });
      }
      return route.abort();
    });
    await page.goto(origin + "/login");
    await page.getByRole("link", { name: "Try the demo" }).click();
    await visible(button("Run demo agent"));
    await page.getByRole("link", { name: "Exit demo" }).click();
    await visible(button("Sign in"));
    if (await page.evaluate(() => localStorage.getItem("workbench_login"))) throw Error("Demo created a login");
    await page.getByLabel("Email address").fill("owner@example.com");
    await page.getByLabel("Password", { exact: true }).fill("__PASSWORD__");
    await button("Sign in").click();
    await page.waitForURL(origin + "/agents");
    const reviews = page.getByRole("region", { name: "Interrupted runs" });
    await reviews.getByRole("link", { name: /Release notes.*Review run/ }).click();
    await visible(page.getByRole("heading", { name: "Agent on hold" }));
    await button("Mark reviewed").click();
    await button("Cancel").click();
    await page.setViewportSize({ width: 390, height: 844 });
    await visible(button("Mark reviewed"));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Review overflow");
    await button("Mark reviewed").click();
    await button("Confirm review").click();
    await visible(page.getByRole("heading", { name: /Review recorded/ }));
    await page.reload();
    await visible(page.getByRole("heading", { name: /Review recorded/ }));
    await page.getByRole("link", { name: "All agents" }).click();
    await visible(page.getByRole("region", { name: "Activity summary" }));
    if (await reviews.count()) throw Error("Review still pending");
    await page.setViewportSize({ width: 1366, height: 945 });
    await page.goto(origin + "/documents");
    await button("Search contents").click();
    await checkbox(/Travel policy.docx/).check();
    await radio("Ranked").check();
    await page.getByLabel("Find text").fill("approval budget");
    await button("Search").click();
    await visible(page.getByText("[D1:L3]", { exact: true }));
    await visible(page.getByText("Budget | Travel approval within five days.", { exact: true }));
    await page.setViewportSize({ width: 390, height: 844 });
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Ranked search overflow");
    await page.setViewportSize({ width: 1366, height: 945 });
    if (await page.locator("mark").count() !== 3) throw Error("Missing ranked highlights");
    if (await radio("Semantic").isEnabled()) {
      await radio("Semantic").check();
      await page.getByLabel("Find text").fill("car parking");
      await button("Search").click();
      await visible(page.getByText("[D1:L4]", { exact: true }));
      await visible(page.getByText("Related meaning", { exact: true }).first());
    }
    await radio("Literal").check();
    if (await page.getByText("[D1:L3]", { exact: true }).count()) throw Error("Stale matches after mode change");
    await checkbox(/Travel policy.docx/).uncheck();
    await checkbox(/Scan.pdf/).check();
    if (await checkbox(/Use local OCR/).isChecked()) throw Error("OCR must be opt-in");
    await page.getByLabel("Find text").fill("launch");
    await button("Search").click();
    await visible(page.getByText(/No searchable text in this PDF/));
    await checkbox(/Scan.pdf/).uncheck();
    await page.getByLabel("Filter sources").fill("Launch");
    await checkbox(/Launch plan.md/).check();
    await page.getByLabel("Filter sources").fill("Team");
    await checkbox(/Team handbook.txt/).check();
    await page.getByLabel("Filter sources").fill("");
    await visible(button("Remove D1 · Launch plan.md"));
    await page.getByLabel("Find text").fill("missing");
    await button("Search").click();
    await visible(page.getByText(/Insufficient evidence/));
    await page.getByLabel("Find text").fill("launch");
    await button("Search").click();
    await visible(page.getByText("[D1:L2]", { exact: true }));
    await visible(page.getByText("[D2:L2]", { exact: true }));
    if (await page.locator("mark").count() !== 3) throw Error("Missing match highlights");
    await checkbox(/Atlas brief.pdf/).check();
    await button("Search").click();
    await visible(page.getByText("[D3:P2:L1]", { exact: true }));
    await visible(page.getByText(/No searchable text on page 3/));
    await page.getByRole("combobox", { name: "Agent", exact: true }).selectOption({ label: "Release notes" });
    await button("Save access").click();
    await visible(page.getByText(/Manual and scheduled runs can search all lines/));
    await button("Confirm access").click();
    await visible(row.getByText(/Launch plan.md/));
    await button("Check access").click();
    await visible(row.getByText(/Verified the saved file versions/));
    await button("Edit").click();
    await checkbox(/Team handbook.txt/).uncheck();
    await checkbox(/Atlas brief.pdf/).uncheck();
    if (await button("Replace access").isEnabled()) throw Error("Stale file versions");
    await button("Search").click();
    await visible(page.getByText("[D1:L2]", { exact: true }));
    await button("Replace access").click();
    await button("Confirm access").click();
    await visible(row.getByText(/^Launch plan\.md \([a-f0-9]{8}\)$/));
    await page.setViewportSize({ width: 390, height: 844 });
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Document overflow");
    await revoke();
    await page.goto(origin + "__SEARCH_RUN__");
    await button("[D1:L2] Launch plan.md").click();
    await visible(page.getByText("The launch window opens Friday at 09:30."));
    await button("[D2:P2:L1] Atlas brief.pdf · Page 2").click();
    await visible(page.getByText("Design signs off before the launch window."));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("PDF overflow");
    await page.goto(origin + "/documents");
    await button("Delete Launch plan.md").click();
    await button("Delete").click();
    await visible(page.getByText("Document deleted"));
    await page.goto(origin + "__SEARCH_RUN__");
    await button("[D1:L2] Launch plan.md").click();
    await visible(page.getByText(/This version is unavailable/));
    await visible(page.getByText(/Unknown execution details/));
    await page.setViewportSize({ width: 1366, height: 945 });
    await page.goto(origin + "/connections");
    await page.getByRole("link", { name: "Document search" }).click();
    await visible(page.getByRole("heading", { name: "Search document contents" }));
    await page.goto(origin + "/connections");
    await page.getByRole("link", { name: "Preview briefing" }).click();
    const sample = page.getByRole("article", { name: "Sample report" });
    await visible(sample.getByText("Launch planning"));
    await visible(sample.getByText("studio/atlas#42"));
    await visible(sample.getByText("Tentative"));
    await button("Evaluate model").click();
    await visible(page.getByText("4 of 4 checks passed"));
    await button("GitHub outage").click();
    await visible(sample.getByText(/GitHub unavailable/));
    await visible(sample.getByText("Launch planning"));
    if (await page.getByText("4 of 4 checks passed").count()) throw Error("Wrong scenario result");
    await button("Evaluate model").click();
    await visible(page.getByText("4 of 4 checks passed"));
    await button("Empty day").click();
    await page.setViewportSize({ width: 390, height: 844 });
    await visible(sample.getByText("No events scheduled today."));
    await visible(sample.getByText("No updates in the last 24 hours."));
    await button("Evaluate model").click();
    await visible(page.getByText("No events. No updates.", { exact: true }));
    await button("Full morning").click();
    await visible(page.getByText(/Launch planning at 09:30/));
    await visible(page.getByText("4 of 4 checks passed"));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Preview overflow");
    await page.setViewportSize({ width: 1366, height: 945 });
    await page.goto(origin + "/connections");
    for (const [tab, field, value, title] of [
      ["Slack", "Channel ID", "C01234567", "#release-updates"],
      ["Jira", "Project key", "REL", "REL · Release planning"],
      ["OneDrive", "Path in My files", "Plans/Launch.md", "Launch.md"],
      ["OneNote", "Page ID", "page-1", "Launch checklist"],
      ["Teams", "Teams channel link", "https://teams.microsoft.com/l/channel/19%3Alaunch%40thread.tacv2/Launch?groupId=78127d5c-57d9-4bb9-ae1e-09562d640ccc", "Launch team"],
    ]) {
      await button(tab).click();
      await page.getByRole("combobox", { name: "Agent", exact: true }).selectOption({ label: "Release notes" });
      if (tab === "OneNote") {
        await button("List recent pages").click();
        await page.getByLabel("Recent pages").selectOption(value);
      } else await page.getByLabel(field, { exact: true }).fill(value);
      await button("Review source").click();
      await visible(page.getByRole("heading", { name: title, exact: true }));
      if (tab === "Slack") {
        await visible(page.getByText("#release-updates", { exact: true }));
        await page.getByLabel(field, { exact: true }).fill("C01234568");
        if (await button("Save access").count()) throw Error("Stale source selection");
        await page.getByLabel(field, { exact: true }).fill(value);
        await button("Review source").click();
      }
      if (tab === "Teams") {
        await page.setViewportSize({ width: 390, height: 844 });
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Teams overflow");
        await page.setViewportSize({ width: 1366, height: 945 });
      }
      await button("Save access").click();
      await row.getByRole("button", { name: "Check access" }).click();
      await visible(row.getByText(/Selection available/));
      await revoke();
    }
    for (const [tab, name] of [
      ["Local notes", /Launch.md/], ["Gmail", /Also read one thread/],
      ["Drive & Docs", /Team updates/], ["Calendar", /Team meetings/],
      ["GitHub", /workbench Private/], ["Notion", /Launch brief/],
    ]) {
      await button(tab).click();
      const agent = page.getByRole("combobox", { name: "Agent", exact: true });
      await agent.selectOption({ label: "Release notes" });
      await checkbox(name).check();
      if (tab === "Gmail") await radio(/Review milestones/).check();
      else if (tab === "Calendar") {
        if (!await radio("Times only").isChecked()) throw Error("Expected times-only default");
        await checkbox(/Design studio/).check();
        await page.getByLabel("Rolling window").selectOption("3");
        await radio("Times and titles").check();
        await page.setViewportSize({ width: 390, height: 844 });
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Calendar overflow");
        await page.setViewportSize({ width: 1366, height: 945 });
      } else if (tab === "GitHub") {
        if (!await radio("Metadata only").isChecked()) throw Error("Expected metadata-only default");
        await page.getByLabel("Filter repositories").fill("design");
        await checkbox(/design-system/).check();
        await page.getByLabel("Filter repositories").clear();
        await page.getByLabel("Recently updated").selectOption("7");
        await radio("Include descriptions").check();
        await visible(page.getByText(/Calendar · 1 selected · Today · Times only/));
        await visible(page.getByText("Team meetings", { exact: true }));
        if (await button("Save access").isEnabled()) throw Error("Missing confirmation");
        await checkbox(/Allow this agent to combine/).check();
        await page.setViewportSize({ width: 390, height: 844 });
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("GitHub overflow");
        await page.setViewportSize({ width: 1366, height: 945 });
      } else await radio("Search and read text").check();
      await button("Save access").click();
      await visible(row.getByText(/Next run/));
      await visible(row.getByText(/Read thread|Search (and|&) read|2 selected · 3 days · Times and titles|2 selected · Last 7 days · With descriptions/));
      await button("Check access").click();
      await visible(row.getByText(/Selection available/));
      await button("Edit").click();
      if (tab === "Gmail") await checkbox(name).uncheck();
      else if (tab === "Calendar") {
        if (!await checkbox(/Design studio/).isChecked()) throw Error("Lost calendar selection");
        await checkbox(/Design studio/).uncheck();
        await page.getByLabel("Rolling window").selectOption("1");
        await radio("Times only").check();
      } else if (tab === "GitHub") {
        if (!await checkbox(/design-system/).isChecked()) throw Error("Lost repository selection");
        await checkbox(/design-system/).uncheck();
        await page.getByLabel("Recently updated").selectOption("1");
        await checkbox(/Allow this agent to combine/).check();
        await radio("Metadata only").check();
        if (await button("Save access").isEnabled()) throw Error("Stale confirmation");
        await checkbox(/Allow this agent to combine/).check();
      } else await radio("Search titles only").check();
      await button("Save access").click();
      await visible(row.getByText(tab === "GitHub"
        ? /GitHub · 1 selected · Last 24 hours · Metadata only/
        : /Titles only|Search headers only|1 selected · Today · Times only/));
      if (await row.getByText(/Selection available/).count()) throw Error("Stale check after editing");
      if (tab !== "Notion" && tab !== "Calendar") await revoke();
      if (tab === "GitHub") {
        await button("Calendar").click();
        await visible(row.getByText(/Calendar · 1 selected · Today · Times only/));
        if (await row.getByText(/GitHub/).count()) throw Error("Revoked grant still shown");
        await button("Check access").click();
        await visible(row.getByText(/Selection available/));
        await revoke();
      }
    }
  } else if (phase === "automation") {
    await page.setViewportSize({ width: 1366, height: 945 });
    await page.goto(origin + "/automation");
    await button("Draft workflow").click();
    await page.getByRole("combobox", { name: "Agent", exact: true }).selectOption({ label: "Release notes" });
    await page.getByLabel("Recipient", { exact: true }).fill("studio@example.org");
    await page.getByLabel("Subject", { exact: true }).fill("Launch window");
    await page.getByLabel("Message template").fill("Hi team,\n\nHere is the latest update from the launch plan.\n\n{{result}}\n\nThanks,\nRelease team");
    await button("Save version").click();
    await page.getByLabel("Completed run").selectOption("__SEARCH_RUN__".split("/").pop());
    await button("Prepare draft").click();
    await visible(page.getByText("Launch window", { exact: false }).first());
    await visible(button("Approve draft"));
    await page.setViewportSize({ width: 390, height: 844 });
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Draft overflow");
    await button("Approve draft").click();
    await visible(button("Download draft"));
    await button("Calendar edits").click();
    await button("List upcoming events").click();
    await page.getByRole("combobox", { name: "Upcoming event", exact: true }).selectOption("1234abc");
    await page.getByLabel("New title", { exact: true }).fill("Launch readiness");
    await button("Prepare change").click();
    await visible(page.getByText("Launch readiness", { exact: true }));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Calendar edit overflow");
    await button("Review live update").click();
    await button("Cancel").click();
    await button("Review live update").click();
    await button("Update event").click();
    await visible(page.getByText("Title updated", { exact: true }));
    await page.setViewportSize({ width: 1366, height: 945 });
    await button("History").click();
    await visible(button("Download draft"));
    await visible(page.getByText("Title updated", { exact: true }));
  } else if (phase === "personal" || phase === "onboarding" || phase === "reset") {
    async function capture(name, panel = page.locator("main > section").first()) {
      if ("__GUIDE__" !== "yes") return;
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await panel.screenshot({ path: "access-" + name + ".png", animations: "disabled" });
    }
    const fits = () => page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth, null, { timeout: 2000 });
    const input = name => page.getByLabel(name, { exact: true });
    const email = "member@example.org";
    const password = "__PASSWORD__";
    async function create(name, address, codeLabel, value, action) {
      await input("Full name").fill(name);
      await input("Email address").fill(address);
      await input(codeLabel).fill(value);
      await input("New password").fill(password);
      await input("Confirm password").fill(password);
      await button(action).click();
      await visible(page.getByText(/Account created/));
      await input("Password").fill(password);
      await button("Sign in").click();
      await page.waitForURL(origin + "/welcome");
      await visible(page.getByRole("heading", { name: "Welcome, " + name }));
    }
    if (phase !== "reset") {
      await page.evaluate(() => localStorage.clear());
      await page.context().clearCookies();
      await page.setViewportSize({ width: 500, height: 760 });
      await page.goto(origin + "/start");
      await visible(page.getByRole("heading", { name: "Set up DeskLoom" }));
      const personal = phase === "personal";
      if (personal) {
        await capture("choice");
        await page.setViewportSize({ width: 320, height: 700 });
        await button("I have an invitation or account").click();
        await visible(button("Check this workstation again"));
        if (await input("Setup code").count()) throw Error("Invitation opened administrator setup");
        await fits();
        await button("For my team").click();
        await input("Full name").fill("Discard me");
        await button("Change setup choice").click();
      }
      await button(personal ? "For myself" : "For my team").click();
      await visible(input("Setup code"));
      if (await input("Full name").inputValue()) throw Error("Stale setup details");
      await fits();
      if (!personal) await capture("setup");
      await create("Sam", "sam@example.org", "Setup code", "__CODE__", "Create administrator account");
      const selected = personal ? "Personal setup" : "Team setup";
      await visible(page.getByRole("button", { name: selected, pressed: true }));
      await fits();
      await page.setViewportSize({ width: 1366, height: 945 });
      if (personal) {
        await visible(page.getByRole("heading", { name: "Create your first agent" }));
        await button("Team setup").click();
        await visible(page.getByRole("heading", { name: "Invite new accounts" }));
        await page.goto(origin + "/start");
        await page.waitForURL(origin + "/agents");
        return "passed " + phase;
      }
      await visible(page.getByRole("heading", { name: "Invite new accounts" }));
      await capture("welcome", page.getByRole("heading", { name: "Welcome, Sam" }).locator(".."));
      await page.goto(origin + "/settings");
      await page.getByRole("button", { name: /^Members/ }).click();
      await capture("invite", page.locator("section").filter({ has: input("Member email") }).last());
      await input("Member email").fill(email);
      await input("Your administrator password").fill(password);
      await button("Create invitation").click();
      const invite = await page.locator('code[aria-label="Invitation code"]').textContent();
      await button("Sign out").click();
      await page.waitForURL(origin + "/auth/login");
      await visible(button("Create account"));
      if (await button("For myself").count()) throw Error("Setup available after enrollment");
      await page.setViewportSize({ width: 500, height: 760 });
      await capture("login");
      await button("Create account").click();
      await visible(input("Invitation code"));
      await capture("signup");
      await page.setViewportSize({ width: 390, height: 844 });
      await fits();
      await create("Jordan", email, "Invitation code", invite, "Create account");
      await visible(page.getByRole("heading", { name: "Check team invitations" }));
      if (await button("Team setup").count()) throw Error("Member has admin guide");
      await fits();
      await page.setViewportSize({ width: 1366, height: 945 });
      await page.goto(origin + "/settings");
      await visible(input("Current password"));
      if (await page.getByRole("button", { name: /^Members/ }).count()) throw Error("Member can see admin panel");
      if (await page.getByRole("link", { name: "Model hub" }).count()) throw Error("Member can manage models");
      await input("Display name").fill("Jordan Taylor");
      await button("Save name").click();
      await visible(page.getByText("Jordan Taylor", { exact: true }).first());
      await input("Current password").fill(password);
      await input("New password").fill(password + "2");
      await input("Confirm password").fill(password + "2");
      await button("Change password").click();
      await page.waitForURL(origin + "/auth/login");
    } else {
      await button("Forgot password?").click();
      await visible(input("Recovery code"));
      await capture("reset", page.locator("form"));
      await input("Email address").fill(email);
      await input("Recovery code").fill("__CODE__");
      await input("New password").fill(password + "3");
      await input("Confirm password").fill(password + "3");
      await button("Reset password").click();
      await visible(page.getByText(/Password updated/));
      await input("Password").fill(password + "3");
      await button("Sign in").click();
      await page.waitForURL(origin + "/agents");
      await page.goto(origin + "/settings");
      await button("Sign out everywhere").click();
      await page.getByRole("button", { name: "Sign out everywhere", exact: true }).last().click();
      await page.waitForURL(origin + "/auth/login");
      await input("Email address").fill("sam@example.org");
      await input("Password").fill(password);
      await button("Sign in").click();
      await page.waitForURL(origin + "/agents");
      await page.goto(origin + "/settings");
      await page.getByRole("button", { name: /^Members/ }).click();
      const remove = button("Remove Jordan Taylor");
      await remove.click();
      const dialog = page.getByRole("dialog", { name: "Remove member?" });
      const confirmation = dialog.getByLabel("Your administrator password", { exact: true });
      await confirmation.fill("wrong");
      await button("Remove member").click();
      await visible(dialog.getByRole("alert"));
      await confirmation.fill(password);
      await button("Remove member").click();
      await remove.waitFor({ state: "detached" });
    }
  } else if (phase === "security") {
    const input = name => page.getByLabel(name, { exact: true });
    await page.goto(origin + "/settings");
    await button("My account").click();
    await button("Set up authenticator").click();
    await input("Confirm your password").fill("__PASSWORD__");
    await button("Set up authenticator").click();
    await visible(page.getByRole("img", { name: "Authenticator setup QR code" }));
    await input("Confirm your password").fill("__PASSWORD__");
    await input("Authenticator code").fill("__OTP__");
    await button("Enable verification").click();
    const list = page.getByRole("list", { name: "Backup codes" }).locator("li");
    const first = await list.first().innerText();
    if (await list.count() !== 8) throw Error("Missing backup codes");
    await button("Hide backup codes").click();
    await button("Sign out").click();
    await input("Email address").fill("sam@example.org");
    await input("Password").fill("__PASSWORD__");
    await button("Sign in").click();
    await button("Use another account").click();
    if (await input("Password").inputValue() || await input("Email address").inputValue() ||
        await input("Verification code").count()) throw Error("Stale login details");
    await input("Email address").fill("sam@example.org");
    await input("Password").fill("__PASSWORD__");
    await button("Sign in").click();
    await input("Verification code").fill(first);
    await button("Sign in").click();
    await page.waitForURL(origin + "/agents");
  } else if (phase === "local") {
    const marker = await page.evaluate(() => {
      for (const key of ["access_token", "refresh_token"]) {
        if (localStorage.getItem(key) || sessionStorage.getItem(key)) throw Error("Bearer credential in storage");
      }
      return localStorage.getItem("workbench_session");
    });
    await page.goto(origin + "/models");
    await visible(page.getByText("Local only. Upload a complete GGUF file to install it."));
    if (!marker || await page.evaluate(() => localStorage.getItem("workbench_session")) === marker) {
      throw Error("Session did not rotate");
    }
    if (await button("Hugging Face Hub").isEnabled()) throw Error("Downloads enabled");
    await page.getByRole("button", { name: /^Local only/ }).click();
    await visible(page.getByText(/Web tools, hosted connectors and model downloads are disabled/));
    await page.goto(origin + "/connections");
    await visible(page.getByText(/Local only. Hosted access is paused/));
    for (const tab of ["Gmail", "Drive & Docs", "Teams"]) {
      await button(tab).click();
      await visible(button("Disconnect"));
      if (await page.getByRole("combobox", { name: "Agent", exact: true }).count()) {
        throw Error("Hosted permission editor still visible");
      }
    }
  } else if (phase === "retry" || phase === "reauthorize") {
    await button("Check access").click();
    await visible(row.getByText(phase === "retry" ? /Wait a moment/ : /Authorization failed/));
    if (await row.getByText(/Fixture error/).count()) throw Error("Provider message leaked");
  } else {
    await page.setViewportSize({ width: 390, height: 844 });
    await button("Check access").click();
    await visible(row.getByText(/1 of 1 unavailable/));
    await visible(row.getByText(/Next run/));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) {
      throw Error("Horizontal overflow");
    }
    await revoke();
    await page.goto(origin + "__RUN__");
    const facts = page.getByRole("region", { name: "Execution details" });
    await visible(facts.getByText("fixture.gguf", { exact: true }));
    await visible(facts.getByText("Recurring schedule"));
    await visible(page.getByRole("alert").filter({ hasText: /could not be saved or linked/ }));
    await facts.getByText(/Instruction revision/).click();
    await visible(facts.getByText(/^[0-9a-f]{64}$/));
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error("Run overflow");
    const message = page.getByRole("link", { name: /S1234567890.*Open in Slack/ });
    await visible(message);
    if (await message.getAttribute("href") !== "https://studio.slack.com/archives/C01234567/p1234567890123456") {
      throw Error("Incorrect Slack citation");
    }
    const pull = page.getByRole("link", { name: /workbench#8 · Pull request/ });
    await visible(pull);
    if (await pull.getAttribute("href") !== "https://github.com/studio/workbench/pull/8") {
      throw Error("Incorrect GitHub citation");
    }
    const event = page.getByRole("link", { name: /2026-03-08 C1.1 · Open event/ });
    await visible(event);
    if (await event.getAttribute("href") !== "https://calendar.google.com/calendar/event?eid=TOKEN") {
      throw Error("Incorrect Calendar citation");
    }
    await page.setViewportSize({ width: 1366, height: 945 });
    await page.route("**/agents/*/run/stream", route => route.fulfill({
      contentType: "text/event-stream",
      headers: { "Access-Control-Allow-Origin": origin },
      body: "data: " + JSON.stringify({
        type: "error", status: "history_failed", error: "History save unconfirmed.",
        response: "Keep this synthetic answer."
      }) + "\n\ndata: [DONE]\n\n"
    }));
    await page.getByRole("link", { name: "Open agent" }).click();
    await page.getByPlaceholder(/Optional: Enter extra task/).press("Control+Enter");
    await visible(page.getByText(/Keep this synthetic answer/));
    if (await page.getByText("Completed", { exact: true }).count()) throw Error("False success");
    await page.unroute("**/agents/*/run/stream");
    const prompt = page.getByPlaceholder(/Optional: Enter extra task/);
    await prompt.fill("Stop the simulated model");
    await prompt.press("Control+Enter");
    await button("Stop run").click();
    const status = page.getByRole("status", { name: "Run status" });
    await visible(status.getByText("Cancelled", { exact: true }));

    // Lose the terminal frame and reload while waiting for an existing saved result.
    let starts = 0;
    await page.route("**/agents/*/run/stream", route => {
      starts++;
      return route.fulfill({
        contentType: "text/event-stream", headers: { "Access-Control-Allow-Origin": origin },
        body: 'data: {"type":"agent_started","execution_id":"__EXECUTION__"}\n\ndata: [DONE]\n\n'
      });
    });
    await page.route("**/agents/*/executions/__EXECUTION__", route => route.fulfill({
      headers: { "Access-Control-Allow-Origin": origin },
      json: { execution_id: "__EXECUTION__", status: "running", action_id: null }
    }));
    await prompt.press("Control+Enter");
    await visible(status.getByText(/Run still active/));
    await page.unroute("**/agents/*/executions/__EXECUTION__");
    await page.reload();
    const savedRun = status.getByRole("link", { name: /View saved run/ });
    await visible(savedRun);
    if (starts !== 1 || await savedRun.getAttribute("href") !== "__SEARCH_RUN__") {
      throw Error("Disconnect recovery repeated dispatch or selected another run");
    }
    await savedRun.click();
    await page.waitForURL(origin + "__SEARCH_RUN__");

    const input = tab => tab.getByPlaceholder(/Message the AI model/);
    const submit = async (tab, text) => {
      await input(tab).fill(text);
      await input(tab).press("Enter");
    };
    await page.goto(origin + "/chat");
    await submit(page, "First question");
    await visible(page.getByText("Answer to First question", { exact: true }));
    const second = await page.context().newPage();
    second.setDefaultTimeout(8000);
    try {
      await second.route("**/*", route => {
        const url = new URL(route.request().url());
        if (url.origin === origin) return route.continue();
        if (["http://localhost:8000", "http://127.0.0.1:8000"].includes(url.origin)) {
          return route.continue({ url: "http://127.0.0.1:__API__" + url.pathname + url.search });
        }
        return route.abort();
      });
      await second.goto(origin + "/chat");
      await visible(second.getByText("Answer to First question", { exact: true }));
      await submit(second, "Next question");
      await visible(second.getByText("Answer to Next question", { exact: true }));
      await submit(page, "My draft");
      await visible(page.getByText(/This conversation has changed/));
      if (await input(page).inputValue() !== "My draft") throw Error("Stale tab lost its draft");
      await input(page).press("Enter");
      await visible(page.getByText("Answer to My draft", { exact: true }));
    } finally {
      await second.close();
    }
    await submit(page, "Partial reply");
    await visible(page.getByText("Interrupted reply", { exact: true }));
    await page.reload();
    await visible(page.getByText("The first draft", { exact: true }));
    await visible(page.getByText("Interrupted reply", { exact: true }));

    // Commit the request but lose the response and first reconciliation read.
    let originalId;
    await page.route("**/chat/*/stream", async route => {
      const request = route.request();
      const url = new URL(request.url());
      const id = request.postDataJSON().turn_id;
      if (originalId) {
        if (originalId !== id) throw Error("Retry changed the turn ID");
        return route.fallback();
      }
      originalId = id;
      const result = await route.fetch({ url: "http://127.0.0.1:__API__" + url.pathname });
      if (!result.ok()) throw Error("Failed to save fixture chat");
      await page.route("**/chat/*", denied => denied.abort(), { times: 1 });
      await route.abort();
    });
    await submit(page, "Recover me");
    await button("Retry same request").click();
    await visible(page.getByText("Answer to Recover me", { exact: true }));
    if (await page.getByText("Recover me", { exact: true }).count() !== 1) throw Error("Duplicate submission");
    await page.unroute("**/chat/*/stream");

    await page.goto(origin + "/outputs");
    const run = "Run " + "__EXECUTION__".slice(0, 8);
    const outputRun = page.getByRole("link", { name: run + " for summary.md" });
    await visible(outputRun);
    if (await outputRun.getAttribute("href") !== "__SEARCH_RUN__") throw Error("Wrong output run");
    await page.getByLabel("Search outputs").fill("no_matching_file");
    await visible(page.getByRole("status").filter({ hasText: "No results" }));
    await page.getByLabel("Search outputs").fill("summary.md");
    await visible(outputRun);
    await button("Cards").click();
    await page.setViewportSize({ width: 390, height: 844 });
    await visible(outputRun);
    await button("Delete summary.md (" + run + ")").click();
    await visible(page.getByText("Permanently delete “summary.md” (" + run + ")? This cannot be undone."));
    await button("Cancel").click();
    await outputRun.click();
    await page.waitForURL(origin + "__SEARCH_RUN__");
    await visible(button("[D1:L2] Launch plan.md"));
    const timeline = page.getByRole("region", { name: "Run timeline" });
    await visible(timeline.getByText("Succeeded · 42 ms"));
    await visible(button("Copy result"));
    await button("View tool traces").click();
    await visible(page.locator("pre").filter({ hasText: "document_sources" }));
    await button("Hide tool traces").click();
    await page.getByRole("link", { name: "All runs", exact: true }).click();
    const history = page.getByRole("region", { name: "Run history" });
    const monitor = page.getByRole("region", { name: "Live activity" });
    const noOverflow = async label => {
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error(label + " overflow");
    };
    await visible(monitor.getByRole("status").filter({ hasText: /Shared limit/ }));
    await visible(history.getByRole("status").filter({ hasText: /1–15 of/ }));
    await page.getByLabel("Color theme").selectOption("dark");
    await page.locator("html.dark").waitFor();
    await noOverflow("Mobile history");
    await page.setViewportSize({ width: 1366, height: 945 });
    await button("Next page").focus();
    await page.keyboard.press("Enter");
    await visible(history.getByRole("status").filter({ hasText: /16–/ }));
    if (!(await button("Next page").evaluate(el => document.activeElement === el))) throw Error("Pager lost focus");
    await page.getByLabel("Run outcome").selectOption("output_failed");
    await visible(history.getByRole("status").filter({ hasText: /1–1 of 1/ }));
    await page.evaluate(() => { document.documentElement.style.zoom = "200%"; });
    await noOverflow("Zoomed history");
    await page.evaluate(() => { document.documentElement.style.zoom = ""; });
    await page.getByLabel("Color theme").selectOption("light");
    await page.locator("html.light").waitFor();
    await noOverflow("Desktop history");
    await history.getByRole("link").press("Enter");
    await page.waitForURL(origin + "__RUN__");
    await visible(timeline.getByText(/calendar_agenda/));
    const agentPath = "__RUN__".split("/runs/")[0];
    await page.goto(origin + agentPath + "?tab=actions");
    await visible(history.getByRole("status").filter({ hasText: /1–15 of/ }));
    await page.goto(origin + agentPath + "?tab=config");
    const rule = page.getByLabel("Schedule expression (UTC)");
    await rule.fill("Every 1 day at 11:25");
    await page.getByLabel("Preview time zone").selectOption("America/New_York");
    await visible(page.getByText(/11:25 UTC/).first());
    if (await rule.inputValue() !== "Every 1 day at 11:25") throw Error("Preview changed UTC schedule");
    await rule.fill("Every day");
    await visible(page.getByText(/Check the UTC date/));
    await page.goto(origin + "/agents/new");
    await visible(page.getByLabel("Preview time zone"));
    await page.getByLabel("Preview time zone").selectOption("UTC");
    await visible(page.locator("time").first());
  }
  return "passed " + phase;
}
