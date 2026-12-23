import { expect, test } from "@playwright/test";
import { expectAccessible, expectNoOverflow, line, mock, openSample, savedStatus } from "./helpers";

const stopped = /has stopped, so nothing here is being saved/;

for (const theme of ["dark", "light"]) {
  test(`a stopped app keeps the typing and saves it on return, ${theme}`, async ({ page }) => {
    await page.addInitScript((name) => localStorage.setItem("modular-resume-theme", name), theme);
    await openSample(page);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await mock(page, (s) => s.stop());
    await expect(page.getByRole("alert").filter({ hasText: stopped })).toBeVisible();
    const bullet = line(page, "Bullet 1").first();
    await bullet.fill("Typed while the app was away");
    await expect(savedStatus(page)).toHaveText("Not saved");
    await expect(bullet).toHaveValue("Typed while the app was away");
    // The notice says it once. A button that cannot work yet would only repeat it.
    await expect(page.getByText(/To start it, double-click Modular Resume/)).toBeVisible();
    await page.waitForTimeout(1000);
    await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
    await expectAccessible(page);
    await page.setViewportSize({ width: 360, height: 740 });
    await expectNoOverflow(page);
    await page.screenshot({ path: `test-results/stopped-${theme}.png` });

    await mock(page, (s) => void (s.running = true));
    await expect(savedStatus(page)).toHaveText("Saved");
    await expect(page.getByText(stopped)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
    await expect(bullet).toHaveValue("Typed while the app was away");
  });
}

test("an updated app asks for a reload", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Quit Modular Resume" })).toBeEnabled();
  await mock(page, (s) => {
    s.stop();
    s.build = "two";
    s.running = true;
  });
  await expect(page.getByText(/Modular Resume was updated/)).toBeVisible();
  await page.getByRole("button", { name: "Reload this tab" }).click();
  await expect(page.getByText(/Modular Resume was updated/)).toHaveCount(0);
});

for (const [name, path] of [["the start screen", "/"], ["Settings", "/#/settings"]] as const) {
  test(`Quit on ${name} stops the app and says so`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByText(/stops by itself 10 minutes after its last tab closes/)).toBeVisible();
    await page.screenshot({ path: `test-results/quit-${path.length}.png`, fullPage: true });
    await page.getByRole("button", { name: "Quit Modular Resume" }).click();
    await expect(page.getByText(/You can close this tab/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Quit Modular Resume" })).toBeDisabled();
    await expect(page.getByText(/after its last tab closes/)).toHaveCount(0);
    await page.waitForTimeout(400);
    await expect(page.getByRole("alert").filter({ hasText: "You can close this tab" })).toBeFocused();
    await expectAccessible(page);
  });
}
