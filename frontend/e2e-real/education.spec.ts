import { expect, test } from "@playwright/test";

test("a degree entered through the form is saved, reloaded and printed in the same words", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the sample" }).click();
  const paper = page.locator("img.paper").first();
  await expect(paper).toBeVisible();
  const before = await paper.getAttribute("src");

  await page.getByRole("button", { name: "New entry in Education" }).click();
  const form = page.getByRole("dialog");
  await form.getByLabel("School").fill("Oak College");
  await form.getByLabel("Degree or program").fill("Bachelor of Arts");
  await form.getByRole("textbox", { name: "Major" }).fill("Economics");
  await form.getByLabel("End year").fill("2024");
  await form.getByLabel("Left before finishing").check();
  await form.getByRole("button", { name: "Add minor" }).click();
  await page.keyboard.type("Psychology");
  await form.getByRole("button", { name: "Add GPA" }).click();
  await page.keyboard.type("3.8/4.0");
  await form.getByRole("button", { name: "Add to library and this document" }).click();
  await expect.poll(() => paper.getAttribute("src")).not.toBe(before);

  const entry = page.locator(".entry-card", { hasText: "Oak College" });
  await entry.getByText("Edit entry details").click();
  await entry.getByRole("button", { name: "Hide minor in this document" }).click();
  // A second fact, changed here only: the server refuses to save it unless it was confirmed.
  await entry.getByRole("textbox", { name: "Major" }).fill("Applied economic");
  await entry.getByText("More fields").focus();
  await page.getByRole("button", { name: "Yes, change it here" }).click();
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
  // Correcting that line again is not a new fact, and the server has to accept it too.
  await entry.getByRole("textbox", { name: "Major" }).fill("Applied economics");
  await entry.getByText("More fields").focus();
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await entry.getByLabel("Finished").check();
  await entry.getByText("More fields").focus();
  await page.getByRole("button", { name: "Yes, change it here" }).click();
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
  await page.reload();

  await expect(entry.getByText("Hidden here: Minor in Psychology")).toBeVisible();
  await entry.getByText("Edit entry details").click();
  await expect(entry.getByLabel("Finished")).toBeChecked();
  await expect(entry.getByRole("textbox", { name: "Major" })).toHaveValue("Applied economics");
  await expect(paper).toBeVisible();

  // The form and the server must agree on every printed word.
  const printed = await page.evaluate(async () => {
    const id = location.hash.split("/").at(-1)!;
    const saved = await (await fetch(`/api/documents/${id}`)).json();
    // The rest belongs to a saved document, and the server refuses it in a draft.
    const draft = Object.fromEntries(Object.entries(saved).filter(([key]) => !["id", "version", "archived", "created_at", "updated_at"].includes(key)));
    const answer = await fetch("/api/drafts/resolve", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(draft) });
    const resolved = await answer.json();
    return resolved.sections[0].entries.at(-1).printed;
  });
  expect([printed.title, printed.lines]).toEqual(["Bachelor of Arts", ["Major in Applied economics", "GPA: 3.8/4.0"]]);
  const shown = await entry.getByRole("group", { name: "Prints as" }).locator("p").allTextContents();
  expect(shown).toEqual(["Prints as", printed.title, "2024", ...printed.lines]);

  await page.getByRole("button", { name: "Layout", exact: true }).click();
  await page.getByRole("button", { name: "Apply format Graduate student" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Apply \d+ changes?$/ }).click();
  await expect(page.getByLabel("Location", { exact: true })).toHaveValue("right");
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
});

test("clicking a printed study line opens it, and a future graduation can be marked", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the sample" }).click();
  const entry = page.locator(".entry-card", { hasText: "Three Rivers University" });
  await entry.getByText("Edit entry details").click();
  await entry.getByRole("button", { name: "Move to education fields" }).click();
  await entry.getByLabel("Location").fill("Pittsburgh, PA");
  const moved = page.waitForResponse((r) => r.url().endsWith("/preview") && r.request().postData()!.includes("3.8/4.0"));
  await entry.getByText("More fields").focus();
  const { spots } = (await (await moved).json()) as { spots: { field: string; x: number; y: number }[] };
  const paper = page.locator("img.paper").first();
  const click = async (field: string) => {
    const spot = spots.find((s) => s.field === field)!;
    const scale = (await paper.boundingBox())!.width / 612;
    await paper.click({ position: { x: (spot.x + 4) * scale, y: (spot.y + 4) * scale } });
  };
  // Give the page time to show the preview whose positions were read above.
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
  await click("study.0");
  await expect(page.locator("textarea:focus")).toHaveValue("3.8/4.0");
  await click("location");
  await expect(page.locator("input:focus")).toHaveValue("Pittsburgh, PA");

  await page.getByRole("button", { name: /^Mark as still studying/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Yes, change it here/ }).click();
  await expect(entry.getByLabel("Still studying")).toBeChecked();
  await expect(page.getByRole("button", { name: /^Mark as still studying/ })).toHaveCount(0);
  await expect(page.getByTestId("save-status")).toHaveText("Saved");
});

for (const style of ["lines", "compact"]) {
  test(`each printed study line opens its own field, ${style}`, async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Try the sample" }).click();
    const paper = page.locator("img.paper").first();
    await expect(paper).toBeVisible();
    if (style === "compact") {
      await page.getByRole("button", { name: "Layout", exact: true }).click();
      await page.getByLabel("Majors and minors").selectOption("compact");
      await page.getByRole("button", { name: "Content", exact: true }).click();
    }
    await page.getByRole("button", { name: "New entry in Education" }).click();
    const form = page.getByRole("dialog");
    await form.getByLabel("School").fill("Oak College");
    await form.getByLabel("Degree or program").fill("Bachelor of Arts");
    await form.getByRole("textbox", { name: "Major" }).fill("Economics");
    for (const [kind, text] of [["minor", "Psychology"], ["minor", "Music"], ["honors", "cum laude"], ["GPA", "3.8/4.0"], ["thesis", "River towns"]]) {
      await form.getByRole("button", { name: `Add ${kind}` }).click();
      await page.keyboard.type(text!);
    }
    await form.getByRole("button", { name: "Add to library and this document" }).click();
    const entry = page.locator(".entry-card", { hasText: "Oak College" });
    await entry.getByText("Edit entry details").click();
    const drawn = page.waitForResponse((r) => r.url().endsWith("/preview") && !r.request().postData()!.includes('"hidden_parts":[]}]') && r.request().postData()!.includes('"hidden_parts":["'));
    await entry.getByRole("button", { name: "Hide honors in this document" }).click();
    const id = await entry.getAttribute("data-item");
    const { spots } = (await (await drawn).json()) as { spots: { item_id: string; field: string; x: number; y: number }[] };
    await expect(page.getByTestId("save-status")).toHaveText("Saved");
    const lines = spots.filter((s) => s.item_id === id && s.field.startsWith("study"));
    // Two minors share a line, and the hidden honors have none.
    const wanted = style === "lines" ? ["Economics", "Psychology", "3.8/4.0", "River towns"] : ["3.8/4.0", "River towns"];
    expect(lines.map((s) => s.field)).toEqual(wanted.map((_, n) => `study.${n}`));
    for (const [n, text] of wanted.entries()) {
      const scale = (await paper.boundingBox())!.width / 612;
      await paper.click({ position: { x: (lines[n]!.x + 4) * scale, y: (lines[n]!.y + 4) * scale } });
      await expect(page.locator("textarea:focus")).toHaveValue(text);
    }
  });
}
