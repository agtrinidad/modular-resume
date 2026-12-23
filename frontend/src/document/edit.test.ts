import { describe, expect, it } from "vitest";
import { MockServer } from "../test/mock-api";
import { categoryFor, splitItems, withWording, wordingOf } from "./content";
import {
  SECTIONS, acknowledgeShared, addItems, addSection, findPlace, moveTargets, newItem, overrideItem, relocate, removeItem, reorder, resetItem,
} from "./edit";
import { factsDiffer } from "./study";
import { toDraft, type Draft, type Library, type LibraryItem } from "./types";

async function sample(): Promise<{ draft: Draft; library: Library }> {
  const server = new MockServer();
  const response = await server.fetch("http://localhost/api/sample", { method: "POST" });
  return { draft: toDraft(await response.json()), library: server.library };
}

const entryOf = (draft: Draft) => draft.sections[1]!.items[0]!;
const sourceOf = (library: Library, id: string) => library.get(id) as LibraryItem;

describe("overrides", () => {
  it("copies the full content and records the revision it left from", async () => {
    const { draft, library } = await sample();
    const item = entryOf(draft).children[0]!;
    const source = { ...sourceOf(library, item.library_id), revision: 3 };
    const edited = overrideItem(item, source, withWording(source.content, null, "New text"));
    expect(edited).toMatchObject({ mode: "edited", source_revision: 3, override: { kind: "bullet", text: "New text" } });
    const later = overrideItem(edited, { ...source, revision: 5 }, withWording(source.content, null, "Newer text"));
    expect(later.source_revision).toBe(3);
  });

  it("returns to shared when the text matches again, or on reset", async () => {
    const { draft, library } = await sample();
    const item = entryOf(draft).children[0]!;
    const source = sourceOf(library, item.library_id);
    const edited = overrideItem(item, source, withWording(source.content, null, "x"));
    expect(overrideItem(edited, source, source.content).mode).toBe("shared");
    expect(resetItem(edited, source)).toMatchObject({ mode: "shared", override: null, facts_confirmed: false });
  });

  it("marks facts confirmed only when a fact really differs", async () => {
    const { draft, library } = await sample();
    const item = entryOf(draft);
    const source = sourceOf(library, item.library_id);
    if (source.content.kind !== "entry") throw new Error("expected an entry");
    const title = { ...source.content, title: "Senior Analyst" };
    expect(factsDiffer(title, source.content)).toBe(true);
    expect(overrideItem(item, source, title, true).facts_confirmed).toBe(true);
    const place = { ...source.content, location: "Erie, PA" };
    expect(overrideItem(item, source, place, true).facts_confirmed).toBe(false);
    const stale = overrideItem(item, source, place);
    const moved = { ...source, revision: 2, content: { ...source.content, title: "Lead" } };
    expect(acknowledgeShared(stale, moved)).toMatchObject({ source_revision: 2, facts_confirmed: true });
  });

  it("does not let one confirmed fact cover the next, and keeps hidden parts through edits and a reset", async () => {
    const { draft, library } = await sample();
    const item = { ...entryOf(draft), hidden_parts: ["minor"] };
    const source = sourceOf(library, item.library_id);
    if (source.content.kind !== "entry") throw new Error("expected an entry");
    const once = overrideItem(item, source, { ...source.content, title: "Lead" }, true);
    const place = overrideItem(once, source, { ...source.content, title: "Lead", location: "Erie, PA" });
    expect(place.facts_confirmed).toBe(true);
    expect(overrideItem(place, source, { ...source.content, title: "Lead", status: "completed" }).facts_confirmed).toBe(false);
    expect(overrideItem(place, source, { ...source.content, title: "Lead", status: "completed" }, true).facts_confirmed).toBe(true);
    expect(place.hidden_parts).toEqual(["minor"]);
    expect(resetItem(place, source).hidden_parts).toEqual(["minor"]);
  });

  it("edits the wording in use and leaves the main one alone", () => {
    const content = { kind: "bullet" as const, text: "Main", phrasings: [{ id: "a", text: "Other" }] };
    const edited = withWording(content, "a", "Other, edited");
    expect(wordingOf(edited, "a")).toBe("Other, edited");
    expect(wordingOf(edited, null)).toBe("Main");
  });
});

describe("arranging", () => {
  it("reorders sections, entries and bullets, and ignores moves past the ends", async () => {
    const { draft } = await sample();
    expect(reorder(draft, SECTIONS, 0, 1).sections.map((s) => s.title).slice(0, 2)).toEqual(["Experience", "Education"]);
    const [first, second] = draft.sections[1]!.items;
    expect(reorder(draft, draft.sections[1]!.id, 1, 0).sections[1]!.items.map((i) => i.id)).toEqual([second!.id, first!.id]);
    const ids = first!.children.map((c) => c.id);
    const moved = reorder(draft, first!.id, 0, 2);
    expect(entryOf(moved).children.map((c) => c.id)).toEqual([ids[1], ids[2], ids[0]]);
    expect(reorder(draft, first!.id, 2, 3)).toEqual(draft);
    expect(entryOf(draft).children.map((c) => c.id)).toEqual(ids);
  });

  it("moves a bullet into a bullets section with its origin, and back without it", async () => {
    const { draft, library } = await sample();
    const wide = addSection(draft, "bullets", "Selected work");
    const bullet = entryOf(wide).children[0]!;
    const target = moveTargets(wide, bullet.id, library).find((t) => t.label === "Selected work")!;
    const moved = relocate(wide, bullet.id, target.listId);
    expect(findPlace(moved, bullet.id)).toMatchObject({ entry: null, item: { show_origin: true } });
    expect(entryOf(moved).children).toHaveLength(2);
    const back = relocate(moved, bullet.id, entryOf(moved).id);
    expect(findPlace(back, bullet.id)?.item.show_origin).toBe(false);
  });

  it("offers only lists that can hold the item", async () => {
    const { draft, library } = await sample();
    const labels = moveTargets(draft, entryOf(draft).id, library).map((t) => t.label);
    expect(labels).toEqual(["Education", "Projects"]);
  });

  it("adds and removes items without touching the rest", async () => {
    const { draft, library } = await sample();
    const source = [...library.values()].find((i) => i.content.kind === "skill")!;
    const item = newItem(source);
    const added = addItems(draft, draft.sections[3]!.id, [item]);
    expect(added.sections[3]!.items).toHaveLength(3);
    expect(added.sections[0]).toBe(draft.sections[0]);
    expect(removeItem(added, item.id)).toEqual(draft);
  });
});

it("fills in the kind of a new entry from its section", () => {
  expect(categoryFor("Education", ["work"])).toBe("education");
  expect(categoryFor("Academic projects", [])).toBe("project");
  expect(categoryFor("Leadership", ["volunteering", "work", "volunteering"])).toBe("volunteering");
  expect(categoryFor("Leadership", [])).toBe("work");
});

it("keeps commas inside parentheses when splitting skills", () => {
  expect(splitItems("Python (pandas, NumPy), SQL, ")).toEqual(["Python (pandas, NumPy)", "SQL"]);
});
