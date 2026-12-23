import { expect, it } from "vitest";
import sample from "../../../fixtures/sample/import-draft.json";
import { NEW_SECTION, countDraft, lineTargets, placeLine, type ImportDraft } from "./draft";

const draft = {
  ...(sample as ImportDraft),
  source: [
    { number: 1, text: "\u2022 Led 3 projects" },
    { number: 2, text: "Methods: surveys, interviews (remote, in person)" },
  ],
  unassigned: [1, 2],
};

it("places a line under an entry without its bullet mark", () => {
  const target = lineTargets(draft).find((t) => t.label === "Experience: bullet under Fernhill Housing Trust")!;
  const placed = placeLine(draft, 1, target.value);
  expect(placed.sections?.[1]?.entries?.[0]?.bullets?.at(-1)).toBe("Led 3 projects");
  expect(placed.sections?.[1]?.entries?.[0]?.source_lines).toContain(1);
  expect(placed.unassigned).toEqual([2]);
  expect(draft.sections?.[1]?.entries?.[0]?.bullets).toHaveLength(3);
});

it("reads a skill line, starts an entry and starts a section", () => {
  expect(placeLine(draft, 2, "3").sections?.[3]?.skills?.at(-1)).toEqual({
    kind: "skill", label: "Methods", items: ["surveys", "interviews (remote, in person)"],
  });
  expect(placeLine(draft, 1, "2").sections?.[2]?.entries?.at(-1)?.content.title).toBe("Led 3 projects");
  expect(placeLine(draft, 1, NEW_SECTION).sections?.at(-1)).toMatchObject({ kind: "text", texts: ["Led 3 projects"] });
});

it("counts what was found", () => {
  expect(countDraft(draft)).toEqual({ sections: 4, entries: 5, bullets: 7, uncertain: 0, unassigned: 2 });
});
