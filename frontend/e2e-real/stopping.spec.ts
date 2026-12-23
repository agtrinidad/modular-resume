import { expect, type Page, test } from "@playwright/test";

const stopped = /Modular Resume has stopped/;
const status = (page: Page) => page.request.get("/api/status");

test("an edit made while the app is stopped is saved when it returns", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the sample" }).click();
  const bullet = page.getByRole("textbox", { name: "Bullet 1", exact: true }).first();
  await expect(bullet).toBeVisible();
  const paper = page.locator("img.paper").first();
  await expect(paper).toBeVisible();
  const old = await paper.getAttribute("src");
  const before = (await (await status(page)).json()).instance;

  expect((await page.request.post("/api/quit")).status()).toBe(204);
  await expect(page.getByText(stopped)).toBeVisible();
  await bullet.fill("Typed while the real app was away");
  await expect(page.getByTestId("save-status")).toHaveText("Not saved");
  // Started by hand here, so there is nothing to double-click.
  await expect(page.getByText(/double-click/)).toHaveCount(0);

  // serve_for_tests.py starts the app again after a pause.
  await expect(page.getByTestId("save-status")).toHaveText("Saved", { timeout: 15_000 });
  await expect(page.getByText(stopped)).toHaveCount(0);
  // The page and the checks failed while the app was away, and nothing was typed since.
  await expect.poll(() => paper.getAttribute("src")).not.toBe(old);
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  await page.reload();
  await expect(bullet).toHaveValue("Typed while the real app was away");
  expect((await (await status(page)).json()).instance).not.toBe(before);
});

test("ten tabs all work, although a browser allows six connections", async ({ context }) => {
  const tabs: Page[] = [];
  for (let n = 0; n < 10; n++) {
    const tab = await context.newPage();
    await tab.goto("/#/settings");
    await expect(tab.getByRole("button", { name: "Quit Modular Resume" })).toBeEnabled();
    await expect(tab.getByText(/leaves Modular Resume running/)).toBeVisible();
    tabs.push(tab);
  }
  await tabs[0]!.request.post("/api/quit");
  // Every tab hears it, not only the one that holds the connection.
  for (const tab of tabs) await expect(tab.getByText(stopped)).toBeVisible();
  for (const tab of tabs) await expect(tab.getByText(stopped)).toHaveCount(0, { timeout: 15_000 });
});
