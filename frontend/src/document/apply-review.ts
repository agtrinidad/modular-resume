import type { Schema } from "../api/client";
import { contentOf, withWording } from "./content";
import { overrideItem, updateItem, updateSection } from "./edit";
import { mergeStudy, type StudyPart } from "./study";
import type { Content, DocItem, Draft, Library } from "./types";

type Change = Schema["MarkdownChange"];

function withField(content: Content, item: DocItem, change: Change): Content {
  const { kind } = content;
  if (kind === "bullet" || kind === "text") return withWording(content, item.phrasing_id, String(change.value));
  if (kind === "entry" && change.field === "study") {
    return { ...content, study: mergeStudy(content.study ?? [], change.value as StudyPart[], item.hidden_parts) };
  }
  // The server built the value for this field of this kind of content.
  return { ...content, [change.field]: change.value } as Content;
}

/** Gives placed lines new text, for returned lines the user matched by hand. */
export function replaceWords(draft: Draft, library: Library, swaps: readonly (readonly [string, Content])[]): Draft {
  return swaps.reduce(
    (old, [id, next]) =>
      updateItem(old, id, (item) => {
        const source = library.get(item.library_id);
        const content = contentOf(item, library);
        if (!source || !content || content.kind !== next.kind) return item;
        const isLine = next.kind === "bullet" || next.kind === "text";
        return overrideItem(item, source, isLine ? withWording(content, item.phrasing_id, next.text) : next);
      }),
    draft,
  );
}

/** Puts accepted changes into the draft as edits of this document only. */
export function applyChanges(draft: Draft, library: Library, changes: readonly Change[]): Draft {
  return changes.reduce((old, change) => {
    if (change.field === "section_title") return updateSection(old, change.item_id, { title: String(change.value) });
    return updateItem(old, change.item_id, (item) => {
      const source = library.get(item.library_id);
      const content = contentOf(item, library);
      // Accepting a changed employer, title or date in the review is the confirmation it needs.
      if (!source || !content) return item;
      const edited = overrideItem(item, source, withField(content, item, change), change.is_fact);
      // The server compares with the text this edit began from, which may be older than the library's.
      return change.is_fact && edited.mode === "edited" ? { ...edited, facts_confirmed: true } : edited;
    });
  }, draft);
}
