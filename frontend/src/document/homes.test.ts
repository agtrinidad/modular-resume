import { expect, it } from "vitest";
import { newItem } from "./edit";
import { homesFor, isAtHome, presence, reveal } from "./homes";
import { DEFAULT_LAYOUT, type Content, type Draft, type LibraryItem } from "./types";

const item = (id: string, content: Partial<Content> & Pick<Content, "kind">, parent_id: string | null = null) =>
  ({ id, content, parent_id, revision: 1, tags: [], evidence_note: "", archived: false, created_at: "", updated_at: "" }) as unknown as LibraryItem;

const jobs = ["Moss", "Fern"].map((organization, n) => item(`job${n}`, { kind: "entry", organization, title: "Analyst" }));
const bullet = item("b", { kind: "bullet", text: "Ran SQL" }, "job1");
const library = new Map([...jobs, bullet].map((i) => [i.id, i]));
const section = (kind: Draft["sections"][number]["kind"], title: string, sources: LibraryItem[] = []) => ({
  id: title, kind, title, visible: true, condensed: false, condensed_location: false, title_first: false, items: sources.map((s) => newItem(s, { id: `placed-${s.id}` })),
});
const draft: Draft = {
  type: "resume", title: "", template_id: "classic", layout: DEFAULT_LAYOUT, profile: null, letter: null, direction_id: null,
  application_id: null, preset_id: null,
  sections: [section("entries", "Work", jobs), section("bullets", "Highlights"), section("skills", "Skills"), section("text", "Summary")],
};

it("offers a bullet's own job first, then the other lists that hold bullets", () => {
  expect(homesFor(draft, bullet, library).map((t) => t.label)).toEqual(["Work: Fern, Analyst", "Work: Moss, Analyst", "Highlights"]);
});

it("offers only sections of the same kind for other items", () => {
  expect(homesFor(draft, item("s", { kind: "skill" }), library).map((t) => t.label)).toEqual(["Skills"]);
  expect(homesFor({ ...draft, sections: [] }, bullet, library)).toEqual([]);
});

it("finds what hides an item, and shows it again", () => {
  const [work, ...rest] = draft.sections;
  const placed = { ...work!.items[1]!, visible: false, children: [newItem(bullet, { id: "c" })] };
  const hidden = { ...draft, sections: [{ ...work!, visible: false, items: [placed] }, ...rest] };
  expect(presence(hidden, "b")).toEqual({ hidden: ["Work", "placed-job1"], condensed: false });
  expect(presence(reveal(hidden, ["Work", "placed-job1"]), "b")).toEqual({ hidden: [], condensed: false });
  expect(presence(draft, "b")).toBeNull();
});

it("knows when a bullet is outside its own job", () => {
  expect(isAtHome(draft, bullet, "placed-job1")).toBe(true);
  expect(isAtHome(draft, bullet, "Highlights")).toBe(false);
  expect(isAtHome(draft, item("n", { kind: "text" }), "Summary")).toBe(true);
});
