import { useState } from "react";
import { KIND_NAMES, contentLabel, dateText } from "../document/content";
import { allItems, newItem } from "../document/edit";
import type { ContentKind, DocItem, LibraryItem } from "../document/types";
import { searchLibrary } from "../library/search";
import { Dialog } from "../ui/Dialog";
import { CheckField, TextField } from "../ui/fields";
import { Empty } from "../ui/States";
import { useEditor } from "./EditorContext";

interface Props {
  kind: ContentKind;
  /** The entry being filled, whose own bullets come first. */
  parentId?: string;
  showOrigin?: boolean;
  onAdd: (items: DocItem[]) => void;
  onClose: () => void;
}

export function LibraryPicker({ kind, parentId, showOrigin = false, onAdd, onClose }: Props) {
  const { library, draft } = useEditor();
  const [query, setQuery] = useState("");
  const [withBullets, setWithBullets] = useState(true);
  const [added, setAdded] = useState("");
  const items = [...library.values()];
  const all = searchLibrary(items, { query: "", kind, archived: false });
  const own = (item: LibraryItem) => (parentId && item.parent_id === parentId ? 0 : 1);
  const found = searchLibrary(all, { query, kind, archived: false }).sort((a, b) => own(a) - own(b));
  const here = new Set(allItems(draft).map((item) => item.library_id));
  const add = (item: LibraryItem) => {
    const children =
      kind === "entry" && withBullets
        ? items.filter((i) => i.parent_id === item.id && i.content.kind === "bullet" && !i.archived).map((i) => newItem(i))
        : [];
    onAdd([newItem(item, { children, show_origin: showOrigin && !!item.parent_id })]);
    setAdded(`Added ${contentLabel(item.content)}`);
  };
  return (
    <Dialog title={`Add from library: ${KIND_NAMES[kind].toLowerCase()}`} wide onClose={onClose}>
      {all.length === 0 ? (
        <Empty>Your library has none of these yet. Close this and write a new one.</Empty>
      ) : (
        <>
          <TextField label="Search text and tags" type="search" value={query} onChange={setQuery} />
          {kind === "entry" && <CheckField label="Bring its bullets too" checked={withBullets} onChange={setWithBullets} />}
          {found.length === 0 && <Empty>No item matches. Try fewer words.</Empty>}
        </>
      )}
      <ul className="plain">
        {found.map((item) => {
          const label = contentLabel(item.content);
          const parent = item.parent_id && item.parent_id !== parentId ? library.get(item.parent_id) : undefined;
          const notes = [
            item.content.kind === "entry" && dateText(item.content.dates),
            parent && `From ${contentLabel(parent.content)}`,
            here.has(item.id) && "Already in this document",
          ].filter(Boolean);
          return (
            <li key={item.id} className="pick-row">
              <div>
                <p>{label}</p>
                {notes.length > 0 && <p className="hint">{notes.join(". ")}</p>}
              </div>
              <button type="button" className="btn" aria-label={`Add ${label}`} onClick={() => add(item)}>
                Add
              </button>
            </li>
          );
        })}
      </ul>
      <p role="status">{added}</p>
    </Dialog>
  );
}
