import type { Schema } from "../api/client";

export type Content = Schema["LibraryItem"]["content"];
export type ContentKind = Content["kind"];
export type EntryContent = Schema["EntryContent"];
export type ProfileContent = Schema["ProfileContent"];
export type WordedContent = Schema["BulletContent"] | Schema["TextContent"];
export type LibraryItem = Schema["LibraryItem"];
export type Library = ReadonlyMap<string, LibraryItem>;
export type Layout = Schema["LayoutSettings"];
export type SectionKind = Schema["SectionKind"];
export type DateRange = Schema["DateRange"];

/** The generated types mark fields with defaults as optional; the editor needs them present. */
export interface DocItem {
  id: string;
  library_id: string;
  mode: "shared" | "edited";
  source_revision: number;
  override: Content | null;
  facts_confirmed: boolean;
  phrasing_id: string | null;
  /** Study parts left out of this document only; the entry itself can stay shared. */
  hidden_parts: string[];
  visible: boolean;
  show_origin: boolean;
  children: DocItem[];
}

export interface DocSection {
  id: string;
  kind: SectionKind;
  title: string;
  visible: boolean;
  condensed: boolean;
  condensed_location: boolean;
  title_first: boolean;
  items: DocItem[];
}

export interface Draft {
  type: Schema["DocumentType"];
  title: string;
  template_id: string;
  layout: Layout;
  profile: DocItem | null;
  sections: DocSection[];
  letter: Schema["LetterBody"] | null;
  direction_id: string | null;
  application_id: string | null;
  preset_id: string | null;
}

export const newId = () => crypto.randomUUID().replaceAll("-", "");

export const DEFAULT_LAYOUT: Layout = {
  paper: "us-letter",
  font: "PT Serif",
  font_size_pt: 9,
  line_spacing: 1,
  section_spacing_pt: 8,
  entry_spacing_pt: 8,
  margin_x_in: 0.5,
  margin_y_in: 0.5,
  date_format: "month_yyyy",
  page_limit: 1,
  location_place: "beside",
  study_style: "lines",
};

function toItem(item: Schema["DocItem-Output"]): DocItem {
  return {
    ...item,
    id: item.id ?? newId(),
    override: item.override ?? null,
    phrasing_id: item.phrasing_id ?? null,
    hidden_parts: item.hidden_parts ?? [],
    children: (item.children ?? []).map(toItem),
  };
}

export function toDraft(document: Schema["Document-Output"]): Draft {
  return {
    type: document.type,
    title: document.title,
    template_id: document.template_id,
    layout: document.layout ?? DEFAULT_LAYOUT,
    profile: document.profile ? toItem(document.profile) : null,
    sections: (document.sections ?? []).map((section) => ({
      ...section,
      id: section.id ?? newId(),
      items: (section.items ?? []).map(toItem),
    })),
    letter: document.letter ?? null,
    direction_id: document.direction_id ?? null,
    application_id: document.application_id ?? null,
    preset_id: document.preset_id ?? null,
  };
}
