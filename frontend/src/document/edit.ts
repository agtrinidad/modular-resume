import { contentLabel, contentOf, sameValue } from "./content";
import { factsDiffer, newFacts } from "./study";
import { newId, type Content, type DocItem, type DocSection, type Draft, type Library, type LibraryItem } from "./types";

/** A list is named by its owner: "sections", a section id, or an entry's item id for its bullets. */
export const SECTIONS = "sections";

export function newItem(source: LibraryItem, options: Partial<DocItem> = {}): DocItem {
  return {
    id: newId(),
    library_id: source.id,
    mode: "shared",
    source_revision: source.revision,
    override: null,
    facts_confirmed: false,
    phrasing_id: null,
    hidden_parts: [],
    visible: true,
    show_origin: false,
    children: [],
    ...options,
  };
}

export function overrideItem(
  item: DocItem,
  source: LibraryItem,
  content: Content,
  factsConfirmed = false,
): DocItem {
  if (sameValue(content, source.content)) return resetItem(item, source);
  const current = (item.mode === "edited" && item.override) || source.content;
  const entries = content.kind === "entry" && current.kind === "entry" && source.content.kind === "entry";
  const asks = entries && newFacts(content, current, source.content as typeof current).length > 0;
  const differs = factsDiffer(content, source.content) || factsDiffer(content, current);
  return {
    ...item,
    mode: "edited",
    override: content,
    source_revision: item.mode === "edited" ? item.source_revision : source.revision,
    // An earlier yes was about other facts, so the server gets to refuse one nobody was asked about.
    facts_confirmed: (item.facts_confirmed && !asks) || (factsConfirmed && differs),
  };
}

export function resetItem(item: DocItem, source: LibraryItem): DocItem {
  const { content } = source;
  const phrasings = content.kind === "bullet" || content.kind === "text" ? content.phrasings : [];
  return {
    ...item,
    mode: "shared",
    override: null,
    source_revision: source.revision,
    facts_confirmed: false,
    phrasing_id: phrasings?.some((p) => p.id === item.phrasing_id) ? item.phrasing_id : null,
  };
}

/** Keeps the edited copy after the shared text moved on, so the notice goes away. */
export function acknowledgeShared(item: DocItem, source: LibraryItem): DocItem {
  const differs = factsDiffer(item.override ?? undefined, source.content);
  return {
    ...item,
    source_revision: source.revision,
    facts_confirmed: item.facts_confirmed || differs,
  };
}

function mapItems(items: DocItem[], id: string, change: (item: DocItem) => DocItem): DocItem[] {
  return items.map((item) => {
    if (item.id === id) return change(item);
    if (!item.children.some((child) => child.id === id)) return item;
    return { ...item, children: mapItems(item.children, id, change) };
  });
}

export function updateItem(draft: Draft, id: string, change: (item: DocItem) => DocItem): Draft {
  if (draft.profile?.id === id) return { ...draft, profile: change(draft.profile) };
  return {
    ...draft,
    sections: draft.sections.map((s) => ({ ...s, items: mapItems(s.items, id, change) })),
  };
}

export function updateSection(draft: Draft, id: string, patch: Partial<DocSection>): Draft {
  return { ...draft, sections: draft.sections.map((s) => (s.id === id ? { ...s, ...patch } : s)) };
}

export function allItems(draft: Draft): DocItem[] {
  const placed = draft.sections.flatMap((s) => s.items.flatMap((i) => [i, ...i.children]));
  return draft.profile ? [draft.profile, ...placed] : placed;
}

export interface Place {
  item: DocItem;
  section: DocSection;
  entry: DocItem | null;
  listId: string;
}

export function findPlace(draft: Draft, id: string): Place | null {
  for (const section of draft.sections) {
    for (const item of section.items) {
      if (item.id === id) return { item, section, entry: null, listId: section.id };
      const child = item.children.find((c) => c.id === id);
      if (child) return { item: child, section, entry: item, listId: item.id };
    }
  }
  return null;
}

function updateList(draft: Draft, listId: string, change: (items: DocItem[]) => DocItem[]): Draft {
  return {
    ...draft,
    sections: draft.sections.map((section) => {
      if (section.id === listId) return { ...section, items: change(section.items) };
      if (!section.items.some((item) => item.id === listId)) return section;
      const items = section.items.map((item) =>
        item.id === listId ? { ...item, children: change(item.children) } : item,
      );
      return { ...section, items };
    }),
  };
}

function shifted<T>(list: T[], from: number, to: number): T[] {
  const moving = list[from];
  if (moving === undefined || to < 0 || to >= list.length || from === to) return list;
  const rest = list.filter((_, index) => index !== from);
  return [...rest.slice(0, to), moving, ...rest.slice(to)];
}

export function reorder(draft: Draft, listId: string, from: number, to: number): Draft {
  if (listId === SECTIONS) return { ...draft, sections: shifted(draft.sections, from, to) };
  return updateList(draft, listId, (items) => shifted(items, from, to));
}

/** At the end of the list, or right after the item named by `after`. */
export function addItems(draft: Draft, listId: string, items: DocItem[], after?: string): Draft {
  return updateList(draft, listId, (existing) => {
    const place = existing.findIndex((item) => item.id === after) + 1 || existing.length;
    return [...existing.slice(0, place), ...items, ...existing.slice(place)];
  });
}

export function removeItem(draft: Draft, id: string): Draft {
  if (draft.profile?.id === id) return { ...draft, profile: null };
  const place = findPlace(draft, id);
  return place ? updateList(draft, place.listId, (items) => items.filter((i) => i.id !== id)) : draft;
}

export function addSection(draft: Draft, kind: DocSection["kind"], title: string): Draft {
  const section: DocSection = { id: newId(), kind, title, visible: true, condensed: false, condensed_location: false, title_first: false, items: [] };
  return { ...draft, sections: [...draft.sections, section] };
}

export function removeSection(draft: Draft, id: string): Draft {
  return { ...draft, sections: draft.sections.filter((s) => s.id !== id) };
}

export interface MoveTarget {
  listId: string;
  label: string;
}

/** Every other list in the document that can hold this item. */
export function moveTargets(draft: Draft, id: string, library: Library): MoveTarget[] {
  const place = findPlace(draft, id);
  if (!place) return [];
  const isBullet = place.entry !== null || place.section.kind === "bullets";
  const targets = draft.sections.flatMap((section): MoveTarget[] => {
    const name = section.title || "Untitled section";
    if (!isBullet) {
      return section.kind === place.section.kind ? [{ listId: section.id, label: name }] : [];
    }
    if (section.kind === "bullets") return [{ listId: section.id, label: name }];
    if (section.kind !== "entries") return [];
    return section.items.map((entry) => ({
      listId: entry.id,
      label: `${name}: ${contentLabel(contentOf(entry, library))}`,
    }));
  });
  return targets.filter((target) => target.listId !== place.listId);
}

/** A bullet leaving its entry for a bullets section says where it came from. */
export function relocate(draft: Draft, id: string, listId: string): Draft {
  const place = findPlace(draft, id);
  if (!place || place.listId === listId) return draft;
  const target = draft.sections.find((s) => s.id === listId);
  const item = { ...place.item, show_origin: target?.kind === "bullets" };
  return addItems(removeItem(draft, id), listId, [item]);
}
