import { createContext, useContext } from "react";
import type { Schema } from "../api/client";
import type { Content, DocItem, Draft, Library, LibraryItem } from "../document/types";

/** `excerpt` or `part_id` picks one line when the field holds several. */
export type FieldTarget = Pick<Schema["Finding"], "item_id" | "section_id" | "field"> & { excerpt?: string; part_id?: string };

export interface EditorApi {
  documentId: string;
  draft: Draft;
  library: Library;
  statuses: ReadonlyMap<string, Schema["ItemStatus"]>;
  /** `tag` joins a run of typing into one undo step. */
  change: (edit: (draft: Draft) => Draft, tag?: string) => void;
  /** Edits an item for this document only. */
  editContent: (item: DocItem, content: Content, field: string, factsConfirmed?: boolean) => void;
  reset: (item: DocItem) => void;
  /** `agreed` skips the question when the user has already answered it. */
  updateEverywhere: (item: DocItem, agreed?: boolean) => Promise<void>;
  /** Registers typing that is not in the draft yet, so leaving applies it first. Null when done. */
  hold: (id: string, apply: (() => Promise<void>) | null) => void;
  /** Opens the field and puts the cursor in it. */
  goTo: (target: FieldTarget) => void;
  /** Saves new text to the library first and returns the item to place here. */
  create: (content: Content, parentId?: string | null) => Promise<LibraryItem>;
  refreshLibrary: () => Promise<void>;
  /** Shows a short message with the last action, next to Undo. */
  say: (message: string) => void;
  collapsed: ReadonlySet<string>;
  toggleCollapsed: (id: string) => void;
}

export const EditorContext = createContext<EditorApi | null>(null);

export function useEditor(): EditorApi {
  const editor = useContext(EditorContext);
  if (!editor) throw new Error("useEditor needs an EditorContext");
  return editor;
}
