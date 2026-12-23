import type { Content, ContentKind, DateRange, DocItem, EntryContent, Library, SectionKind } from "./types";

/** Key order and missing versus null fields do not count as a difference. */
export function sameValue(a: unknown, b: unknown): boolean {
  if (Object.is(a, b) || (a == null && b == null)) return true;
  if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const left = a as Record<string, unknown>;
  const right = b as Record<string, unknown>;
  const keys = new Set([...Object.keys(left), ...Object.keys(right)]);
  return [...keys].every((key) => sameValue(left[key], right[key]));
}

export function contentOf(item: DocItem, library: Library): Content | undefined {
  if (item.mode === "edited" && item.override) return item.override;
  return library.get(item.library_id)?.content;
}

export function wordingOf(content: Content, phrasingId: string | null): string {
  if (content.kind !== "bullet" && content.kind !== "text") return "";
  return content.phrasings?.find((p) => p.id === phrasingId)?.text ?? content.text;
}

/** Edits the wording in use, so an alternate wording never overwrites the main one. */
export function withWording(content: Content, phrasingId: string | null, text: string): Content {
  if (content.kind !== "bullet" && content.kind !== "text") return content;
  if (content.phrasings?.some((p) => p.id === phrasingId)) {
    const phrasings = content.phrasings.map((p) => (p.id === phrasingId ? { ...p, text } : p));
    return { ...content, phrasings };
  }
  return { ...content, text };
}

export function factsDiffer(a: Content | undefined, b: Content | undefined): boolean {
  if (a?.kind !== "entry" || b?.kind !== "entry") return false;
  return !(
    a.organization === b.organization &&
    a.title === b.title &&
    sameValue(a.dates ?? { present: false }, b.dates ?? { present: false })
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function dateText(dates: DateRange | undefined): string {
  const show = (date: DateRange["start"]) =>
    date ? [date.month ? MONTHS[date.month - 1] : "", date.year].filter(Boolean).join(" ") : "";
  const end = dates?.present ? "Present" : show(dates?.end);
  return [show(dates?.start), end].filter(Boolean).join(" - ");
}

export function entryName(entry: EntryContent): string {
  return [entry.organization, entry.title].filter(Boolean).join(", ") || "Untitled entry";
}

export function contentLabel(content: Content | undefined, phrasingId: string | null = null): string {
  if (!content) return "Missing library item";
  switch (content.kind) {
    case "profile":
      return content.name || "Contact details";
    case "entry":
      return entryName(content);
    case "skill":
      return [content.label, (content.items ?? []).join(", ")].filter(Boolean).join(": ");
    default:
      return wordingOf(content, phrasingId) || "Empty";
  }
}

export const KIND_NAMES: Record<ContentKind, string> = {
  profile: "Contact details",
  entry: "Entry",
  bullet: "Bullet",
  text: "Text",
  skill: "Skill line",
};

export const KIND_FOR_SECTION: Record<SectionKind, ContentKind> = {
  entries: "entry",
  bullets: "bullet",
  text: "text",
  skills: "skill",
};

export const CATEGORY_NAMES: Record<EntryContent["category"], string> = {
  work: "Work",
  education: "Education",
  project: "Project",
  award: "Award",
  certification: "Certification",
  publication: "Publication",
  volunteering: "Volunteering",
  training: "Training",
  career_break: "Career break",
  other: "Other",
};

/** Commas inside parentheses belong to the item: "Python (pandas, NumPy)". */
export function splitItems(text: string): string[] {
  const items: string[] = [];
  let depth = 0;
  let current = "";
  for (const char of text) {
    if (char === "(") depth += 1;
    if (char === ")") depth = Math.max(0, depth - 1);
    if (char === "," && depth === 0) {
      items.push(current);
      current = "";
    } else current += char;
  }
  return [...items, current].map((item) => item.trim()).filter(Boolean);
}
