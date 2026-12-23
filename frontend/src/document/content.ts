import type { Content, ContentKind, DateRange, DocItem, EntryContent, Layout, Library, SectionKind } from "./types";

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

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

export function dateText(dates: DateRange | undefined, style: Layout["date_format"] = "mon_yyyy"): string {
  const show = (date: DateRange["start"]) => {
    if (!date) return "";
    if (!date.month || style === "yyyy") return String(date.year);
    if (style === "mm_yyyy") return `${String(date.month).padStart(2, "0")}/${date.year}`;
    const month = MONTHS[date.month - 1]!;
    return `${style === "mon_yyyy" ? month.slice(0, 3) : month} ${date.year}`;
  };
  const end = dates?.present ? "Present" : show(dates?.end);
  return [...new Set([show(dates?.start), end])].filter(Boolean).join(" - ");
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

type Category = EntryContent["category"];

/** The words the importer goes by (importers/_entries.py), so both file a section the same way. */
const TITLE_WORDS: [RegExp, Category][] = [
  [/project/i, "project"], // before education: "Academic Projects"
  [/education|academic|degree/i, "education"],
  [/volunteer|community|service|civic/i, "volunteering"],
  [/award|hono|fellowship|scholarship|grant|achievement|accomplishment/i, "award"],
  [/certif|licens/i, "certification"],
  [/publication|presentation|patent|conference/i, "publication"],
  [/training|course|professional development/i, "training"],
  [/experience|employment|history|intern|appointment|work|military/i, "work"],
];

/** What a new entry in this section most likely is: by the title, then by what is already there. */
export function categoryFor(title: string, existing: readonly Category[]): Category {
  const named = TITLE_WORDS.find(([words]) => words.test(title))?.[1];
  const times = (category: Category) => existing.filter((other) => other === category).length;
  return named ?? [...existing].sort((a, b) => times(b) - times(a))[0] ?? "work";
}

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
