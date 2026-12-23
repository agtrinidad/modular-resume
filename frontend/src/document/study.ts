import type { Schema } from "../api/client";
import { sameValue } from "./content";
import { newId, type Content, type DateRange, type EntryContent } from "./types";

/**
 * The server decides how a degree reads (backend/modular_resume/schema/study.py). This copy exists
 * because the forms show that wording before anything is saved. Both read fixtures/study in their tests.
 */

export type StudyPart = Schema["StudyPart"];
export type StudyKind = Schema["StudyKind"];

export const DEGREE = "[degree]";
export const USUAL_WORDING = `Coursework toward ${DEGREE}`;
export const STATUS_NAMES: Record<Schema["EntryStatus"], string> = {
  not_stated: "Not stated", completed: "Finished", expected: "Still studying", not_completed: "Left before finishing",
};
const NO_DEGREE = "Attended, no degree completed";
const CLAIMS: readonly StudyKind[] = ["major", "minor", "concentration", "gpa", "honors"];
const ALONE: readonly StudyKind[] = ["gpa", "honors", "thesis", "other"];
const SUBJECTS: Partial<Record<StudyKind, [string, string]>> = {
  major: ["Major", "Majors"],
  minor: ["Minor", "Minors"],
  concentration: ["Concentration", "Concentrations"],
};
const LABELS: Partial<Record<StudyKind, string>> = { gpa: "GPA", coursework: "Coursework", thesis: "Thesis" };

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
export const filled = (part: StudyPart) => part.text.trim() !== "";

/** "Minor in Statistics" typed into the Minor field keeps its own words. */
function alreadyLabelled(part: StudyPart): boolean {
  const words = [part.label, ...(SUBJECTS[part.kind] ?? [LABELS[part.kind]])].filter((w): w is string => !!w);
  return (
    words.some((word) => new RegExp(`^${escaped(word)}(?:\\s+in\\b|\\s*:)`, "i").test(part.text)) ||
    (part.kind === "gpa" && /\bGPA\b/i.test(part.text))
  );
}

function lineOf(group: [StudyPart, ...StudyPart[]]): string {
  const [first] = group;
  const courses = first.kind === "coursework";
  const texts = group.map((p) => p.text.trim() + (p.in_progress && !courses ? " (in progress)" : ""));
  if (alreadyLabelled(first)) return texts[0]!;
  const joined = texts.join(courses ? ", " : "; ");
  const own = (first.label ?? "").trim().replace(/:+$/, "");
  const subject = SUBJECTS[first.kind];
  if (subject && !own) return group.length === 1 ? `${subject[0]} in ${joined}` : `${subject[1]}: ${joined}`;
  const label = (own || (LABELS[first.kind] ?? "")) + (courses && first.in_progress ? " in progress" : "");
  return label ? `${label}: ${joined}` : joined;
}

export const partLine = (part: StudyPart): string => lineOf([part]);

function groups(parts: readonly StudyPart[]): [StudyPart, ...StudyPart[]][] {
  const found: [StudyPart, ...StudyPart[]][] = [];
  const label = (part: StudyPart) => (part.label ?? "").trim();
  for (const part of parts.filter(filled)) {
    const joins = ([other]: [StudyPart, ...StudyPart[]]) =>
      !ALONE.includes(part.kind) &&
      other.kind === part.kind &&
      label(other) === label(part) &&
      (part.kind !== "coursework" || !!other.in_progress === !!part.in_progress) &&
      !alreadyLabelled(part) &&
      !alreadyLabelled(other);
    const group = found.find(joins);
    if (group) group.push(part);
    else found.push([part]);
  }
  return found;
}

interface Printed extends Required<Schema["PrintedStudy"]> {
  /** The first part on each of `lines`, so a click on a line can open it. */
  parts: StudyPart[];
}

export function printStudy(content: EntryContent, compact = false): Printed {
  const { dates, status } = content;
  let title = content.title + (content.descriptor ? ` (${content.descriptor})` : "");
  let [before_date, after_date] = ["", ""];
  if (status === "not_completed") {
    const wording = (content.unfinished_wording ?? "").trim() || USUAL_WORDING;
    title = wording.includes(DEGREE) && !title ? NO_DEGREE : wording.replaceAll(DEGREE, () => title);
    if (dates?.end && !dates.start) before_date = "Until";
  } else if (status === "expected" && !dates?.present) {
    if (!dates?.end) before_date = dates?.start ? "In progress since" : "In progress";
    else if (!dates.start) before_date = "Expected";
    else after_date = "(expected)";
  }
  const lines: string[] = [];
  const parts: StudyPart[] = [];
  let marks = -1;
  for (const group of groups(content.study ?? [])) {
    const { kind } = group[0];
    const line = lineOf(group);
    if (compact && SUBJECTS[kind] && title) title += `, ${line}`;
    else if (compact && (kind === "gpa" || kind === "honors") && marks >= 0) lines[marks] += ` | ${line}`;
    else {
      if (kind === "gpa" || kind === "honors") marks = lines.length;
      lines.push(line);
      parts.push(group[0]);
    }
  }
  return { title, lines, parts, before_date, after_date };
}

