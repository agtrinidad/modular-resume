import type { Schema } from "../api/client";
import { contentOf, withWording } from "./content";
import { overrideItem, updateItem, updateSection } from "./edit";
import type { Content, DocItem, Draft, Library } from "./types";

type Change = Schema["MarkdownChange"];

function withField(content: Content, item: DocItem, change: Change): Content {
  const { kind } = content;
  if (kind === "bullet" || kind === "text") return withWording(content, item.phrasing_id, String(change.value));
  // The server built the value for this field of this kind of content.
  return { ...content, [change.field]: change.value } as Content;
}

/** Puts accepted changes into the draft as edits of this document only. */
export function applyChanges(draft: Draft, library: Library, changes: readonly Change[]): Draft {
  return changes.reduce((old, change) => {
    if (change.field === "section_title") return updateSection(old, change.item_id, { title: String(change.value) });
    return updateItem(old, change.item_id, (item) => {
      const source = library.get(item.library_id);
      const content = contentOf(item, library);
      // Accepting a changed employer, title or date in the review is the confirmation it needs.
      return source && content ? overrideItem(item, source, withField(content, item, change), change.is_fact) : item;
    });
  }, draft);
}
