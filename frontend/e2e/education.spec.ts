import { expect, test, type Page } from "@playwright/test";
import { expectAccessible, expectNoOverflow, file, mock, openSample, savedStatus } from "./helpers";

const errors: string[] = [];
test.beforeEach(({ page }) => {
  errors.length = 0;
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) errors.push(message.text());
  });
});
test.afterEach(() => expect(errors).toEqual([]));

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const card = (page: Page, school: string) => page.locator(".entry-card", { hasText: school });
const field = (page: Page, name: string) => page.getByRole("textbox", { name, exact: true });

/** A degree with a minor and a GPA, added through the form. */
async function addDegree(page: Page) {
  await button(page, "New entry in Education").click();
  const form = page.getByRole("dialog");
  await form.getByLabel("School").fill("Oak College");
  await form.getByLabel("Degree or program").fill("Bachelor of Arts");
  await form.getByRole("textbox", { name: "Major" }).fill("Economics");
  await form.getByLabel("End year").fill("2025");
  await button(page, "Add minor").click();
  await expect(form.getByRole("textbox", { name: "Minor" })).toBeFocused();
  await page.keyboard.type("Psychology");
  await button(page, "Add GPA").click();
  await page.keyboard.type("3.8");
  await expect(form.getByText("Add the scale, such as 3.8/4.0")).toBeVisible();
  await page.keyboard.type("/4.0");
  await expect(form.getByText("Add the scale, such as 3.8/4.0")).toHaveCount(0);
  await button(page, "Add to library and this document").click();
  await expect(form).toHaveCount(0);
}
const open = (page: Page, school: string) => card(page, school).getByText("Edit entry details").click();

test("a new entry under Education opens the education form", async ({ page }) => {
  await openSample(page);
  await button(page, "New entry in Education").click();
  const form = page.getByRole("dialog");
  for (const name of ["Finished", "Still studying", "Left before finishing"]) await expect(form.getByLabel(name)).not.toBeChecked();
  await form.getByLabel("School").fill("Oak College");
  // Nothing about a degree is required.
  await expect(button(page, "Add to library and this document")).toBeEnabled();
  await form.getByLabel("Degree or program").fill("Bachelor of Arts");
  await form.getByLabel("End year").fill("2025");
  const prints = form.getByRole("group", { name: "Prints as" });
  await form.getByLabel("Still studying").check();
  await expect(prints).toContainText("Expected 2025");
  await form.getByLabel("Left before finishing").check();
  await expect(prints).toContainText("Coursework toward Bachelor of Arts");
  await expect(prints).toContainText("Until 2025");
  await form.getByLabel("Studies toward Bachelor of Arts").check();
  await expect(prints).toContainText("Studies toward Bachelor of Arts");
  await form.getByLabel("My own words").check();
  await form.getByLabel("Your words").fill("Two years of [degree]");
  await expect(prints).toContainText("Two years of Bachelor of Arts");
  await button(page, "Clear this choice").click();
  await expect(prints).not.toContainText("Two years");
  await form.getByLabel("Still studying").check();
  // An added line that stays empty leaves no trace.
  await button(page, "Add thesis").click();
  await button(page, "Add to library and this document").click();
  await expect(form).toHaveCount(0);
  const saved = await mock(page, (s) => [...s.library.values()].map((i) => i.content).find((c) => c.kind === "entry" && c.organization === "Oak College"));
  expect(saved).toMatchObject({ category: "education", status: "expected", study: [] });
  await button(page, "New entry in Experience").click();
  await expect(form.getByLabel("Organization")).toBeVisible();
  await expect(form.getByText("Did you finish?")).toHaveCount(0);
});

test("an entry added on the import screen gets the form of its section", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles(file("rowan.pdf"));
  const section = page.getByRole("region", { name: "Education", exact: true });
  await expect(section).toBeVisible();
  const schools = await section.getByLabel("School").count();
  await button(page, "Add entry to Education").click();
  await expect(section.getByLabel("School")).toHaveCount(schools + 1);
  await button(page, "Add entry to Experience").click();
  await expect(section.getByLabel("School")).toHaveCount(schools + 1);
});

