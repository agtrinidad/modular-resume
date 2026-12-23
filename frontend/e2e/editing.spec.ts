import { expect, test } from "@playwright/test";
import { expectAccessible, file, line, mock, openSample, savedStatus } from "./helpers";

const errors: string[] = [];
test.beforeEach(({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    // Chromium logs every refused request; the tests below cause some on purpose.
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) errors.push(message.text());
  });
});
test.afterEach(() => expect(errors).toEqual([]));

const FIRST = "Built a weekly dashboard in SQL and Tableau that 14 caseworkers use to plan visits";

test("imports a file, reviews it, edits it and exports a PDF", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles(file("rowan.pdf"));
  await expect(page.getByRole("heading", { level: 1, name: "Review the import" })).toBeVisible();
  await expect(page.getByText("Check this", { exact: true })).toHaveCount(3);
  expect(await mock(page, (s) => s.library.size)).toBe(0);
  const unplaced = page.locator(".unassigned", { hasText: "Volunteer tax preparer" });
  await unplaced.getByLabel("Place into").selectOption({ label: "Experience: as a new entry" });
  await unplaced.getByRole("button", { name: /^Place line/ }).click();
  await page.getByRole("button", { name: /^Leave out line: References/ }).click();
  await expect(page.getByText("Every line is placed or left out.")).toBeVisible();
  await page.getByRole("button", { name: "Save to library and open" }).click();
  await expect(page.getByRole("heading", { name: "Volunteer tax preparer, winter 2023" })).toBeVisible();

  await line(page, "Bullet 1").first().fill("Built a dashboard 14 caseworkers use");
  await expect(page.getByText("Edited here")).toHaveCount(1);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  await page.getByLabel("Company (optional)").fill("Acme");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export PDF" }).click();
  expect((await download).suggestedFilename()).toBe("Rowan-Okafor-Lind-resume-Acme.pdf");
  // Export waits for the save, so the edit is in the file even without an idle pause.
  const order = await mock(page, (s) => s.log.filter((l) => l.startsWith("PUT") || l.endsWith("/export")));
  expect(order.map((l) => l.split(" ")[0])).toEqual(["PUT", "POST"]);
  await page.getByRole("button", { name: "Check it still reproduces" }).click();
  await expect(page.getByText("renders the same today")).toBeVisible();
});

test("trusting the import saves it in one step", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles(file("rowan.docx"));
  await page.getByRole("button", { name: "Save to library and open" }).click();
  await expect(page.getByRole("heading", { name: "Marlowe Community Library, Outreach Coordinator" })).toBeVisible();
});

