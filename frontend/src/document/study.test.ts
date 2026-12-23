import { describe, expect, it } from "vitest";
import facts from "../../../fixtures/study/facts.json";
import printed from "../../../fixtures/study/printed.json";
import type { EntryContent } from "./types";
import {
  changedFacts, mergeStudy, moveDetails, newFacts, partFromLine, partLine, printStudy, titleNames, withoutFacts, withStatus, type StudyPart,
} from "./study";

/** What the server fills in when a field is left out. */
const entry = (fields: object = {}): EntryContent => {
  const base = { kind: "entry", category: "education", organization: "", title: "", descriptor: "", location: "", url: "", scope_line: "", details: [], status: "not_stated", unfinished_wording: "" };
  const { study = [], dates = {}, ...rest } = fields as { study?: object[]; dates?: object };
  return {
    ...base, ...rest,
    dates: { start: null, end: null, present: false, ...dates },
    study: study.map((p, i) => ({ id: `p${i}`, label: "", in_progress: false, ...p })),
  } as unknown as EntryContent;
};
const part = (id: string, kind: string, text: string) => ({ id, kind, text, label: "", in_progress: false }) as StudyPart;

describe("the same cases as the server", () => {
  it.each(printed)("prints: $name", (given) => {
    const found = printStudy(entry(given.content), given.compact);
    expect([found.title, found.lines, withStatus("X", found)]).toEqual([given.title, given.lines, given.dates]);
  });
  it.each(facts)("facts: $name", (given) => {
    expect(changedFacts(entry(given.new), entry(given.old))).toEqual(given.changed);
  });
});

describe("asking about facts", () => {
  const source = entry({ title: "BA", study: [{ kind: "minor", text: "Law" }] });
  const current = { ...source, title: "BS" };
  it("asks again for another fact, but not for one already agreed to or taken back", () => {
    expect(newFacts({ ...current, organization: "Moss" }, current, source)).toEqual(["organization"]);
    expect(newFacts({ ...current, location: "Oslo" }, current, source)).toEqual([]);
    expect(newFacts(source, current, source)).toEqual([]);
    expect(newFacts({ ...current, title: "MA" }, current, source)).toEqual(["title"]);
  });
  it("takes a hidden or removed minor back without asking, and asks for a new one", () => {
    const without = { ...current, study: [] };
    expect(newFacts(current, without, source)).toEqual([]);
    expect(newFacts({ ...current, study: [part("n", "minor", "Art")] }, current, source)).toEqual(["study"]);
  });
  it("lets a line that already differs here be corrected, but still asks about another one", () => {
    const here = { ...source, study: [part("p0", "minor", "Laws")] };
    const fixed = { ...source, study: [part("p0", "minor", "Lawn care")] };
    expect(newFacts(fixed, here, source)).toEqual([]);
    expect(newFacts(fixed, source, source)).toEqual(["study"]);
    const more = { ...fixed, study: [...fixed.study, part("g", "gpa", "4.0")] };
    expect(newFacts(more, here, source)).toEqual(["study"]);
    expect(withoutFacts(more, here, source, ["study"]).study!.map((p) => p.text)).toEqual(["Lawn care"]);
  });
  it("does not ask when a detail line becomes a field with the same words", () => {
    const old = entry({ details: ["GPA: 3.8/4.0"] });
    expect(newFacts(moveDetails(old), old, old)).toEqual([]);
    expect(changedFacts(moveDetails(old), old)).toEqual(["study"]);
  });
  it("refusing a fact keeps the other typing", () => {
    const next = { ...current, organization: "Moss", location: "Oslo", study: [part("p0", "minor", "Art"), part("c", "coursework", "Tax"), part("g", "gpa", "4.0")] };
    const back = withoutFacts(next, current, source, newFacts(next, current, source));
    expect(back).toMatchObject({ title: "BS", organization: "", location: "Oslo" });
    expect(back.study!.map((p) => p.text)).toEqual(["Law", "Tax"]);
  });
});

describe("old detail lines", () => {
  it.each([
    ["Minor in Psychology", "minor"], ["Minor: Psychology", "minor"], ["Minors: Law, Art", "minor"], ["GPA: 3.8/4.0", "gpa"], ["Cumulative GPA: 3.8/4.0", "gpa"],
    ["3.8 GPA", "gpa"], ["Relevant coursework: Statistics, Law", "coursework"], ["Coursework in progress: Tax", "coursework"],
    ["Relevant courses in progress: Tax", "coursework"], ["Honors: cum laude", "honors"], ["Thesis: Rivers", "thesis"],
  ])("%s keeps its words", (line, kind) => {
    const found = partFromLine(line)!;
    expect([found.kind, partLine(found)]).toEqual([kind, line]);
  });
  it.each(["Study abroad in Lyon", "Teaching: Law", "Raised the average GPA of 40 students through weekly tutoring sessions", ""])("leaves alone: %s", (line) => {
    expect(partFromLine(line)).toBeNull();
  });
});

it("knows the first part on each printed line", () => {
  const degree = entry({ title: "BA", study: [
    { kind: "major", text: "Law" }, { kind: "minor", text: "Art" }, { kind: "gpa", text: "3.8/4.0" }, { kind: "minor", text: "Music" },
    { kind: "coursework", text: "Tax" }, { kind: "honors", text: "cum laude" },
  ] });
  expect(printStudy(degree).parts.map((p) => p.text)).toEqual(["Law", "Art", "3.8/4.0", "Tax", "cum laude"]);
  expect(printStudy(degree, true).parts.map((p) => p.text)).toEqual(["3.8/4.0", "Tax"]);
});

it("finds a subject in the degree only as whole words", () => {
  expect(titleNames("Bachelor of Arts in Sociology", "sociology")).toBe(true);
  expect(titleNames("Bachelor of Arts", "Art")).toBe(false);
  expect(titleNames("BA, C++ (honors)", "C++")).toBe(true);
  expect(titleNames("Bachelor of Arts", " ")).toBe(false);
});

describe("merging returned study parts", () => {
  const current = [part("a", "major", "Law"), part("h", "minor", "Psychology"), part("c", "coursework", "Tax")];
  it("keeps a hidden part that did not come back, in its place", () => {
    const merged = mergeStudy(current, [part("a", "major", "Public law"), part("c", "coursework", "Tax")], ["h"]);
    expect(merged.map((p) => p.text)).toEqual(["Public law", "Psychology", "Tax"]);
    expect(mergeStudy(current, [], ["h"]).map((p) => p.id)).toEqual(["h"]);
  });
  it("ignores a change to a hidden part, drops a visible one left out, and gives new parts an id", () => {
    const merged = mergeStudy(current, [part("h", "minor", "Changed"), part("a", "major", "Law"), { ...part("", "honors", "cum laude") }], ["h"]);
    expect(merged.map((p) => p.text)).toEqual(["Psychology", "Law", "cum laude"]);
    expect(merged[2]!.id).toMatch(/^\w{32}$/);
  });
});