/** The degree as printed, without its study lines: "Coursework toward Bachelor of Arts". */
export const printedTitle = (content: EntryContent) => printStudy({ ...content, study: [], descriptor: "" }).title;

export const withStatus = (dates: string, printed: Schema["PrintedStudy"]) =>
  [printed.before_date, dates, printed.after_date].filter(Boolean).join(" ");

export type Fact = "dates" | "organization" | "title" | "status" | "study";

const claimKey = (p: StudyPart) => JSON.stringify([p.kind, (p.label ?? "").trim(), p.text.trim(), !!p.in_progress]);
const isClaim = (part: StudyPart) => CLAIMS.includes(part.kind) && filled(part);
export const claimsOf = (content: EntryContent) => (content.study ?? []).filter(isClaim);

/** Claims of `next` that `old` does not make. An old detail line with the same words makes it too. */
function newClaims(next: EntryContent, old: EntryContent, alsoDetails: boolean): StudyPart[] {
  const said = new Set(claimsOf(old).map(claimKey));
  const details = new Set(alsoDetails ? (old.details ?? []).map((line) => line.trim()) : []);
  return claimsOf(next).filter((p) => !said.has(claimKey(p)) && !details.has(partLine(p)));
}

const NO_DATES: DateRange = { start: null, end: null, present: false };
const statusOf = (c: EntryContent) => [
  c.status ?? "not_stated",
  c.status === "not_completed" ? (c.unfinished_wording ?? "").trim() : "",
];

function changed(next: EntryContent, old: EntryContent, alsoDetails: boolean): Fact[] {
  const facts: Fact[] = [];
  if (!sameValue(next.dates ?? NO_DATES, old.dates ?? NO_DATES)) facts.push("dates");
  if (next.organization !== old.organization) facts.push("organization");
  if (next.title !== old.title) facts.push("title");
  if (!sameValue(statusOf(next), statusOf(old))) facts.push("status");
  if (newClaims(next, old, alsoDetails).length > 0) facts.push("study");
  return facts;
}

/** The facts the server wants confirmed. Leaving a minor out is a choice, not a change. */
export const changedFacts = (next: EntryContent, old: EntryContent) => changed(next, old, false);

export const factsDiffer = (a: Content | undefined, b: Content | undefined) =>
  a?.kind === "entry" && b?.kind === "entry" && changedFacts(a, b).length > 0;

/** Facts stated neither by the document so far nor by the library, so each one is asked about once. */
export function newFacts(next: EntryContent, current: EntryContent, source: EntryContent): Fact[] {
  const sinceLibrary = changed(next, source, true);
  return changed(next, current, true).filter((fact) => (fact === "study" ? unseenClaims(next, current, source).length > 0 : sinceLibrary.includes(fact)));
}

/** Claims to ask about. Correcting a line that this document already states in its own way is not one of them. */
function unseenClaims(next: EntryContent, current: EntryContent, source: EntryContent): StudyPart[] {
  const own = new Set(newClaims(current, source, true).map((part) => part.id));
  const sinceLibrary = newClaims(next, source, true);
  return newClaims(next, current, true).filter((part) => sinceLibrary.includes(part) && !(part.id && own.has(part.id)));
}

/** Takes the named facts back to what the document said, and keeps everything else that was typed. */
export function withoutFacts(next: EntryContent, current: EntryContent, source: EntryContent, facts: readonly Fact[]): EntryContent {
  const back = { ...next };
  if (facts.includes("dates")) back.dates = current.dates;
  if (facts.includes("organization")) back.organization = current.organization;
  if (facts.includes("title")) back.title = current.title;
  if (facts.includes("status")) Object.assign(back, { status: current.status, unfinished_wording: current.unfinished_wording });
  if (facts.includes("study")) {
    const refused = new Set(unseenClaims(next, current, source));
    back.study = (next.study ?? []).flatMap((part) =>
      refused.has(part) ? (current.study ?? []).filter((old) => old.id === part.id) : [part],
    );
  }
  return back;
}

