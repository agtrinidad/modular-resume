import type { Content, ContentKind, LibraryItem } from "../document/types";

function searchable(content: Content): string {
  const values: string[] = [];
  const collect = (value: unknown, key = "") => {
    if (key === "kind" || key === "id") return;
    if (typeof value === "string" || typeof value === "number") values.push(String(value));
    else if (value && typeof value === "object") {
      for (const [name, inner] of Object.entries(value)) collect(inner, Array.isArray(value) ? key : name);
    }
  };
  collect(content);
  return values.join(" ");
}

/** Every word must appear somewhere in the item's text or tags. */
export function searchLibrary(
  items: LibraryItem[],
  { query, kind, archived }: { query: string; kind: ContentKind | ""; archived: boolean },
): LibraryItem[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  return items.filter((item) => {
    if ((kind && item.content.kind !== kind) || (item.archived && !archived)) return false;
    const text = `${searchable(item.content)} ${(item.tags ?? []).join(" ")}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
}