test("parts of a degree can be labelled, moved, marked in progress and removed by keyboard", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  const prints = entry.getByRole("group", { name: "Prints as" });
  await expect(prints).toHaveText(/Major in Economics\s*Minor in Psychology\s*GPA: 3.8\/4.0/);
  await button(page, "More for minor").press("Enter");
  await button(page, "Move down").press("Enter");
  await expect(prints).toHaveText(/GPA: 3.8\/4.0\s*Minor in Psychology/);
  await entry.getByLabel("In progress").press("Space");
  await expect(prints).toContainText("Minor in Psychology (in progress)");
  await entry.getByLabel("Your own label (optional)").fill("Track");
  await expect(prints).toContainText("Track: Psychology (in progress)");
  await button(page, "Remove minor").press("Enter");
  await expect(prints).not.toContainText("Psychology");
});

test("hides a minor here only, says so, and keeps it through a review and an update everywhere", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  await button(page, "Hide minor in this document").click();
  await expect(entry.getByText("Hidden here: Minor in Psychology")).toBeVisible();
  await expect(entry.getByText("Shared", { exact: true })).toBeVisible();
  await expect(entry.getByRole("group", { name: "Prints as" })).not.toContainText("Psychology");
  await expect(savedStatus(page)).toHaveText("Saved");

  // The reply does not mention the minor, because the copied text never had it.
  await mock(page, (server) => {
    const [doc] = [...server.documents.values()];
    const placed = doc!.sections!.flatMap((s) => s.items ?? []).find((i) => (i.hidden_parts ?? []).length > 0)!;
    const content = server.library.get(placed.library_id)!.content;
    if (content.kind !== "entry") throw new Error("expected an entry");
    const value = content.study!.filter((p) => p.kind !== "minor").map((p) => (p.kind === "major" ? { ...p, text: "Applied economics" } : p));
    const base = { item_id: placed.id!, label: "Oak College", exported: "", suspicious: "", changed_since_export: false, highlights: [], preselected: false, is_fact: true, parts: [] };
    server.tailoring.review = {
      changes: [
        { ...base, field: "study", before: "raw", after: "raw", value: value as never },
        { ...base, field: "status", before: "not_stated", after: "expected", value: "expected" },
      ],
      unplaced: [], not_returned: [], unchanged: 5, matched_by_marker: true, warnings: [],
    };
  });
  await button(page, "Copy for AI").click();
  await button(page, "Paste edited text").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Edited text").fill("anything");
  await button(page, "Compare with this document").click();
  await expect(dialog.getByText("Major in Applied economics")).toBeVisible();
  await expect(dialog.getByText("Lines hidden in this document stay as they are.")).toBeVisible();
  await expect(dialog.getByText("Still studying", { exact: true })).toBeVisible();
  await expect(dialog.getByText("Psychology")).toHaveCount(0);
  await expectAccessible(page);
  await dialog.getByRole("checkbox").first().check();
  await button(page, "Apply 1 change").click();
  await expect(entry.getByText("Edited here")).toBeVisible();
  await expect(entry.getByText("Hidden here: Minor in Psychology")).toBeVisible();
  await expect(savedStatus(page)).toHaveText("Saved");

  await entry.getByRole("button", { name: /^More for Oak College/ }).click();
  await entry.getByRole("button", { name: /^Update everywhere/ }).click();
  await dialog.getByRole("button", { name: /^Update \d/ }).click();
  await expect(entry.getByText("Shared", { exact: true })).toBeVisible();
  const kinds = await mock(page, (s) => [...s.library.values()].flatMap((i) => (i.content.kind === "entry" && i.content.organization === "Oak College" ? i.content.study!.map((p) => p.text) : [])));
  expect(kinds).toEqual(["Applied economics", "Psychology", "3.8/4.0"]);

  await button(page, "Use for an application").click();
  await expect(dialog.getByText("Minor in Psychology (Oak College, Bachelor of Arts)")).toBeVisible();
  await page.keyboard.press("Escape");
  await button(page, "Show Minor in Psychology again").click();
  await expect(entry.getByText(/^Hidden here/)).toHaveCount(0);
});

