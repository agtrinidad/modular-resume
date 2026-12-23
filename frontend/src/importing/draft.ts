import type { Schema } from "../api/client";
import { categoryFor, splitItems } from "../document/content";
import { withoutBlankParts } from "../document/study";
import type { EntryContent } from "../document/types";
import { blankContent } from "../ui/ContentFields";

export type ImportDraft = Schema["ImportDraft"];
export type ImportSection = Schema["ImportSection"];
export type ImportEntry = Schema["ImportEntry"];

/** Where an unassigned line can go: "section" or "section/entry", or a new section. */
export interface LineTarget {
  value: string;
  label: string;
}

export const NEW_SECTION = "new";

export function changeSection(draft: ImportDraft, index: number, change: (s: ImportSection) => ImportSection): ImportDraft {
  return { ...draft, sections: (draft.sections ?? []).map((s, i) => (i === index ? change(s) : s)) };
}

export function changeEntry(section: ImportSection, index: number, change: (e: ImportEntry) => ImportEntry): ImportSection {
  return { ...section, entries: (section.entries ?? []).map((e, i) => (i === index ? change(e) : e)) };
}

export const categoryOf = (section: ImportSection) => categoryFor(section.title, (section.entries ?? []).map((e) => e.content.category));

const nameOf = (entry: ImportEntry) => entry.content.organization || entry.content.title || "Untitled entry";

export function lineTargets(draft: ImportDraft): LineTarget[] {
  const targets = (draft.sections ?? []).flatMap((section, s): LineTarget[] => {
    const title = section.title || "Untitled section";
    if (section.kind !== "entries") return [{ value: `${s}`, label: title }];
    return [
      ...(section.entries ?? []).map((entry, e) => ({ value: `${s}/${e}`, label: `${title}: bullet under ${nameOf(entry)}` })),
      { value: `${s}`, label: `${title}: as a new entry` },
    ];
  });
  return [...targets, { value: NEW_SECTION, label: "A new text section" }];
}

const withoutMarker = (text: string) => text.replace(/^\s*[\u2022\u25cf\u25aa\u2023*-]\s+/, "").trim();

export function parseSkill(text: string): Schema["SkillContent"] {
  const [, label = "", items = text] = /^([^:]{1,40}):\s*(.+)$/.exec(text) ?? [];
  return { kind: "skill", label: label.trim(), items: splitItems(items) };
}

export function placeLine(draft: ImportDraft, lineNumber: number, target: string): ImportDraft {
  const line = draft.source.find((l) => l.number === lineNumber);
  if (!line) return draft;
  const text = withoutMarker(line.text);
  const rest = { ...draft, unassigned: (draft.unassigned ?? []).filter((n) => n !== lineNumber) };
  if (target === NEW_SECTION) {
    const section: ImportSection = {
      title: "Additional", kind: "text", entries: [], texts: [text], skills: [], source_lines: [lineNumber],
    };
    return { ...rest, sections: [...(draft.sections ?? []), section] };
  }
  const [s = 0, e] = target.split("/").map(Number);
  return changeSection(rest, s, (section) => {
    if (e !== undefined) {
      return changeEntry(section, e, (entry) => ({
        ...entry,
        bullets: [...(entry.bullets ?? []), text],
        source_lines: [...(entry.source_lines ?? []), lineNumber],
      }));
    }
    if (section.kind === "entries") {
      const entry = newEntry({ title: text, category: categoryOf(section) });
      return { ...section, entries: [...(section.entries ?? []), { ...entry, source_lines: [lineNumber] }] };
    }
    const source_lines = [...(section.source_lines ?? []), lineNumber];
    if (section.kind === "skills") return { ...section, source_lines, skills: [...(section.skills ?? []), parseSkill(text)] };
    return { ...section, source_lines, texts: [...(section.texts ?? []), text] };
  });
}

export function newEntry(patch: Partial<EntryContent> = {}): ImportEntry {
  const content = { ...(blankContent("entry") as EntryContent), ...patch };
  return { content, bullets: [], source_lines: [], uncertain_fields: [] };
}

export const withoutBlanks = (draft: ImportDraft): ImportDraft => ({
  ...draft,
  sections: (draft.sections ?? []).map((s) => ({
    ...s,
    entries: (s.entries ?? []).map((e) => ({ ...e, content: withoutBlankParts(e.content) })),
  })),
});

export function countDraft(draft: ImportDraft) {
  const sections = draft.sections ?? [];
  const entries = sections.flatMap((s) => s.entries ?? []);
  return {
    sections: sections.length,
    entries: entries.length,
    bullets: entries.reduce((n, e) => n + (e.bullets?.length ?? 0), 0),
    uncertain:
      (draft.uncertain_profile_fields?.length ?? 0) + entries.reduce((n, e) => n + (e.uncertain_fields?.length ?? 0), 0),
    unassigned: draft.unassigned?.length ?? 0,
  };
}
