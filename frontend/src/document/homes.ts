import { KIND_FOR_SECTION, contentLabel, contentOf } from "./content";
import type { MoveTarget } from "./edit";
import type { Draft, Library, LibraryItem } from "./types";

/** Every list of the document that can hold a library item, with the bullet's own job first. */
export function homesFor(draft: Draft, source: Pick<LibraryItem, "content" | "parent_id">, library: Library): MoveTarget[] {
  const { kind } = source.content;
  const own: MoveTarget[] = [];
  const others: MoveTarget[] = [];
  for (const section of draft.sections) {
    const name = section.title || "Untitled section";
    if (KIND_FOR_SECTION[section.kind] === kind) others.push({ listId: section.id, label: name });
    if (kind !== "bullet" || section.kind !== "entries") continue;
    for (const entry of section.items) {
      const target = { listId: entry.id, label: `${name}: ${contentLabel(contentOf(entry, library))}` };
      (entry.library_id === source.parent_id ? own : others).push(target);
    }
  }
  return [...own, ...others];
}

/** True when the item sits in its own job, or never had one. A bullet elsewhere should say where it came from. */
export function isAtHome(draft: Draft, source: Pick<LibraryItem, "parent_id">, listId: string): boolean {
  if (!source.parent_id) return true;
  return draft.sections.some((s) => s.items.some((entry) => entry.id === listId && entry.library_id === source.parent_id));
}

export interface Presence {
  /** Ids of the item, its entry or its section that keep it off the page. */
  hidden: string[];
  condensed: boolean;
}

/** Null when the document does not hold the item. The most visible copy counts. */
export function presence(draft: Draft, libraryId: string): Presence | null {
  const found: Presence[] = [];
  for (const section of draft.sections) {
    for (const item of section.items) {
      const own = [section, item];
      const at = (parts: { id: string; visible: boolean }[], condensed: boolean) =>
        found.push({ hidden: parts.filter((p) => !p.visible).map((p) => p.id), condensed });
      if (item.library_id === libraryId) at(own, false);
      for (const child of item.children) if (child.library_id === libraryId) at([...own, child], section.condensed);
    }
  }
  return found.sort((a, b) => a.hidden.length - b.hidden.length || Number(a.condensed) - Number(b.condensed))[0] ?? null;
}

export function reveal(draft: Draft, ids: readonly string[]): Draft {
  const show = <T extends { id: string; visible: boolean }>(part: T): T => (ids.includes(part.id) ? { ...part, visible: true } : part);
  return {
    ...draft,
    sections: draft.sections.map((s) => ({
      ...show(s),
      items: s.items.map((i) => ({ ...show(i), children: i.children.map(show) })),
    })),
  };
}
