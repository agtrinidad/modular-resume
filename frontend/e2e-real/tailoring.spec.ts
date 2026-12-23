import { expect, type Page, test } from "@playwright/test";

const saved = (page: Page) => expect(page.getByTestId("save-status")).toHaveText("Saved");
const bullet = (page: Page, n = 1) => page.getByRole("textbox", { name: `Bullet ${n}`, exact: true }).first();
const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name, exact: typeof name === "string" });
const POSTING = `Data Analyst

Requirements
- Strong SQL and Kubernetes skills
- Experience with Tableau

Benefits
- Dental plan and Snowflake training budget`;

async function sample(page: Page) {
  await page.goto("/");
  await button(page, "Try the sample").click();
  await expect(page.locator("img.paper").first()).toBeVisible();
}

test("a posting becomes an application with its own copy and terms", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/#/applications");
  await button(page, "New direction").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name").fill("Data work");
  await dialog.getByLabel("Sections that come first").fill("Skills");
  await dialog.getByLabel("Key terms, separated by commas").fill("GTFS");
  await dialog.getByRole("button", { name: "Save direction" }).click();
  await expect(dialog).toHaveCount(0);

  await sample(page);
  const original = await bullet(page).inputValue();
  await button(page, "Use for an application").click();
  await dialog.getByLabel("Company").fill("Moss Agency");
  await dialog.getByLabel("Role (optional)").fill("Data Analyst");
  await dialog.getByLabel("Job posting (optional)").fill(POSTING);
  await dialog.getByLabel("Direction").selectOption({ label: "Data work" });
  await dialog.getByRole("button", { name: "Create and open the copy" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Moss Agency, Data Analyst" })).toBeAttached();
  await expect(page.getByRole("heading", { level: 2 }).filter({ hasText: /Skills|Education/ }).first()).toContainText("Skills");

  const missing = page.getByRole("region", { name: "Not in this document" });
  await expect(missing.getByRole("button", { name: "Kubernetes", exact: true })).toBeVisible();
  await expect(missing.getByRole("button", { name: "GTFS", exact: true })).toBeVisible();
  await expect(page.getByText("Snowflake")).toHaveCount(0);
  await bullet(page).fill("Moved 4 services to Kubernetes");
  await expect(missing.getByRole("button", { name: "Kubernetes", exact: true })).toHaveCount(0);
  await saved(page);
  await page.getByRole("link", { name: "Documents" }).click();
  await page.getByRole("link", { name: "Sample resume", exact: true }).first().click();
  await expect(bullet(page)).toHaveValue(original);
  expect(errors).toEqual([]);
});

test("edited text comes back as choices, and a version undoes them later", async ({ page }) => {
  await sample(page);
  const [first, second] = [await bullet(page, 1).inputValue(), await bullet(page, 2).inputValue()];
  await button(page, "Versions").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name for this version").fill("Before AI");
  await dialog.getByRole("button", { name: "Save this version" }).click();
  await expect(dialog.getByText("Saved as Before AI")).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();

  await button(page, "Copy for AI").click();
  const text = await dialog.getByLabel("Exactly what will be copied").inputValue();
  await dialog.getByRole("button", { name: "Paste edited text" }).click();
  await dialog.getByLabel("Edited text").fill(text);
  await dialog.getByRole("button", { name: "Compare with this document" }).click();
  await expect(dialog.getByText("Nothing in the returned text differs from this document.")).toBeVisible();
  await dialog.getByRole("button", { name: "Back" }).click();

  const reply = text.replace(first, `Carefully ${first}`).replace(second, second.replace(/\d+/, "900"));
  await dialog.getByLabel("Edited text").fill(reply);
  await dialog.getByRole("button", { name: "Compare with this document" }).click();
  await expect(dialog.getByRole("checkbox")).toHaveCount(2);
  await expect(dialog.getByRole("checkbox").nth(0)).toBeChecked();
  await expect(dialog.getByRole("checkbox").nth(1)).not.toBeChecked();
  await dialog.getByRole("button", { name: "Apply 1 change" }).click();
  await expect(bullet(page, 1)).toHaveValue(`Carefully ${first}`);
  await expect(bullet(page, 2)).toHaveValue(second);
  await saved(page);

  await button(page, "Versions").click();
  await dialog.getByRole("link", { name: "Compare with now: Before AI" }).click();
  await expect(page.getByText(/^1 of \d+ lines differ/)).toBeVisible();
  await expect(page.locator("ins")).toHaveText(/Carefully/);
  await page.goBack();
  await button(page, "Versions").click();
  await dialog.getByRole("button", { name: "Go back to this: Before AI" }).click();
  await button(page, "Go back to this version").click();
  await expect(bullet(page, 1)).toHaveValue(first);
  await page.reload();
  await expect(bullet(page, 1)).toHaveValue(first);
});

test("a Markdown file starts a document", async ({ page }) => {
  const text = "# Maren Voss\n\nmaren@example.com | 555-0142\n\n## Experience\n\n### Analyst | Fernhill Trust\nDates: 2022-03 to present\n- Planned 12 bus routes\n";
  const { Buffer } = globalThis as unknown as { Buffer: { from: (text: string) => never } };
  await page.goto("/");
  await page.getByLabel("Resume file").setInputFiles({ name: "resume.md", mimeType: "text/markdown", buffer: Buffer.from(text) });
  await expect(page.getByRole("heading", { name: "Review the import" })).toBeVisible();
  await button(page, "Save to library and open").first().click();
  await expect(bullet(page)).toHaveValue("Planned 12 bus routes");
});

test("a word on the avoid list shows up in the checks", async ({ page }) => {
  await page.goto("/#/settings");
  await page.getByLabel("Word or phrase").fill("synergy");
  await page.getByLabel("Say instead (optional)").fill("teamwork");
  await button(page, "Add word").click();
  await expect(page.getByText("synergy, say teamwork")).toBeVisible();
  await sample(page);
  await bullet(page).fill("Built synergy across 3 teams");
  await expect(page.getByText(/synergy.*is on your list of words to avoid/)).toBeVisible();
});
