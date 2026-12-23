import { useState } from "react";
import type { Schema } from "../api/client";
import { KIND_NAMES, contentLabel } from "../document/content";
import { addItems, newItem } from "../document/edit";
import { homesFor, isAtHome, presence, reveal } from "../document/homes";
import type { LibraryItem } from "../document/types";
import { searchLibrary } from "../library/search";
import { Dialog } from "../ui/Dialog";
import { SelectField, TextField } from "../ui/fields";
import { Empty } from "../ui/States";
import { useEditor } from "./EditorContext";

const SHOWN = 30;

function AddRow({ item, onAdded }: { item: LibraryItem; onAdded: (message: string) => void }) {
  const { draft, library, change } = useEditor();
  const homes = homesFor(draft, item, library);
  const [picked, setPicked] = useState("");
  const listId = homes.some((h) => h.listId === picked) ? picked : (homes[0]?.listId ?? "");
  const label = contentLabel(item.content);
  const parent = item.parent_id ? library.get(item.parent_id) : undefined;
  const here = presence(draft, item.id);
  return (
    <li className="pick-row">
      <div>
        <p>{label}</p>
        <p className="hint">
          {[KIND_NAMES[item.content.kind], parent && `from ${contentLabel(parent.content)}`].filter(Boolean).join(" ")}
        </p>
      </div>
      {here?.hidden.length ? (
        <div className="row">
          <p className="hint">Hidden in this document</p>
          <button
            type="button"
            className="btn"
            aria-label={`Show it: ${label}`}
            onClick={() => {
              change((old) => reveal(old, here.hidden));
              onAdded("It is shown in this document again");
            }}
          >
            Show it
          </button>
        </div>
      ) : here ? (
        <p className="hint">{here.condensed ? "Its section shows one line per entry, so this is not printed" : "Already in this document"}</p>
      ) : homes.length === 0 ? (
        <p className="hint">This document has no section that holds a {KIND_NAMES[item.content.kind].toLowerCase()}. Add one first.</p>
      ) : (
        <div className="row">
          {homes.length > 1 && (
            <SelectField label="Add to" value={listId} options={homes.map((h) => [h.listId, h.label] as const)} onChange={setPicked} />
          )}
          <button
            type="button"
            className="btn"
            aria-label={`Add ${label}`}
            onClick={() => {
              const placed = newItem(item, { show_origin: item.content.kind === "bullet" && !isAtHome(draft, item, listId) });
              change((old) => addItems(old, listId, [placed]));
              onAdded(`Added to ${homes.find((h) => h.listId === listId)?.label}`);
            }}
          >
            Add
          </button>
        </div>
      )}
    </li>
  );
}

/** Looks for the user's own evidence of a term. The term itself is never written into the document. */
export function TermDialog({ term, onClose }: { term: Schema["JobTerm"]; onClose: () => void }) {
  const { library } = useEditor();
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const hits = (term.in_library ?? []).flatMap((hit) => library.get(hit.library_id) ?? []);
  const found = query.trim()
    ? searchLibrary([...library.values()], { query, kind: "", archived: false }).filter((i) => i.content.kind !== "profile")
    : hits;
  return (
    <Dialog title={`Your experience with ${term.term}`} wide onClose={onClose}>
      {term.sentence && (
        <div>
          <p className="hint">The posting says</p>
          <blockquote>{term.sentence}</blockquote>
        </div>
      )}
      <p>Add only what is true of you. If you have done this under another name, use the posting&apos;s word in your own sentence.</p>
      {!query.trim() && (
        <p>{hits.length > 0 ? "These items in your library mention it:" : "Nothing in your library mentions it. Search for related work:"}</p>
      )}
      <TextField label="Search your library" type="search" value={query} onChange={setQuery} />
      <ul className="plain">
        {found.slice(0, SHOWN).map((item) => (
          <AddRow key={item.id} item={item} onAdded={setMessage} />
        ))}
      </ul>
      {query.trim() && found.length === 0 && <Empty>No item matches. Try fewer words.</Empty>}
      {found.length > SHOWN && <p className="hint">Showing {SHOWN} of {found.length}. Add a word to narrow the search.</p>}
      <p role="status">{message}</p>
    </Dialog>
  );
}
