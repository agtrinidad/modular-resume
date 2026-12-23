import { expect, test } from "@playwright/test";
import { expectAccessible, expectNoOverflow, file, line, mock, openSample } from "./helpers";

for (const theme of ["dark", "light"] as const) {
  for (const width of [360, 768, 1440]) {
    test(`every screen passes axe and fits at ${width}px in ${theme}`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((value) => localStorage.setItem("modular-resume-theme", value), theme);
      const verify = async () => {
        await expectNoOverflow(page);
        await expectAccessible(page);
      };
      await page.goto("/");
      await expect(page.getByText(/^No documents yet/)).toBeVisible();
      await verify();
      await openSample(page);
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await line(page, "Bullet 1").first().fill("Edited 1 time");
      await page.getByRole("button", { name: "More for bullet 1" }).first().click();
      await page.getByText("Edit entry details").first().click();
      await verify();
      const small = await page.evaluate(() =>
        [...document.querySelectorAll<HTMLElement>("button, summary, select, input:not([type=checkbox], [type=radio], [hidden]), textarea, nav a")]
          .filter((e) => e.offsetParent && e.getBoundingClientRect().height < 43.5)
          .map((e) => e.outerHTML.slice(0, 120)),
      );
      expect(small).toEqual([]);
      if (width === 360) {
        for (const name of ["Page", "Checks", "Edit"]) {
          await page.getByRole("group", { name: "Show" }).getByRole("button", { name }).click();
          await verify();
        }
      }
      await page.getByRole("button", { name: "Layout", exact: true }).click();
      await verify();
      await page.getByRole("button", { name: "Export", exact: true }).click();
      await expect(page.getByText("Each export is kept here")).toBeVisible();
      await verify();
      await page.keyboard.press("Escape");
      await page.getByRole("link", { name: "Library" }).click();
      await page.locator(".library-row").nth(3).click();
      await verify();
      await page.keyboard.press("Escape");
      await page.getByRole("link", { name: "Settings" }).click();
      await expect(page.getByText("Backups are not encrypted")).toBeVisible();
      await verify();
      await page.getByRole("link", { name: "Documents" }).click();
      await page.getByLabel("Resume file").setInputFiles(file("a.pdf"));
      await expect(page.getByRole("heading", { name: "Review the import" })).toBeVisible();
      await verify();
    });
  }
}

