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
