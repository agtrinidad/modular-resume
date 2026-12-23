import { createContext, useContext } from "react";
import type { Schema } from "../api/client";
import type { Content, DocItem, Draft, Library, LibraryItem } from "../document/types";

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
  updateEverywhere: (item: DocItem) => Promise<void>;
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