test("library: a save elsewhere is never overwritten without asking", async ({ page }) => {
  await openSample(page);
  await page.getByRole("link", { name: "Library" }).click();
  await page.getByRole("button", { name: /Built a weekly dashboard/ }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Text", { exact: true }).fill("From this form");
  await mock(page, (s) => s.editItemElsewhere("Built a weekly", "From another window"));
  const save = dialog.getByRole("button", { name: "Save everywhere" });
  await save.click();
  await expect(dialog.getByText("It now says: From another window")).toBeVisible();
  await expect(save).toBeDisabled();
  await dialog.getByRole("button", { name: "Keep what is in this form" }).click();
  await save.click();
  await expect(page.getByRole("button", { name: /From this form/ })).toBeVisible();
});

test("start: refuses unknown files, archives, duplicates and deletes", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles(file("photo.png"));
  await expect(page.getByRole("alert")).toContainText("cannot be imported");
  await page.getByRole("button", { name: "Start blank" }).click();
  await page.getByRole("button", { name: "Add contact details" }).click();
  await page.getByRole("dialog").getByLabel("Name").fill("Rowan Okafor-Lind");
  await page.getByRole("button", { name: "Add to library and this document" }).click();
  await page.getByRole("button", { name: "Add Experience" }).click();
  await expect(page.getByText("Jobs, degrees or projects go here.")).toBeVisible();
  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("button", { name: "Duplicate Untitled resume" }).click();
  await page.getByRole("button", { name: "Archive Untitled resume (copy)" }).click();
  await expect(page.getByRole("link", { name: "Untitled resume (copy)" })).toHaveCount(0);
  await page.getByLabel("Show archived (1)").check();
  await page.getByRole("button", { name: "Restore Untitled resume (copy)" }).click();
  await page.getByRole("button", { name: "Delete Untitled resume (copy)" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete document" }).click();
  await expect(page.locator(".doc-row")).toHaveCount(1);
});

test("start: accepts a dropped file and marks changes since export", async ({ page }) => {
  await openSample(page);
  await page.getByRole("button", { name: "Export", exact: true }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export PDF" }).click();
  await download;
  await page.keyboard.press("Escape");
  await line(page, "Bullet 1").first().fill("Changed after 1 export");
  await page.getByRole("link", { name: "Documents" }).click();
  await expect(page.getByText("Changed since last export")).toBeVisible();
  const files = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(new File(["x"], "dropped.pdf", { type: "application/pdf" }));
    return data;
  });
  await page.locator(".drop").dispatchEvent("drop", { dataTransfer: files });
  await expect(page.getByLabel(/^Document name/)).toHaveValue("dropped");
  await page.getByRole("button", { name: "Discard this import" }).click();
  await expect(page.getByRole("heading", { name: "Your documents" })).toBeVisible();
});

test("library: searches, edits, tags, archives and brings back an earlier version", async ({ page }) => {
  await openSample(page);
  await page.getByRole("link", { name: "Library" }).click();
  await page.getByLabel("Search text and tags").fill("grant");
  await expect(page.getByText("1 of 15 items")).toBeVisible();
  await page.locator(".library-row").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("link", { name: "Sample resume" })).toBeVisible();
  await dialog.getByLabel("Text").fill("Won a grant for year 2");
  await dialog.getByLabel("Tags, separated by commas").fill("funding, writing");
  await dialog.getByLabel("Private evidence note").fill("Award letter");
  await dialog.getByRole("button", { name: "Save everywhere" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByLabel("Search text and tags").fill("funding");
  await page.locator(".library-row").click();
  await dialog.getByText("Earlier versions", { exact: true }).click();
  await dialog.getByRole("button", { name: "Put version 1 in the form" }).click();
  await expect(dialog.getByLabel("Text")).toHaveValue(/^Wrote the grant application/);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Close without saving" }).click();
  await page.locator(".library-row").click();
  await dialog.getByRole("button", { name: "Delete from library" }).click();
  await page.getByRole("dialog", { name: "Delete this from your library?" }).getByRole("button", { name: "Delete from library" }).click();
  await expect(page.getByText(/A document still uses this item/)).toBeVisible();
  await dialog.getByRole("button", { name: "Archive" }).click();
  await expect(page.getByText("No item matches")).toBeVisible();
  await page.getByLabel("Include archived").check();
  await expect(page.locator(".library-row")).toContainText("Archived");
  await page.getByLabel("Search text and tags").fill("");
  await page.getByLabel("Show").selectOption("skill");
  await expect(page.locator(".library-row")).toHaveCount(2);
});

test("settings: theme, backup, restore and erase", async ({ page }) => {
  await openSample(page);
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Light").check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  expect(await page.evaluate(() => localStorage.getItem("modular-resume-theme"))).toBe("light");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download backup" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.mrbackup\.zip$/);
  await page.getByLabel("Backup file").setInputFiles(file("old.zip"));
  await page.getByRole("dialog").getByRole("button", { name: "Replace everything" }).click();
  await expect(page.getByText("Restored from old.zip")).toBeVisible();
  const erase = page.getByRole("button", { name: "Erase everything" });
  await expect(erase).toBeDisabled();
  await page.getByLabel("Type ERASE to confirm").fill("ERASE");
  await erase.click();
  await expect(page.getByText("Everything was erased")).toBeVisible();
  expect(await mock(page, (s) => s.documents.size)).toBe(0);
});

test("errors offer a way on", async ({ page }) => {
  await openSample(page);
  await mock(page, (s) => s.failNext("GET /api/library", 500, "The library could not be read"));
  await page.getByRole("link", { name: "Library" }).click();
  await expect(page.getByRole("alert")).toContainText("The library could not be read");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("15 of 15 items")).toBeVisible();
  await page.goto("/#/documents/missing");
  await expect(page.getByRole("alert")).toContainText("That document was not found");
  await page.goto("/#/nowhere");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});