test("reorders bullets, sections and entries by keyboard", async ({ page }) => {
  await openSample(page);
  await page.getByRole("button", { name: `Reorder ${FIRST}` }).focus();
  await page.keyboard.press("Space");
  await expect(page.getByText(/^Holding Built a weekly.*position 1 of 3/)).toBeAttached();
  await page.waitForTimeout(100);
  await page.keyboard.press("ArrowDown");
  await expect(page.getByText(/^Holding Built a weekly.*position 2 of 3/)).toBeAttached();
  await page.keyboard.press("Space");
  await expect(line(page, "Bullet 2").first()).toHaveValue(FIRST);

  await page.getByRole("button", { name: "More for section Education" }).press("Enter");
  await page.getByRole("button", { name: "Move down" }).press("Enter");
  await expect(page.locator(".section-card h2").nth(2)).toHaveText("Education");
  await expect(page.getByRole("button", { name: "Move down" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".section-card h2").nth(3)).toHaveText("Education");
});

test("reorders by dragging", async ({ page }) => {
  await openSample(page);
  const from = page.getByRole("button", { name: `Reorder ${FIRST}` });
  await from.scrollIntoViewIfNeeded();
  const a = (await from.boundingBox())!;
  const b = (await page.getByRole("button", { name: /^Reorder Interviewed/ }).boundingBox())!;
  await page.mouse.move(a.x + 20, a.y + 20);
  await page.mouse.down();
  await page.mouse.move(b.x + 20, b.y + 40, { steps: 8 });
  await page.mouse.up();
  await expect(line(page, "Bullet 2").first()).toHaveValue(FIRST);
});

test("undo and redo cover typing, and a second document sees shared updates", async ({ page }) => {
  await openSample(page);
  const bullet = line(page, "Bullet 1").first();
  await bullet.click();
  await bullet.press("Control+End");
  await page.keyboard.type(" weekly");
  await expect(bullet).toHaveValue(`${FIRST} weekly`);
  await page.keyboard.press("Control+z");
  await expect(bullet).toHaveValue(FIRST);
  await expect(page.getByText("Edited here")).toHaveCount(0);
  await page.keyboard.press("Control+Shift+z");
  await expect(bullet).toHaveValue(`${FIRST} weekly`);
  await expect(savedStatus(page)).toHaveText("Saved");

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("button", { name: "Duplicate Sample resume" }).click();
  await page.getByRole("link", { name: "Sample resume", exact: true }).click();
  await page.getByRole("button", { name: "More for bullet 1" }).first().click();
  await page.getByRole("button", { name: "Update everywhere (used in 2)" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("This changes 1 document:");
  await expect(dialog).toContainText("keep their own text:Sample resume (copy)");
  await dialog.getByRole("button", { name: "Update 1 document" }).click();
  await expect(page.getByText("Updated in 1 document. 1 other keeps its own text")).toBeVisible();
  await expect(page.getByText("Edited here")).toHaveCount(0);
  await expect(bullet).toHaveValue(`${FIRST} weekly`);

  // The copy was edited before the update, so it keeps its text and says the shared text moved on.
  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("link", { name: "Sample resume (copy)", exact: true }).click();
  await expect(page.getByText("The shared text changed since you edited this")).toBeVisible();
  await page.getByRole("button", { name: "Use the shared text" }).click();
  await expect(page.getByText("Edited here")).toHaveCount(0);
});

test("asks before changing a fact", async ({ page }) => {
  await openSample(page);
  const entry = page.locator(".entry-card", { hasText: "Fernhill Housing Trust" });
  await entry.getByText("Edit entry details").click();
  await entry.getByLabel("Title").fill("Senior Analyst");
  await entry.getByLabel("Location").focus();
  const dialog = page.getByRole("dialog", { name: "Change a fact in this document?" });
  await expect(dialog).toContainText("Senior Analyst");
  await dialog.getByRole("button", { name: "Go back to the library version" }).click();
  await expect(entry.getByLabel("Title")).toHaveValue("Program Analyst");
  await entry.getByLabel("Title").fill("Senior Analyst");
  await entry.getByLabel("Location").focus();
  await dialog.getByRole("button", { name: "Yes, change it here" }).click();
  await expect(entry.getByRole("heading", { level: 3 })).toHaveText("Fernhill Housing Trust, Senior Analyst");
  await expect(savedStatus(page)).toHaveText("Saved");
});

test("a correction can go to every document in one step", async ({ page }) => {
  await openSample(page);
  const entry = page.locator(".entry-card", { hasText: "Fernhill Housing Trust" });
  await entry.getByRole("button", { name: /^Change dates/ }).click();
  await expect(entry.getByLabel("Start year")).toBeFocused();
  await page.keyboard.press("Control+a");
  await page.keyboard.type("2023");
  await entry.getByLabel("Location").focus();
  await page.getByRole("dialog").getByRole("button", { name: "Change it everywhere" }).click();
  await expect(page.getByText("Updated in 1 document")).toBeVisible();
  await expect(entry.getByText("Shared").first()).toBeVisible();
  const years = await mock(page, (s) =>
    [...s.library.values()].flatMap((i) => (i.content.kind === "entry" && i.content.organization.startsWith("Fernhill") ? [i.content.dates?.start?.year] : [])),
  );
  expect(years).toEqual([2023]);
});

test("a fact still being typed is not lost by leaving", async ({ page }) => {
  await openSample(page);
  const entry = page.locator(".entry-card", { hasText: "Fernhill Housing Trust" });
  await entry.getByText("Edit entry details").click();
  await entry.getByLabel("Title").fill("Senior Analyst");
  await expect(savedStatus(page)).toHaveText("Unsaved changes");
  const asked = page.waitForEvent("dialog").then(async (d) => (await d.dismiss(), d.type()));
  // Dismissing keeps the page open, which Playwright reports as a failed reload.
  await page.reload({ timeout: 1500 }).catch(() => undefined);
  expect(await asked).toBe("beforeunload");
  // The Back button moves no focus, so only the leave guard can catch it.
  await page.evaluate(() => { globalThis.location.hash = "/library"; });
  await page.getByRole("dialog").getByRole("button", { name: "Yes, change it here" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Library" })).toBeVisible();
  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("link", { name: "Sample resume", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Fernhill Housing Trust, Senior Analyst" })).toBeVisible();
});

test("update everywhere refuses when another window saved first", async ({ page }) => {
  await openSample(page);
  await line(page, "Bullet 1").first().fill("Mine with 1 number");
  await expect(savedStatus(page)).toHaveText("Saved");
  await mock(page, (s) => s.editElsewhere([...s.documents.keys()][0]!));
  await page.getByRole("button", { name: "More for bullet 1" }).first().click();
  await page.getByRole("button", { name: "Update everywhere (used in 1)" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Update 1 document" }).click();
  await expect(page.getByText(/^Not updated: This was changed somewhere else/)).toBeVisible();
  expect(await mock(page, (s) => [...s.library.values()].some((i) => i.content.kind === "bullet" && i.content.text.startsWith("Mine")))).toBe(false);
});

test("clicking the page opens the field that printed the text", async ({ page }) => {
  await openSample(page);
  const click = async (text: string) => {
    const spot = await page.evaluate(async (wanted) => {
      const image = document.querySelector<HTMLImageElement>("img.paper")!;
      const svg = new DOMParser().parseFromString(await (await fetch(image.src)).text(), "image/svg+xml").documentElement;
      const found = [...svg.querySelectorAll("text")].find((t) => t.textContent!.startsWith(wanted))!;
      const scale = image.getBoundingClientRect().width / Number(svg.getAttribute("width"));
      return { x: (Number(found.getAttribute("x")) + (found.getAttribute("text-anchor") === "end" ? -20 : 10)) * scale, y: (Number(found.getAttribute("y")) - 3) * scale };
    }, text);
    await page.locator("img.paper").first().click({ position: spot });
  };
  await click("Built a weekly");
  await expect(line(page, "Bullet 1").first()).toBeFocused();
  await click("June 2024");
  await expect(page.locator("input:focus")).toHaveAttribute("data-field", "dates");
  await page.getByRole("button", { name: "Skills", exact: true }).first().click();
  await click("Rowan Okafor");
  await expect(page.locator("input:focus")).toHaveValue("Rowan Okafor-Lind");
  await click("EXPERIENCE");
  await expect(page.locator(".section-head button:focus")).toHaveText("Experience");
});

test("Enter adds a bullet below, and Backspace removes an empty one", async ({ page }) => {
  await openSample(page);
  const entry = page.locator(".entry-card", { hasText: "Fernhill Housing Trust" });
  await line(entry, "Bullet 1").press("Enter");
  await page.keyboard.type("Second of 4");
  await page.keyboard.press("Enter");
  await expect(line(entry, "Bullet 2")).toHaveValue("Second of 4");
  await page.keyboard.type("Third of 5");
  await page.keyboard.press("Enter");
  await expect(line(entry, "Bullet 3")).toHaveValue("Third of 5");
  await page.keyboard.press("Escape");
  await expect(line(entry, "Bullet 3")).toBeFocused();
  await line(entry, "Bullet 3").fill("");
  await expect(entry.getByText("Empty, so it is not printed")).toBeVisible();
  await page.keyboard.press("Backspace");
  await expect(line(entry, "Bullet 5")).toHaveCount(0);
  await expect(line(entry, "Bullet 2")).toBeFocused();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(line(entry, "Bullet 5")).toHaveCount(1);
});

test("small windows keep the view buttons in reach and each view's place", async ({ page }) => {
  await page.setViewportSize({ width: 720, height: 450 });
  await openSample(page);
  const views = page.getByRole("group", { name: "Show" });
  await line(page, "Bullet 2").first().focus();
  await page.waitForTimeout(100);
  const before = await page.evaluate(() => scrollY);
  expect(before).toBeGreaterThan(300);
  await views.getByRole("button", { name: "Page" }).click();
  await expect(page.locator("img.paper").first()).toBeInViewport();
  await views.getByRole("button", { name: "Edit" }).click();
  expect(await page.evaluate(() => scrollY)).toBe(before);
});

test("recovers from a failed save and from a conflict", async ({ page }) => {
  await openSample(page);
  const bullet = line(page, "Bullet 1").first();
  await mock(page, (s) => s.failNext("^PUT /api/documents", 500, "The disk is full"));
  await bullet.fill("First edit with 1 number");
  await expect(page.getByText("Your changes are not saved: The disk is full")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(savedStatus(page)).toHaveText("Saved");

  await mock(page, (s) => s.editElsewhere([...s.documents.keys()][0]!));
  await bullet.fill("Second edit with 2 numbers");
  await page.getByRole("button", { name: "Keep mine" }).click();
  await expect(savedStatus(page)).toHaveText("Saved");

  await mock(page, (s) => s.editElsewhere([...s.documents.keys()][0]!));
  await bullet.fill("Third edit");
  await page.getByRole("button", { name: "Reload the other version" }).click();
  await expect(page.getByLabel(/^Document name/)).toHaveValue("Changed in another window");
  await expect(line(page, "Bullet 1").first()).toHaveValue("Second edit with 2 numbers");
});

test("stops before leaving with work that cannot be saved", async ({ page }) => {
  await openSample(page);
  await mock(page, (s) => s.failNext("^PUT", 500, "The disk is full"));
  await line(page, "Bullet 1").first().fill("Unsaved");
  await page.getByRole("link", { name: "Library" }).click();
  const dialog = page.getByRole("dialog", { name: "Leave without saving?" });
  await dialog.getByRole("button", { name: "Stay here" }).click();
  await expect(line(page, "Bullet 1").first()).toHaveValue("Unsaved");
  expect(page.url()).toContain("/documents/");
});

test("adds, moves, hides and removes content", async ({ page }) => {
  await openSample(page);
  const fernhill = page.locator(".entry-card", { hasText: "Fernhill Housing Trust" });
  await fernhill.getByRole("button", { name: /^New bullet in/ }).click();
  await page.keyboard.type("Trained 4 colleagues");
  await page.keyboard.press("Enter");
  await expect(line(fernhill, "Bullet 4")).toHaveValue("Trained 4 colleagues");
  await expect(fernhill.getByLabel("New bullet", { exact: true })).toHaveValue("");
  await page.keyboard.press("Escape");

  await page.getByLabel("Section title").fill("Selected work");
  await page.getByLabel("What it holds").selectOption("bullets");
  await page.getByRole("button", { name: "Add section" }).click();
  await fernhill.getByRole("button", { name: "More for bullet 4" }).click();
  await fernhill.getByLabel("Move to").selectOption({ label: "Selected work" });
  await fernhill.getByRole("button", { name: "Move", exact: true }).click();
  const section = page.locator(".section-card", { has: page.getByRole("heading", { name: "Selected work" }) });
  await expect(line(section, "Bullet 1")).toHaveValue("Trained 4 colleagues");
  await section.getByRole("button", { name: "More for bullet 1" }).click();
  await expect(section.getByLabel("Print where it happened")).toBeChecked();
  await section.getByRole("button", { name: "Hide bullet 1" }).click();
  await expect(section.getByText("Hidden", { exact: true })).toBeVisible();
  await section.getByRole("button", { name: "Remove from this document" }).last().click();
  await expect(line(section, "Bullet 1")).toHaveCount(0);

  await section.getByRole("button", { name: /^Add from library/ }).click();
  await page.getByLabel("Search text and tags").fill("trained 4");
  await page.getByRole("button", { name: "Add Trained 4 colleagues" }).click();
  await page.getByRole("button", { name: "Close" }).click();
  await expect(line(section, "Bullet 1")).toHaveValue("Trained 4 colleagues");

  await page.getByRole("button", { name: "New entry in Projects" }).click();
  await page.getByRole("dialog").getByLabel("Title").fill("Garden survey");
  await page.getByRole("button", { name: "Add to library and this document" }).click();
  await expect(page.getByRole("heading", { name: "Garden survey" })).toBeVisible();
});

test("keeps alternate wordings out of the way until there are two", async ({ page }) => {
  await openSample(page);
  await expect(page.getByLabel("Wording")).toHaveCount(0);
  await page.getByRole("button", { name: "More for bullet 1" }).first().click();
  await page.getByRole("button", { name: "Save as another wording" }).click();
  await page.getByLabel("New wording").fill("Gave 14 caseworkers a weekly dashboard");
  await page.getByRole("button", { name: "Save and use this wording" }).click();
  await expect(line(page, "Bullet 1").first()).toHaveValue("Gave 14 caseworkers a weekly dashboard");
  await page.getByLabel("Wording").selectOption({ index: 0 });
  await expect(line(page, "Bullet 1").first()).toHaveValue(FIRST);
});

test("lays out, fits and keeps the last page when the preview fails", async ({ page }) => {
  await openSample(page);
  await page.getByRole("button", { name: "Layout", exact: true }).click();
  await page.getByLabel("Font size (pt)").fill("13");
  await page.getByLabel("Space between sections (pt)").fill("24");
  await page.getByLabel("Space between entries (pt)").fill("24");
  await page.getByLabel("Line spacing (times)").fill("1.5");
  await expect(page.getByText(/Over by \d+ lines?/)).toBeVisible();
  await page.getByLabel("Line spacing (times)").fill("9");
  await expect(page.getByText("Enter a number from 0.9 to 1.5. Now using 1.5.")).toBeVisible();
  await page.getByRole("button", { name: "Fit to 1 page" }).click();
  await expect(page.getByText(/Side margins 0.5 to 0.4 in/)).toBeVisible();
  await expect(page.getByLabel("Side margins (in)")).toHaveValue("0.4");
  const hide = page.getByRole("button", { name: /^Hide bullet: / });
  if (await hide.count()) {
    await hide.first().click();
    await expect(hide.first()).toBeDisabled();
    await page.getByRole("button", { name: "Undo" }).click();
  }
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByLabel("Side margins (in)")).toHaveValue("0.5");

  await page.getByLabel("Name for this format").fill("Large print");
  await page.getByRole("button", { name: "Save this format" }).click();
  await page.getByLabel("Font size (pt)").fill("9");
  await page.getByRole("button", { name: "Apply format Large print" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Apply \d+ changes?$/ }).click();
  await expect(page.getByLabel("Font size (pt)")).toHaveValue("13");

  await mock(page, (s) => s.failNext("preview", 500, "The page could not be drawn"));
  await page.getByLabel("Paper").selectOption("a4");
  await expect(page.getByText("The page could not be drawn")).toBeVisible();
  await expect(page.locator("img.paper").first()).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("The page could not be drawn")).toHaveCount(0);
});

test("a check leads to its field, and can be dismissed and restored", async ({ page }) => {
  await openSample(page);
  const checks = page.getByRole("region", { name: "Checks" });
  await page.locator(".section-head").getByRole("button", { name: "Experience", exact: true }).click();
  await checks.getByRole("button", { name: "This bullet has no number", exact: true }).click();
  await expect(page.locator("textarea:focus")).toHaveValue(/^Wrote the grant application/);
  await checks.getByRole("button", { name: "Three Rivers University has no start date", exact: true }).click();
  await expect(page.locator("input:focus")).toHaveAttribute("data-field", "dates");
  await checks.getByRole("button", { name: "Dismiss: This bullet has no number" }).click();
  await checks.getByLabel("Reason (optional)").fill("The amount is private");
  await checks.getByRole("button", { name: "Dismiss", exact: true }).click();
  await expect(checks.getByText("4 open")).toBeVisible();
  await checks.getByText("Dismissed (1)").click();
  await checks.getByRole("button", { name: "Restore this check" }).click();
  await expect(checks.getByText("5 open")).toBeVisible();
});

test("copies for AI exactly what it shows", async ({ page }) => {
  await openSample(page);
  await page.getByRole("button", { name: "Copy for AI" }).click();
  const text = page.getByLabel("Exactly what will be copied");
  await expect(text).toHaveValue(/Fernhill/);
  await expect(text).not.toHaveValue(/rowan@example.com/);
  await expect(page.getByText(/^Left out: name, email/)).toBeVisible();
  await expectAccessible(page);
  await page.getByLabel("Include my contact details").check();
  await expect(text).toHaveValue(/rowan@example.com/);
  await page.getByRole("button", { name: "Copy this text" }).click();
  await expect(page.getByText("Copied", { exact: true })).toBeVisible();
  const lines = (value: string) => value.replaceAll("\r\n", "\n");
  expect(lines(await page.evaluate(() => navigator.clipboard.readText()))).toBe(lines(await text.inputValue()));
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Copy for AI" })).toBeFocused();
});
