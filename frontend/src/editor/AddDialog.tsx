import { useState } from "react";
import { KIND_NAMES, contentLabel, sameValue } from "../document/content";
import { withoutBlankParts } from "../document/study";
import type { ContentKind, EntryContent, LibraryItem } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { ContentFields, blankContent, isBlank } from "../ui/ContentFields";
import { Dialog } from "../ui/Dialog";
import { SelectField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";

const NEEDS: Record<ContentKind, string> = {
  profile: "Enter a name first",
  entry: "Enter an organization or a title first",
  bullet: "Write the bullet first",
  text: "Write the text first",
  skill: "Enter at least one skill first",
};

/** Creates a library item from a filled form, then places it. */
export function AddDialog({ kind, category, onClose, onCreated }: {
  kind: ContentKind;
  /** For an entry: what its section holds, which decides the form. */
  category?: EntryContent["category"];
  onClose: () => void;
  onCreated: (item: LibraryItem) => void;
}) {
  const { create, library } = useEditor();
  const [blank] = useState(() => blankContent(kind, category));
  const [content, setContent] = useState(blank);
  const confirm = useConfirm();
  const [parent, setParent] = useState("");
  const { busy, error, run } = useAction();
  const entries = [...library.values()].filter((i) => i.content.kind === "entry" && !i.archived);
  const close = async () => {
    const discard = {
      title: `Discard ${kind === "profile" ? "these" : "this"} ${KIND_NAMES[kind].toLowerCase()}?`,
      body: <p>What you typed here is not saved yet.</p>,
      confirm: "Discard",
      cancel: "Keep editing",
    };
    if (sameValue(content, blank) || (await confirm(discard))) onClose();
  };
  const save = async () => {
    const done = await run(async () => onCreated(await create(withoutBlankParts(content), parent || null)));
    if (done) onClose();
  };
  return (
    <Dialog
      title={`New ${KIND_NAMES[kind].toLowerCase()}`}
      onClose={() => void close()}
      actions={
        <>
          <button type="button" className="btn" onClick={() => void close()}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" disabled={busy || isBlank(content)} onClick={() => void save()}>
            Add to library and this document
          </button>
        </>
      }
    >
      {kind === "bullet" && entries.length > 0 && (
        <SelectField
          label="Where it happened"
          value={parent}
          onChange={setParent}
          options={[["", "Not from an entry"], ...entries.map((e) => [e.id, contentLabel(e.content)] as const)]}
        />
      )}
      <ContentFields content={content} onChange={setContent} />
      {isBlank(content) && <p className="hint">{content.kind === "entry" && content.category === "education" ? "Enter a school or a degree first" : NEEDS[kind]}</p>}
      {error && <ErrorNote error={error} />}
    </Dialog>
  );
}
