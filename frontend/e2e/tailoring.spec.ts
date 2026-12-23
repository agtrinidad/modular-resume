import { expect, test, type Page } from "@playwright/test";
import { expectAccessible, expectNoOverflow, line, mock, openSample, savedStatus } from "./helpers";

const POSTING = "Requirements. Experience with SQL and Kubernetes. Benefits: dental plan.";
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

async function startApplication(page: Page) {
  await openSample(page);
  await button(page, "Use for an application").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Start from a copy of")).toHaveValue(/\w{32}/);
  await dialog.getByLabel("Company").fill("Moss Agency");
  await dialog.getByLabel("Role (optional)").fill("Analyst");
  await dialog.getByLabel("Job posting (optional)").fill(POSTING);
  await dialog.getByRole("button", { name: "Create and open the copy" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Moss Agency, Analyst" })).toBeAttached();
}

test("an application copies the document and lists the posting's terms", async ({ page }) => {
  await startApplication(page);
  const pane = page.getByRole("region", { name: "Checks" });
  await expect(pane.getByText(/to look at/)).toBeVisible();
  await expect(pane.getByRole("button", { name: "Kubernetes", exact: true })).toBeVisible();
  await line(page, "Bullet 1").first().fill("Moved 4 services to Kubernetes");
  await expect(pane.getByRole("button", { name: "Kubernetes", exact: true })).toHaveCount(0);
  await pane.getByText(/^In this document/).click();
  await pane.getByRole("button", { name: "Moved 4 services to Kubernetes" }).click();
  await expect(line(page, "Bullet 1").first()).toBeFocused();
  await pane.getByRole("button", { name: /^Checks \(\d+ open\)$/ }).click();
  await expect(pane.getByText(/open$/)).toBeVisible();
});

test("a missing term leads to the user's own bullets and is never written in", async ({ page }) => {
  await startApplication(page);
  // The bullet stays in the library after leaving this copy.
  const text = await line(page, "Bullet 1").first().inputValue();
  await button(page, "More for bullet 1").first().click();
  await page.getByRole("button", { name: /^Remove/ }).first().click();
  const before = await page.getByRole("textbox", { name: /^Bullet \d+$/ }).count();
  const pane = page.getByRole("region", { name: "Checks" });
  await pane.getByRole("button", { name: "Kubernetes", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Experience with SQL and Kubernetes.")).toBeVisible();
  await expect(dialog.getByText(/Nothing in your library mentions it/)).toBeVisible();
  await dialog.getByLabel("Search your library").fill(text.slice(0, 25));
  await dialog.getByRole("button", { name: `Add ${text}` }).click();
  await expect(dialog.getByText(/^Added to/)).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("textbox", { name: /^Bullet \d+$/ })).toHaveCount(before + 1);
  await expect(page.getByText("From the library")).toHaveCount(0);
});

test("terms can be hidden, shown again and added", async ({ page }) => {
  await startApplication(page);
  const pane = page.getByRole("region", { name: "Checks" });
  await button(page, "Hide Kubernetes").click();
  await expect(pane.getByRole("button", { name: "Kubernetes", exact: true })).toHaveCount(0);
  await pane.getByText("Hidden (1)").click();
  await button(page, "Show Kubernetes again").click();
  await expect(pane.getByRole("button", { name: "Kubernetes", exact: true })).toBeVisible();
  await pane.getByLabel("Look for another term").fill("Stakeholder maps");
  await button(page, "Add term").click();
  await expect(pane.getByRole("button", { name: "Stakeholder maps", exact: true })).toBeVisible();
  await button(page, "Hide Stakeholder maps").click();
  await expect(pane.getByText("Stakeholder maps")).toHaveCount(0);
  // Removed, not hidden, because the user wrote it.
  await expect(pane.getByText(/^Hidden/)).toHaveCount(0);
});

test("application details are saved, kept on leaving, and deleted without the document", async ({ page }) => {
  await startApplication(page);
  await page.getByRole("link", { name: "Applications" }).click();
  await page.getByRole("link", { name: "Moss Agency, Analyst", exact: true }).click();
  await page.getByLabel("Role (optional)").fill("Senior analyst");
  await page.getByRole("link", { name: "Library" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Keep editing" }).click();
  await button(page, "Save application").click();
  await expect(page.getByRole("heading", { level: 1, name: "Moss Agency, Senior analyst" })).toBeVisible();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await button(page, "Delete").click();
  await page.getByRole("button", { name: "Delete application" }).click();
  await expect(page.getByText(/^No applications yet/)).toBeVisible();
  await page.getByRole("link", { name: "Documents" }).click();
  await expect(page.getByRole("link", { name: "Moss Agency, Analyst", exact: true })).toBeVisible();
});

test("a change to the application elsewhere is not overwritten silently", async ({ page }) => {
  await startApplication(page);
  await page.getByRole("link", { name: "Applications" }).click();
  await page.getByRole("link", { name: "Moss Agency, Analyst", exact: true }).click();
  await page.getByLabel("Private notes (optional)").fill("Mine");
  await mock(page, (server) => {
    for (const [key, old] of server.tailoring.applications) {
      server.tailoring.applications.set(key, { ...old, notes: "Theirs", version: old.version + 1 });
    }
  });
  await button(page, "Save application").click();
  await expect(page.getByText(/changed somewhere else/)).toBeVisible();
  await button(page, "Keep what is in this form").click();
  await button(page, "Save application").click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Private notes (optional)")).toHaveValue("Mine");
});

test("a direction can be made and edited", async ({ page }) => {
  await page.goto("/#/applications");
  await button(page, "New direction").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name").fill("Transit planning");
  await dialog.getByLabel("Sections that come first").fill("Skills\nExperience");
  await dialog.getByRole("button", { name: "Save direction" }).click();
  await button(page, "Transit planning").click();
  await expect(dialog.getByLabel("Sections that come first")).toHaveValue("Skills\nExperience");
  await dialog.getByLabel("Name").fill("Transit");
  await dialog.getByRole("button", { name: "Save direction" }).click();
  await expect(button(page, "Transit")).toBeVisible();
});

test("a version can be compared with now and gone back to", async ({ page }) => {
  await openSample(page);
  const text = await line(page, "Bullet 1").first().inputValue();
  await button(page, "Versions").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name for this version").fill("First");
  await dialog.getByRole("button", { name: "Save this version" }).click();
  await expect(dialog.getByText("Saved as First")).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await line(page, "Bullet 1").first().fill("Rewritten for 5 readers");
  await expect(savedStatus(page)).toHaveText("Saved");
  await button(page, "Versions").click();
  await dialog.getByRole("link", { name: "Compare with now: First" }).click();
  await expect(page.getByText(/^1 of \d+ lines differ/)).toBeVisible();
  await expect(page.getByRole("cell", { name: "Rewritten for 5 readers" })).toBeVisible();
  await expectAccessible(page);
  await page.goBack();
  await button(page, "Versions").click();
  await dialog.getByRole("button", { name: "Go back to this: First" }).click();
  await page.getByRole("button", { name: "Go back to this version" }).click();
  await expect(line(page, "Bullet 1").first()).toHaveValue(text);
  await expect(page.getByText(/^Went back to First/)).toBeVisible();
  await button(page, "Versions").click();
  await expect(dialog.getByText("Before going back to First")).toBeVisible();
});

test("returned text is applied only where accepted, and one undo takes it back", async ({ page }) => {
  await openSample(page);
  const first = await line(page, "Bullet 1").first().inputValue();
  const second = await line(page, "Bullet 2").first().inputValue();
  await mock(page, (server) => {
    const [doc] = [...server.documents.values()];
    const entry = doc!.sections!.flatMap((s) => s.items ?? []).find((i) => (i.children ?? []).length > 1)!;
    const [a, b] = entry.children!;
    const base = { field: "text", label: "Bullet", is_fact: false, exported: "", suspicious: "", changed_since_export: false };
    const parts = (text: string) => [{ text: "old", change: "removed" as const }, { text, change: "added" as const }];
    server.tailoring.review = {
      changes: [
        { ...base, item_id: a!.id!, before: "old", after: "Clearer first line", value: "Clearer first line", parts: parts("Clearer first line"), highlights: [], preselected: true },
        { ...base, item_id: b!.id!, before: "old", after: "Led 40 people", value: "Led 40 people", parts: parts("Led 40 people"), highlights: ["40"], preselected: false },
      ],
      unplaced: [{ kind: "bullet", text: "A new line from the reply", reason: "It has no marker", section_id: null, entry_id: entry.id! }],
      not_returned: ["Skills"], unchanged: 5, matched_by_marker: true, warnings: [],
    };
  });
  const count = await page.getByRole("textbox", { name: /^Bullet \d+$/ }).count();
  await button(page, "Copy for AI").click();
  await button(page, "Paste edited text").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Edited text").fill("anything");
  await dialog.getByRole("button", { name: "Compare with this document" }).click();
  await expect(dialog.getByRole("checkbox").first()).toBeChecked();
  await expect(dialog.getByRole("checkbox").nth(1)).not.toBeChecked();
  await expect(dialog.getByText("Check: 40")).toBeVisible();
  await expectAccessible(page);
  await dialog.getByLabel("Where does it go?").selectOption({ index: 1 });
  await expect(dialog.getByLabel("Is it a new line?")).toHaveValue("");
  await dialog.getByRole("button", { name: "Apply 2 changes" }).click();
  await expect(line(page, "Bullet 1").first()).toHaveValue("Clearer first line");
  await expect(line(page, "Bullet 2").first()).toHaveValue(second);
  await expect(page.getByRole("textbox", { name: /^Bullet \d+$/ })).toHaveCount(count + 1);
  await button(page, "Undo").click();
  await expect(line(page, "Bullet 1").first()).toHaveValue(first);
  await expect(page.getByRole("textbox", { name: /^Bullet \d+$/ })).toHaveCount(count);
});

test("a score from elsewhere stays with its export", async ({ page }) => {
  await startApplication(page);
  await button(page, "Export").click();
  await expect(page.getByLabel("Company (optional)")).toHaveValue("Moss Agency");
  await button(page, "Export PDF").click();
  await page.getByRole("button", { name: /^Add score for/ }).click();
  await page.getByLabel("Score", { exact: true }).fill("84");
  await button(page, "Save score").click();
  await expect(page.getByText("VMock: 84 of 100")).toBeVisible();
});

test("words to avoid are kept in settings", async ({ page }) => {
  await page.goto("/#/settings");
  await page.getByLabel("Word or phrase").fill("synergy");
  await page.getByLabel("Say instead (optional)").fill("teamwork");
  await button(page, "Add word").click();
  await expect(page.getByText("synergy, say teamwork")).toBeVisible();
  await button(page, "Remove synergy").click();
  await expect(page.getByText("Your list is empty.")).toBeVisible();
});

test("pasted text is not lost without asking", async ({ page }) => {
  await openSample(page);
  await button(page, "Use for an application").click();
  await page.getByLabel("Job posting (optional)").fill(POSTING);
  await page.keyboard.press("Escape");
  await button(page, "Keep editing").click();
  await expect(page.getByLabel("Job posting (optional)")).toHaveValue(POSTING);
  await page.keyboard.press("Escape");
  await button(page, "Close without saving").click();
  await button(page, "Copy for AI").click();
  await button(page, "Paste edited text").click();
  await page.getByLabel("Edited text", { exact: true }).fill("reply");
  await page.keyboard.press("Escape");
  await button(page, "Keep editing").click();
  await expect(page.getByLabel("Edited text", { exact: true })).toHaveValue("reply");
});

test("a copy for an application has what was typed last, or is not made", async ({ page }) => {
  await openSample(page);
  const copies = () => mock(page, (server) => server.documents.size);
  await mock(page, (server) => server.failNext("PUT /api/documents", 409, "Changed elsewhere"));
  await line(page, "Bullet 1").first().fill("Typed just now");
  await button(page, "Use for an application").click();
  await page.getByLabel("Company").fill("Moss Agency");
  await button(page, "Create and open the copy").click();
  await expect(page.getByText(/could not be saved, so nothing was copied/)).toBeVisible();
  expect(await copies()).toBe(1);
});

test("the copy includes text that was not saved yet", async ({ page }) => {
  await openSample(page);
  await mock(page, (server) => server.holdNext("PUT /api/documents"));
  await line(page, "Bullet 1").first().fill("Typed just now");
  await button(page, "Use for an application").click();
  await page.getByLabel("Company").fill("Moss Agency");
  await button(page, "Create and open the copy").click();
  await mock(page, (server) => server.release());
  await expect(page.getByRole("heading", { level: 1, name: "Moss Agency" })).toBeAttached();
  await expect(line(page, "Bullet 1").first()).toHaveValue("Typed just now");
});

test("typing while an application saves is kept", async ({ page }) => {
  await startApplication(page);
  await page.getByRole("link", { name: "Applications" }).click();
  await page.getByRole("link", { name: "Moss Agency, Analyst", exact: true }).click();
  const notes = page.getByLabel("Private notes (optional)");
  await notes.fill("First");
  await mock(page, (server) => server.holdNext("PUT /api/applications"));
  await button(page, "Save application").click();
  await notes.fill("First and second");
  await mock(page, (server) => server.release());
  await expect(button(page, "Save application")).toBeEnabled();
  await expect(notes).toHaveValue("First and second");
});

test("trying again after a failure does not add a line twice", async ({ page }) => {
  await openSample(page);
  await mock(page, (server) => {
    const [doc] = [...server.documents.values()];
    const entry = doc!.sections!.flatMap((s) => s.items ?? []).find((i) => (i.children ?? []).length > 1)!;
    const row = { kind: "bullet" as const, reason: "It has no marker", section_id: null, entry_id: entry.id! };
    server.tailoring.review = {
      changes: [], unplaced: [{ ...row, text: "New line one" }, { ...row, text: "New line two" }],
      not_returned: [], unchanged: 5, matched_by_marker: true, warnings: [],
    };
    server.failNext("POST /api/library", 500, "Told to fail", 1);
  });
  await button(page, "Copy for AI").click();
  await button(page, "Paste edited text").click();
  await page.getByLabel("Edited text", { exact: true }).fill("anything");
  await button(page, "Compare with this document").click();
  for (const index of [0, 1]) await page.getByLabel("Where does it go?").nth(index).selectOption({ index: 1 });
  await button(page, "Apply 2 changes").click();
  await expect(page.getByText("Told to fail")).toBeVisible();
  await button(page, "Apply 2 changes").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const made = await mock(page, (server) =>
    [...server.library.values()].filter((i) => i.content.kind === "bullet" && i.content.text.startsWith("New line")).length,
  );
  expect(made).toBe(2);
});

test("the sides of a comparison can be chosen with arrow keys", async ({ page }) => {
  await openSample(page);
  await page.getByRole("link", { name: "Documents" }).click();
  await button(page, "Duplicate Sample resume").click();
  await expect(page.getByRole("link", { name: "Sample resume (copy)", exact: true })).toBeVisible();
  await page.goto("/#/compare");
  const left = page.getByLabel("Left document");
  await left.focus();
  await page.keyboard.press("ArrowDown");
  await expect(page).toHaveURL(/compare\/document-/);
  const first = await left.inputValue();
  await expect(left).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(left).not.toHaveValue(first);
  await expect(left).toBeFocused();
});

test("keyboard focus stays near after a row or button goes away", async ({ page }) => {
  const focusIn = (selector: string) =>
    expect.poll(() => page.evaluate((s) => !!document.activeElement?.closest(s) && document.activeElement !== document.querySelector(s), selector)).toBe(true);
  await startApplication(page);
  await button(page, "Hide Kubernetes").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Hidden (1)")).toBeVisible();
  await focusIn(".pane-checks");
  await button(page, "Versions").click();
  await page.getByLabel("Name for this version").fill("One");
  await page.keyboard.press("Enter");
  await button(page, "Delete One").focus();
  await page.keyboard.press("Enter");
  await button(page, "Delete version").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/^No versions yet/)).toBeVisible();
  await focusIn("dialog[open]");
  await page.keyboard.press("Escape");
  await page.goto("/#/settings");
  for (const word of ["one", "two"]) {
    await page.getByLabel("Word or phrase").fill(word);
    await page.keyboard.press("Enter");
    await expect(button(page, `Remove ${word}`)).toBeVisible();
  }
  await button(page, "Remove one").focus();
  await page.keyboard.press("Enter");
  await expect(button(page, "Remove two")).toBeFocused();
});

test("a hidden match can be shown again, and a hidden document fits a phone", async ({ page }) => {
  await startApplication(page);
  await line(page, "Bullet 1").first().fill("Kept nothing of note");
  await button(page, "Undo").click();
  await expect(savedStatus(page)).toHaveText("Saved");
  for (const name of [/^Hide section|^Hide/]) {
    const hide = page.getByRole("region", { name: "Edit", exact: true }).getByRole("button", { name });
    while (await hide.count()) await hide.first().click();
  }
  await button(page, "SQL").click();
  await page.getByRole("button", { name: /^Show it/ }).first().click();
  await expect(page.getByText("It is shown in this document again")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button(page, "SQL")).toHaveCount(0);
  for (const width of [768, 360]) {
    await page.setViewportSize({ width, height: 900 });
    await expectNoOverflow(page);
  }
});

for (const theme of ["dark", "light"] as const) {
  for (const width of [360, 768, 1440]) {
    test(`tailoring screens pass axe and fit at ${width}px in ${theme}`, async ({ page }, info) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("modular-resume-theme", value), theme);
      const verify = async (name: string) => {
        await page.screenshot({ path: info.outputPath(`${name}.png`) });
        await expectNoOverflow(page);
        await expectAccessible(page);
        const small = await page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>("a.btn, button, summary, select, input:not([type=checkbox], [type=radio], [hidden]), textarea, nav a")]
            .filter((e) => e.offsetParent && e.getBoundingClientRect().height < 43.5)
            .map((e) => e.outerHTML.slice(0, 120)),
        );
        expect(small).toEqual([]);
      };
      await page.goto("/#/applications");
      await expect(page.getByText(/^No applications yet/)).toBeVisible();
      await verify("applications-empty");
      await page.goto("/");
      await startApplication(page);
      if (width === 360) await page.getByRole("group", { name: "Show", exact: true }).getByRole("button", { name: "Terms and checks" }).click();
      await expect(page.getByText(/to look at/)).toBeVisible();
      await verify("terms");
      await button(page, "Kubernetes").click();
      await verify("term-dialog");
      await page.keyboard.press("Escape");
      await button(page, "Copy for AI").click();
      await button(page, "Paste edited text").click();
      await verify("paste");
      await page.keyboard.press("Escape");
      await button(page, "Versions").click();
      await page.getByLabel("Name for this version").fill("First");
      await button(page, "Save this version").click();
      await expect(page.getByText("Saved as First")).toBeVisible();
      await verify("versions");
      await page.keyboard.press("Escape");
      if (width === 360) await page.getByRole("group", { name: "Show", exact: true }).getByRole("button", { name: "Edit" }).click();
      await line(page, "Bullet 1").first().fill("Rewritten for 5 readers");
      await expect(savedStatus(page)).toHaveText("Saved");
      await button(page, "Versions").click();
      await page.getByRole("link", { name: "Compare with now: First" }).click();
      await expect(page.getByText(/lines differ/)).toBeVisible();
      await verify("compare");
      await page.getByRole("link", { name: "Applications" }).click();
      await expect(page.getByRole("heading", { level: 1, name: "Applications" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Moss Agency, Analyst", exact: true })).toBeVisible();
      await verify("applications");
      await page.getByRole("link", { name: "Moss Agency, Analyst", exact: true }).click();
      await expect(page.getByLabel("Company")).toBeVisible();
      await verify("application");
    });
  }
}
