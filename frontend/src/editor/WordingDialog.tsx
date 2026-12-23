import { useState } from "react";
import { updateLibraryItem } from "../api/calls";
import { contentOf, wordingOf } from "../document/content";
import { updateItem, resetItem } from "../document/edit";
import { newId, type DocItem } from "../document/types";
import { Dialog } from "../ui/Dialog";
import { AreaField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";

/** Adds a wording to the shared item and uses it here. Other documents keep the wording they show. */
export function WordingDialog({ item, onClose }: { item: DocItem; onClose: () => void }) {
  const { library, change, refreshLibrary, say } = useEditor();
  const source = library.get(item.library_id);
  const content = contentOf(item, library);
  const [text, setText] = useState(content ? wordingOf(content, item.phrasing_id) : "");
  const { busy, error, run } = useAction();
  if (!source || (source.content.kind !== "bullet" && source.content.kind !== "text")) return null;
  const { content: shared } = source;
  const existing = [shared.text, ...(shared.phrasings ?? []).map((p) => p.text)];
  const repeated = existing.includes(text.trim());
  const save = async () => {
    const id = newId();
    const phrasings = [...(shared.phrasings ?? []), { id, text: text.trim(), direction_id: null }];
    const done = await run(async () => {
      const updated = await updateLibraryItem(source, { content: { ...shared, phrasings } });
      await refreshLibrary();
      change((old) => updateItem(old, item.id, (i) => resetItem({ ...i, phrasing_id: id }, updated)));
    });
    if (!done) return;
    say("Saved as another wording. This document now uses it.");
    onClose();
  };
  return (
    <Dialog
      title="Save as another wording"
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" disabled={busy || !text.trim() || repeated} onClick={() => void save()}>
            Save and use this wording
          </button>
        </>
      }
    >
      <p>The library keeps both wordings of the same point, and you can switch between them in any document.</p>
      <AreaField
        label="New wording"
        singleParagraph
        value={text}
        onChange={setText}
        hint={repeated ? "This matches a wording you already have. Change it to save another." : undefined}
      />
      {error && <ErrorNote error={error} />}
    </Dialog>
  );
}
