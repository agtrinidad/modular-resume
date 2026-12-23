import { expect, it } from "vitest";
import type { Schema } from "../api/client";
import { applyChanges, replaceWords } from "./apply-review";
import { newItem } from "./edit";
import { DEFAULT_LAYOUT, type Content, type Draft, type LibraryItem } from "./types";

const source = (id: string, content: object) =>
  ({ id, content: content as Content, parent_id: null, revision: 1, tags: [], evidence_note: "", archived: false }) as unknown as LibraryItem;
const dates = { start: null, end: null, present: false };
const items = [
  source("e", { kind: "entry", organization: "Moss", title: "Analyst", dates, location: "Oslo" }),
  source("b", { kind: "bullet", text: "Main", phrasings: [{ id: "p", text: "Other", direction_id: null }] }),
  source("k", { kind: "skill", label: "Tools", items: ["SQL"] }),
];
const library = new Map(items.map((i) => [i.id, i]));
const [entry, bullet, skill] = items.map((i) => newItem(i, { id: `placed-${i.id}` }));
const draft: Draft = {
  type: "resume", title: "", template_id: "classic", layout: DEFAULT_LAYOUT, profile: null, letter: null, direction_id: null, application_id: null, preset_id: null,
  sections: [
    { id: "s", kind: "entries", title: "Work", visible: true, condensed: false, condensed_location: false, title_first: false, items: [{ ...entry!, children: [{ ...bullet!, phrasing_id: "p" }] }] },
    { id: "t", kind: "skills", title: "Skills", visible: true, condensed: false, condensed_location: false, title_first: false, items: [skill!] },
  ],
};
const change = (item_id: string, field: string, value: unknown, is_fact = false) =>
  ({ item_id, field, value, is_fact, label: "", before: "", after: "", parts: [] }) as unknown as Schema["MarkdownChange"];

it("applies several changes to one item and marks accepted facts as confirmed", () => {
  const next = applyChanges(draft, library, [change("placed-e", "title", "Lead", true), change("placed-e", "location", "Bergen")]);
  const placed = next.sections[0]!.items[0]!;
  expect(placed.override).toMatchObject({ title: "Lead", location: "Bergen", organization: "Moss" });
  expect([placed.mode, placed.facts_confirmed]).toEqual(["edited", true]);
  expect(placed.children).toEqual(draft.sections[0]!.items[0]!.children);
});

it("keeps a hidden minor when the returned study parts do not mention it", () => {
  const part = (id: string, kind: string, text: string) => ({ id, kind, text, label: "", in_progress: false });
  const degree = source("d", { kind: "entry", category: "education", organization: "Oak College", title: "BA", dates, study: [part("m", "major", "Law"), part("h", "minor", "Psychology")] });
  const placed = newItem(degree, { id: "placed-d", hidden_parts: ["h"] });
  const start = { ...draft, sections: [{ ...draft.sections[0]!, items: [placed] }] };
  const next = applyChanges(start, new Map([["d", degree]]), [change("placed-d", "study", [part("m", "major", "Public law")], true)]);
  const item = next.sections[0]!.items[0]!;
  expect(item.override).toMatchObject({ study: [{ id: "m", text: "Public law" }, { id: "h", text: "Psychology" }] });
  expect([item.hidden_parts, item.facts_confirmed]).toEqual([["h"], true]);
});

it("changes the wording in use, not the main one", () => {
  const next = applyChanges(draft, library, [change("placed-b", "text", "Better")]);
  expect(next.sections[0]!.items[0]!.children[0]!.override).toMatchObject({ text: "Main", phrasings: [{ id: "p", text: "Better" }] });
});

it("replaces a line the user matched by hand", () => {
  const next = replaceWords(draft, library, [["placed-b", { kind: "bullet", text: "Returned", phrasings: [] }]]);
  expect(next.sections[0]!.items[0]!.children[0]!.override).toMatchObject({ text: "Main", phrasings: [{ id: "p", text: "Returned" }] });
});

it("changes lists and section titles", () => {
  const next = applyChanges(draft, library, [change("placed-k", "items", ["SQL", "R"]), change("t", "section_title", "Methods")]);
  expect(next.sections[1]).toMatchObject({ title: "Methods", items: [{ override: { items: ["SQL", "R"] } }] });
});

it("leaves a draft alone when the item is gone", () => {
  expect(applyChanges(draft, library, [change("gone", "text", "x")])).toEqual(draft);
});