test("asks about each new fact, and refusing one keeps the rest", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  const dialog = page.getByRole("dialog", { name: "Change a fact in this document?" });
  const leave = () => entry.getByText("More fields").focus();
  await field(page, "Major").fill("Finance");
  await leave();
  await expect(dialog).toContainText("This document will say: Major in Finance; Minor in Psychology; GPA: 3.8/4.0");
  await button(page, "Yes, change it here").click();
  await expect(savedStatus(page)).toHaveText("Saved");
  // Agreeing once is not agreeing to the next one.
  await entry.getByLabel("Finished").check();
  await entry.getByLabel("Location").fill("Erie, PA");
  await leave();
  await expect(dialog).toContainText("This document will say: Finished");
  await button(page, "Go back to what it said").click();
  await expect(entry.getByLabel("Finished")).not.toBeChecked();
  await expect(entry.getByLabel("Location")).toHaveValue("Erie, PA");
  await expect(field(page, "Major")).toHaveValue("Finance");
  // Leaving something out is a choice, not a claim.
  await button(page, "More for GPA").click();
  await button(page, "Remove GPA").click();
  await leave();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(savedStatus(page)).toHaveText("Saved");
});

test("offers the change everywhere first, and does not ask again about a line already changed here", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  const dialog = page.getByRole("dialog");
  const leave = () => entry.getByText("More fields").focus();
  await field(page, "Major").fill("Finanse");
  await leave();
  await expect(button(page, "Change it everywhere")).toHaveClass(/btn-primary/);
  await expect(button(page, "Yes, change it here")).not.toHaveClass(/btn-primary/);
  await button(page, "Yes, change it here").click();
  await expect(entry.getByText("Edited here")).toBeVisible();
  await field(page, "Major").fill("Finance");
  await leave();
  await expect(entry.getByRole("group", { name: "Prints as" })).toContainText("Major in Finance");
  await page.waitForTimeout(600);
  await expect(dialog).toHaveCount(0);
  await expect(savedStatus(page)).toHaveText("Saved");
  await field(page, "GPA").fill("3.9/4.0");
  await leave();
  await expect(button(page, "Change it everywhere")).toHaveCount(0);
  await expect(dialog).toContainText('open More on this entry afterwards and choose "Update everywhere"');
  await expect(button(page, "Yes, change it here")).toHaveClass(/btn-primary/);
  await button(page, "Yes, change it here").click();
  await entry.getByLabel("School").fill("Oak University");
  await entry.getByLabel("Degree or program").fill("Bachelor of Science");
  await leave();
  await expect(dialog.locator("dt")).toHaveText(["School", "Degree or program"]);
});

test("a change meant for everywhere says what to do when the app is stopped", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  await expect(savedStatus(page)).toHaveText("Saved");
  await mock(page, (s) => s.stop());
  await field(page, "Major").fill("Finance");
  await entry.getByText("More fields").focus();
  await button(page, "Change it everywhere").click();
  await expect(page.getByText(/^Changed only in this document: .* open More on this entry and choose "Update everywhere"\.$/).first()).toBeAttached();
  await expect(field(page, "Major")).toHaveValue("Finance");
});

test("closing a new entry asks only when something was typed", async ({ page }) => {
  await openSample(page);
  const form = page.getByRole("dialog", { name: "New entry" });
  const ask = page.getByRole("dialog", { name: "Discard this entry?" });
  await button(page, "New entry in Education").click();
  await page.keyboard.press("Escape");
  await expect(form).toHaveCount(0);
  await button(page, "New entry in Education").click();
  await form.getByLabel("School").fill("Oak College");
  // More than once, because a browser may close a dialog by itself on a repeated Escape.
  for (let n = 0; n < 3; n++) {
    await page.keyboard.press("Escape");
    await expect(ask).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(ask).toHaveCount(0);
    await expect(form.getByLabel("School")).toHaveValue("Oak College");
    await expect(form).toBeVisible();
  }
  await button(page, "Cancel").click();
  await button(page, "Discard").click();
  await expect(form).toHaveCount(0);
});

