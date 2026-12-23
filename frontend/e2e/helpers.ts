import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page } from "@playwright/test";
import type { MockServer } from "../src/test/mock-api";

export async function openSample(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the sample" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Sample resume" })).toBeAttached();
  await expect(page.locator("img.paper").first()).toBeAttached();
}

export async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

export async function expectNoOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
}

/** Reaches the mock server that main.tsx puts on the page. */
export const mock = <T>(page: Page, act: (server: MockServer) => T) =>
  page.evaluate(`(${act.toString()})(globalThis.mockServer)`) as Promise<Awaited<T>>;

export const savedStatus = (page: Page) => page.getByTestId("save-status");

/** The text field of a bullet, not the buttons that also name it. */
export const line = (within: Page | Locator, name: string) => within.getByRole("textbox", { name, exact: true });

// Playwright needs a Node Buffer; this avoids adding Node's types to the browser code.
const { Buffer } = globalThis as unknown as { Buffer: { from: (text: string) => never } };

/** The mock reads only the name. */
export const file = (name: string) => ({ name, mimeType: "application/octet-stream", buffer: Buffer.from("x") });