/** Rows that were added or cleared but hold no text. */
export function withoutBlankParts<C extends { kind: string }>(content: C): C {
  const study = (content as { study?: StudyPart[] }).study;
  return study?.some((part) => !filled(part)) ? { ...content, study: study.filter(filled) } : content;
}

export const hidePart = (hidden: readonly string[], id: string, hide: boolean) =>
  hide ? [...hidden.filter((other) => other !== id), id] : hidden.filter((other) => other !== id);

export const hiddenPartsOf = (content: EntryContent, hidden: readonly string[]) =>
  (content.study ?? []).filter((part) => filled(part) && hidden.includes(part.id ?? ""));

export const withoutHidden = (content: EntryContent, hidden: readonly string[]): EntryContent =>
  hidden.length === 0 ? content : { ...content, study: (content.study ?? []).filter((p) => !hidden.includes(p.id ?? "")) };

/** True for "Bachelor of Arts in Sociology" and "Sociology", but not for "Art" in "Bachelor of Arts". */
export function titleNames(title: string, subject: string): boolean {
  const words = subject.trim();
  return words !== "" && new RegExp(`(?<![\\p{L}\\p{N}])${escaped(words)}(?![\\p{L}\\p{N}])`, "iu").test(title);
}

const LINE_KINDS: [RegExp, StudyKind][] = [
  [/\bGPA\b/i, "gpa"],
  [/^minors?$/i, "minor"],
  [/^(double )?majors?$/i, "major"],
  [/^(concentrations?|speciali[sz]ation|track|emphasis)$/i, "concentration"],
  [/^((relevant|selected|key) )?(coursework|courses)( in progress)?$/i, "coursework"],
  [/^((academic|latin) )?hono(u)?rs$/i, "honors"],
  [/^(thesis|dissertation|capstone)( title)?$/i, "thesis"],
];

/** The part an old detail line amounts to, or null. Only when it would still print the same words. */
export function partFromLine(line: string): StudyPart | null {
  const whole = line.trim();
  const [, label = "", text = ""] =
    /^(minor|major|concentration) in (.+)$/i.exec(whole) ?? /^([^:]{1,40}):\s*(.+)$/.exec(whole) ?? (/\bGPA\b/i.test(whole) && whole.length < 40 ? ["", whole, whole] : []);
  const kind = LINE_KINDS.find(([words]) => words.test(label))?.[1];
  if (!kind) return null;
  const part = (own: string, words: string, in_progress = false): StudyPart => ({ id: newId(), kind, label: own, text: words, in_progress });
  const tries = [
    part("", text), part("", text, true), part(label, text), part(label.replace(/ in progress$/i, ""), text, true), part("", whole),
  ];
  return tries.find((found) => partLine(found) === whole) ?? null;
}

/** Moves the detail lines that name a minor, a GPA and the like into fields of their own. */
export function moveDetails(content: EntryContent): EntryContent {
  const found = (content.details ?? []).map((line) => [line, partFromLine(line)] as const);
  return {
    ...content,
    details: found.flatMap(([line, part]) => (part ? [] : [line])),
    study: [...(content.study ?? []), ...found.flatMap(([, part]) => part ?? [])],
  };
}

/**
 * A returned list replaces the old one, except that a part hidden in this document always stays as it
 * was: whoever edited the text never saw it, so leaving it out says nothing.
 */
export function mergeStudy(current: readonly StudyPart[], returned: readonly StudyPart[], hidden: readonly string[]): StudyPart[] {
  const isHidden = (part: StudyPart) => !!part.id && hidden.includes(part.id);
  const kept = new Map(current.filter(isHidden).map((part) => [part.id, part]));
  const seen = new Set<string>();
  const merged = returned.flatMap((part): StudyPart[] => {
    const id = part.id || newId();
    if (seen.has(id)) return [];
    seen.add(id);
    return [kept.get(id) ?? { ...part, id }];
  });
  current.forEach((part, index) => {
    if (!isHidden(part) || seen.has(part.id!)) return;
    // Next to the neighbour it used to follow, or first when none of those is left.
    const before = current.slice(0, index).reverse().find((p) => merged.some((m) => m.id === p.id));
    merged.splice(merged.findIndex((m) => m.id === before?.id) + 1, 0, part);
    seen.add(part.id!);
  });
  return merged;
}
