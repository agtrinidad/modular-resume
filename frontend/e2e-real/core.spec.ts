import { expect, type Page, test } from "@playwright/test";

const saved = (page: Page) => expect(page.getByTestId("save-status")).toHaveText("Saved");
const bullet = (page: Page, n = 1) => page.getByRole("textbox", { name: `Bullet ${n}`, exact: true }).first();
const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name, exact: typeof name === "string" });

async function read(page: Page, click: () => Promise<void>) {
  const waiting = page.waitForEvent("download");
  await click();
  const file = await waiting;
  const chunks: string[] = [];
  const stream = await file.createReadStream();
  stream.setEncoding("latin1");
  for await (const chunk of stream) chunks.push(chunk as string);
  return { name: file.suggestedFilename(), body: chunks.join("") };
}

test("imports a university-format PDF, edits, exports and reproduces it", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles("../fixtures/imports/files/pdf-vmock-maren.pdf");
  await expect(page.getByRole("heading", { name: "Review the import" })).toBeVisible();
  await button(page, "Save to library and open").first().click();
  await expect(page.locator("img.paper").first()).toBeVisible();

  await bullet(page).fill("Built a scheduling tool that 14 caseworkers use every week");
  await expect(page.getByText("Edited here").first()).toBeVisible();
  await saved(page);
  await page.reload();
  await expect(bullet(page)).toHaveValue("Built a scheduling tool that 14 caseworkers use every week");

  await button(page, "Export").click();
  const pdf = await read(page, () => button(page, "Export PDF").click());
  expect(pdf.name).toMatch(/^Maren-.*Resume\.pdf$/);
  expect(pdf.body.startsWith("%PDF-")).toBe(true);
  await button(page, /still reproduces/i).first().click();
  await expect(page.getByText(/identical PDF/)).toBeVisible();
  for (const [format, text] of [["Markdown", "- Built a scheduling tool"], ["plain text", "Built a scheduling tool"], ["JSON", "Built a scheduling tool"]] as const) {
    await page.getByLabel(new RegExp(format, "i")).first().check();
    const file = await read(page, () => button(page, new RegExp(`^Export ${format}`, "i")).click());
    expect(file.body).toContain(text);
  }
  expect(errors).toEqual([]);
});

test("shared edits reach other documents and edited copies are kept", async ({ page }) => {
  await page.goto("/");
  await button(page, "Try the sample").click();
  await expect(page.locator("img.paper").first()).toBeVisible();
  const original = await bullet(page).inputValue();
  await page.getByRole("link", { name: "Documents" }).click();
  await button(page, "Duplicate Sample resume").click();
  await page.getByRole("link", { name: "Sample resume (copy)", exact: true }).click();
  await bullet(page).fill("Reworded for this copy only, serving 14 caseworkers");
  await saved(page);

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("link", { name: "Sample resume", exact: true }).click();
  await expect(bullet(page)).toHaveValue(original);
  await bullet(page).fill("Built a weekly planning dashboard that 15 caseworkers use");
  await saved(page);
  await button(page, "More for bullet 1").first().click();
  await button(page, /^Update everywhere/).first().click();
  await page.getByRole("dialog").getByRole("button", { name: /^Update/ }).click();
  await expect(page.getByText("Edited here")).toHaveCount(0);

  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("link", { name: "Sample resume (copy)", exact: true }).click();
  await expect(bullet(page)).toHaveValue("Reworded for this copy only, serving 14 caseworkers");
  await expect(page.getByText(/shared text (has )?changed/i).first()).toBeVisible();
  await button(page, /^Use (the )?shared|^Reset to shared/i).first().click();
  await expect(bullet(page)).toHaveValue("Built a weekly planning dashboard that 15 caseworkers use");
  await button(page, "Undo").click();
  await expect(bullet(page)).toHaveValue("Reworded for this copy only, serving 14 caseworkers");
});

test("a click on the page opens the field under it", async ({ page }) => {
  await page.goto("/");
  await button(page, "Try the sample").click();
  const paper = page.locator("img.paper").first();
  await expect(paper).toBeVisible();
  const box = (await paper.boundingBox())!;
  // The first line of the page is the name, centered under a half inch margin.
  await paper.click({ position: { x: box.width / 2, y: (box.width / 612) * 46 } });
  await expect(page.locator("input:focus")).toHaveValue("Rowan Okafor-Lind");
  await paper.click({ position: { x: box.width / 2, y: 5 } });
  await expect(page.locator("input:focus")).toHaveValue("Rowan Okafor-Lind");
});

test("zoom, condensed sections, Fit and Copy for AI", async ({ page }) => {
  await page.goto("/");
  await button(page, "Try the sample").click();
  const paper = page.locator("img.paper").first();
  await expect(paper).toBeVisible();
  const before = (await paper.boundingBox())!.width;
  await page.getByLabel("Zoom").selectOption("2");
  await expect.poll(async () => (await paper.boundingBox())!.width).toBeGreaterThan(before * 1.2);

  const source = () => paper.getAttribute("src");
  const full = await source();
  await button(page, "More for section Experience").click();
  await page.getByLabel(/one line/i).first().check();
  await expect.poll(source).not.toBe(full);
  await saved(page);

  await button(page, "Copy for AI").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("format: modular-resume/1");
  await expect(dialog).not.toContainText("rowan@example.com");
  await expect(dialog).toContainText(/email/i);
});

test("typing updates the page and checks within a second", async ({ page }) => {
  await page.goto("/");
  await button(page, "Try the sample").click();
  const paper = page.locator("img.paper").first();
  await expect(paper).toBeVisible();
  await page.waitForTimeout(800);
  const times: number[] = [];
  for (let i = 0; i < 15; i++) {
    const old = await paper.getAttribute("src");
    const start = Date.now();
    await bullet(page).fill(`I was responsible for ${20 + i} things`);
    await expect.poll(() => paper.getAttribute("src"), { intervals: [20] }).not.toBe(old);
    times.push(Date.now() - start);
  }
  times.sort((a, b) => a - b);
  console.log(`preview ms: median ${times[7]}, slowest ${times[14]}`);
  expect(times[13]).toBeLessThan(1000);
  await expect(page.getByText(/responsible for/i).last()).toBeVisible();
});