test("a closed card says a degree is expected or unfinished, and hiding a line is announced", async ({ page }) => {
  await openSample(page);
  await addDegree(page);
  await open(page, "Oak College");
  const entry = card(page, "Oak College");
  await button(page, "Hide minor in this document").click();
  await expect(page.getByRole("status").filter({ hasText: "Hidden in this document: Minor in Psychology" })).toBeAttached();
  await entry.getByLabel("Still studying").check();
  await entry.getByText("More fields").focus();
  await button(page, "Yes, change it here").click();
  await expect(entry.getByRole("button", { name: /^Change dates: Expected 2025/ })).toBeVisible();
  await entry.getByLabel("Left before finishing").check();
  await entry.getByText("More fields").focus();
  await button(page, "Yes, change it here").click();
  await open(page, "Oak College");
  await expect(entry.getByRole("button", { name: /^Change dates: Until 2025/ })).toBeVisible();
  await expect(entry.locator(".item-head").first()).toContainText("Coursework toward Bachelor of Arts");
});

for (const [width, height] of [[1440, 900], [360, 780], [720, 450]] as const) {
  test(`dialog buttons stay in view at ${width}x${height} and never cover the focused field`, async ({ page }, info) => {
    await page.setViewportSize({ width, height });
    await openSample(page);
    await button(page, "New entry in Education").click();
    const form = page.getByRole("dialog");
    await form.getByLabel("School").fill("Oak College");
    await form.getByLabel("Left before finishing").check();
    const add = button(page, "Add to library and this document");
    await form.getByLabel("School").focus();
    const row = form.locator(".dialog-actions");
    for (let n = 0; n < 40; n++) {
      await page.keyboard.press("Tab");
      const hidden = await row.evaluate((actions) => {
        const focused = document.activeElement as HTMLElement;
        if (focused === actions.parentElement || actions.contains(focused) || !actions.parentElement!.contains(focused)) return null;
        const over = focused.getBoundingClientRect().bottom - actions.getBoundingClientRect().top;
        return over > 1 ? focused.outerHTML.slice(0, 100) : null;
      });
      expect(hidden).toBeNull();
      await expect(add).toBeInViewport({ ratio: 1 });
      await expect(button(page, "Cancel")).toBeInViewport({ ratio: 1 });
    }
    await form.getByLabel("Degree or program").focus();
    await page.screenshot({ path: info.outputPath("dialog.png") });
  });
}

test("old detail lines move only when asked, and a repeated major can be left out", async ({ page }) => {
  await openSample(page);
  await open(page, "Three Rivers University");
  const entry = card(page, "Three Rivers University");
  await expect(entry.getByText("These detail lines have fields of their own now: GPA: 3.8/4.0")).toBeVisible();
  await button(page, "Move to education fields").click();
  await expect(field(page, "GPA")).toHaveValue("3.8/4.0");
  await expect(field(page, "GPA")).toBeFocused();
  await field(page, "Major").fill("Data Analytics");
  await expect(entry.getByText("Your degree already says Data Analytics.")).toBeVisible();
  await button(page, "Hide the major line here").click();
  await expect(entry.getByText("Your degree already says")).toHaveCount(0);
  await expect(entry.getByRole("group", { name: "Prints as" })).not.toContainText("Major in");
});

