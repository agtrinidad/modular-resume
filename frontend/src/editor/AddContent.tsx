import { useState } from "react";
import { categoryFor, contentOf } from "../document/content";
import { addItems, newItem } from "../document/edit";
import type { ContentKind, LibraryItem } from "../document/types";
import { AreaField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { AddDialog } from "./AddDialog";
import { useEditor } from "./EditorContext";
import { LibraryPicker } from "./LibraryPicker";

const NOUN: Record<ContentKind, string> = {
  profile: "contact details",
  entry: "entry",
  bullet: "bullet",
  text: "paragraph",
  skill: "skill line",
};

interface Props {
  listId: string;
  kind: ContentKind;
  /** Name of the entry or section, for button names. */
  place: string;
  /** Set for bullets under an entry. */
  parentId?: string;
}

/** Writes one line after another without leaving the outline. */
export function Composer({ kind, onAdd, onDone }: { kind: ContentKind; onAdd: (text: string) => Promise<void>; onDone: () => void }) {
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();
  const save = async () => {
    if (!text.trim() || busy) return;
    if (await run(() => onAdd(text.trim()))) setText("");
  };
  return (
    <div
      className="composer stack-small"
      data-local
      onKeyDown={(event) => {
        if (event.key === "Escape") onDone();
      }}
    >
      <AreaField
        label={`New ${NOUN[kind]}`}
        hint="Press Enter to add it and write another"
        singleParagraph
        value={text}
        onChange={setText}
        inputRef={(element) => {
          if (element && !element.dataset.ready) {
            element.dataset.ready = "true";
            element.focus();
          }
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") void save();
        }}
      />
      {error && <ErrorNote error={error} />}
      <div className="row">
        <button type="button" className="btn btn-primary" disabled={busy || !text.trim()} onClick={() => void save()}>
          Add {NOUN[kind]}
        </button>
        <button type="button" className="btn" onClick={onDone}>
          Done
        </button>
      </div>
    </div>
  );
}

export function AddContent({ listId, kind, place, parentId }: Props) {
  const { change, create, draft, library } = useEditor();
  const [open, setOpen] = useState<"new" | "library" | null>(null);
  const section = draft.sections.find((s) => s.id === listId);
  const categories = (section?.items ?? []).flatMap((item) => {
    const content = contentOf(item, library);
    return content?.kind === "entry" ? [content.category] : [];
  });
  const isLine = kind === "bullet" || kind === "text";
  const put = (source: LibraryItem) =>
    change((old) => addItems(old, listId, [newItem(source, { show_origin: kind === "bullet" && !parentId && !!source.parent_id })]));
  // A bullet in a mixed section can name the entry it came from, so it gets the full form.
  const quiet = parentId ? "btn btn-plain" : "btn";
  const inline = isLine && !(kind === "bullet" && !parentId);
  return (
    <div className="add-content">
      {open === "new" && inline ? (
        <Composer
          kind={kind}
          onDone={() => setOpen(null)}
          onAdd={async (text) => put(await create({ kind: kind as "bullet" | "text", text, phrasings: [] }, parentId ?? null))}
        />
      ) : (
        <div className="row">
          <button type="button" className={quiet} aria-label={`New ${NOUN[kind]} in ${place}`} onClick={() => setOpen("new")}>
            New {NOUN[kind]}
          </button>
          <button type="button" className={quiet} aria-label={`Add from library to ${place}`} onClick={() => setOpen("library")}>
            Add from library
          </button>
        </div>
      )}
      {open === "new" && !inline && <AddDialog kind={kind} category={categoryFor(section?.title ?? "", categories)} onClose={() => setOpen(null)} onCreated={put} />}
      {open === "library" && (
        <LibraryPicker
          kind={kind}
          parentId={parentId}
          showOrigin={kind === "bullet" && !parentId}
          onClose={() => setOpen(null)}
          onAdd={(items) => change((old) => addItems(old, listId, items))}
        />
      )}
    </div>
  );
}