test("a graduation date ahead can be answered from the checks, and a click on the page finds the line", async ({ page }) => {
  await openSample(page);
  const checks = page.getByRole("region", { name: "Checks" });
  await checks.getByRole("button", { name: "Three Rivers University ends in the future", exact: true }).click();
  await expect(card(page, "Three Rivers University").getByLabel("Finished")).toBeFocused();
  await checks.getByRole("button", { name: /^Mark as still studying/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("This document will say: Still studying");
  await button(page, "Change it everywhere").click();
  await expect(card(page, "Three Rivers University").getByText("Shared", { exact: true })).toBeVisible();
  await expect(checks.getByRole("button", { name: /^Mark as still studying/ })).toHaveCount(0);
  await expect(card(page, "Three Rivers University").getByLabel("Still studying")).toBeChecked();
});

test("a format shows each change before it is made", async ({ page }) => {
  await openSample(page);
  await button(page, "Layout").click();
  await expect(button(page, "Delete format Graduate student")).toHaveCount(0);
  await expect(page.getByText(/^Comes with the app\. Suits current students/)).toBeVisible();
  await button(page, "Apply format Graduate student").press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("checkbox")).toHaveCount(2);
  await dialog.getByLabel("Font size: 10 pt (now 9 pt)").uncheck();
  await expect(dialog.getByLabel("Location: On the right, dates below (now Beside the organization)")).toBeChecked();
  await expectAccessible(page);
  await button(page, "Apply 1 change").click();
  await expect(page.getByLabel("Font size (pt)")).toHaveValue("9");
  await expect(page.getByLabel("Location", { exact: true })).toHaveValue("right");
  await expect(page.getByLabel("Compare with a format")).toHaveValue("graduate-student");
  await expect(savedStatus(page)).toHaveText("Saved");
  expect(await mock(page, (s) => [...s.documents.values()].map((d) => [d.preset_id, d.sections!.map((x) => x.title)]))).toEqual([["graduate-student", ["Education", "Experience", "Projects", "Skills"]]]);
  await button(page, "Stop comparing").click();
  await expect(page.getByLabel("Compare with a format")).toHaveValue("");
});

test("a format applied with nothing ticked says it is only compared", async ({ page }) => {
  await openSample(page);
  await button(page, "Layout").click();
  await button(page, "Apply format Graduate student").click();
  const dialog = page.getByRole("dialog");
  for (const box of await dialog.getByRole("checkbox").all()) await box.uncheck();
  await dialog.locator(".btn-primary").click();
  await expect(page.getByRole("status").filter({ hasText: "Checks now compare with Graduate student. The layout was not changed." })).toBeAttached();
});

test("sections: common ones in one click, condensed ones can show location", async ({ page }) => {
  await openSample(page);
  for (const name of ["Leadership", "Research", "Honors", "Publications"]) {
    await button(page, `Add ${name}`).click();
    await expect(button(page, `Add ${name}`)).toHaveCount(0);
  }
  await button(page, "More for section Experience").click();
  await expect(page.getByLabel("Show location")).toHaveCount(0);
  await page.getByLabel(/^Condensed/).check();
  await page.getByLabel("Show location").check();
  await page.getByLabel(/^Title first/).check();
  await expect(savedStatus(page)).toHaveText("Saved");
  const found = await mock(page, (s) => [...s.documents.values()][0]!.sections![1]);
  expect(found).toMatchObject({ condensed: true, condensed_location: true, title_first: true });
});

for (const theme of ["dark", "light"] as const) {
  for (const width of [360, 768, 1440]) {
    test(`the education form passes axe and fits at ${width}px in ${theme}`, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("modular-resume-theme", value), theme);
      const verify = async (name: string) => {
        await page.screenshot({ path: info.outputPath(`${name}.png`) });
        await expectNoOverflow(page);
        await expectAccessible(page);
        const small = await page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>("button, summary, select, label.check, input:not([type=checkbox], [type=radio], [hidden]), textarea")]
            .filter((e) => e.offsetParent && e.getBoundingClientRect().height < 43.5)
            .map((e) => e.outerHTML.slice(0, 120)),
        );
        expect(small).toEqual([]);
      };
      await openSample(page);
      await button(page, "New entry in Education").click();
      await verify("new");
      await page.keyboard.press("Escape");
      await addDegree(page);
      await open(page, "Oak College");
      const entry = card(page, "Oak College");
      await entry.getByLabel("Left before finishing").check();
      await entry.getByLabel("My own words").check();
      await button(page, "Hide minor in this document").click();
      await button(page, "More for GPA").click();
      const area = entry.locator(".entry-fields");
      await area.scrollIntoViewIfNeeded();
      await area.screenshot({ path: info.outputPath("form.png") });
      await verify("editor");
      await entry.getByText("More fields").focus();
      await expect(page.getByRole("dialog")).toBeVisible();
      await verify("facts");
      await button(page, "Yes, change it here").click();
      await button(page, "Use for an application").click();
      await expect(page.getByText(/^Hidden in this document, so also/)).toBeVisible();
      await verify("copy");
      await page.keyboard.press("Escape");
      await button(page, "Layout").click();
      await button(page, "Apply format Graduate student").click();
      await verify("format");
    });
  }
}
