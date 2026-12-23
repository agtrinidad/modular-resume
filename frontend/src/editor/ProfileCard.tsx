import { useState } from "react";
import { contentOf } from "../document/content";
import { newItem, removeItem, updateItem } from "../document/edit";
import { ProfileFields } from "../ui/ContentFields";
import { AddDialog } from "./AddDialog";
import { useEditor } from "./EditorContext";
import { ItemNotices, StateLabel } from "./ItemState";
import { LibraryPicker } from "./LibraryPicker";

export function ProfileCard() {
  const { draft, library, statuses, change, editContent, reset, updateEverywhere, say } = useEditor();
  const [dialog, setDialog] = useState<"new" | "library" | null>(null);
  const item = draft.profile;
  if (!item) {
    const known = [...library.values()].some((i) => i.content.kind === "profile" && !i.archived);
    return (
      <section className="section-card" aria-labelledby="contact-heading">
        <h2 id="contact-heading">Contact details</h2>
        <p className="state">Your name and how to reach you go here.</p>
        <div className="row">
          <button type="button" className="btn" onClick={() => setDialog("new")}>
            Add contact details
          </button>
          {known && (
            <button type="button" className="btn" onClick={() => setDialog("library")}>
              Use contact details from the library
            </button>
          )}
        </div>
        {dialog === "new" && (
          <AddDialog kind="profile" onClose={() => setDialog(null)} onCreated={(source) => change((old) => ({ ...old, profile: newItem(source) }))} />
        )}
        {dialog === "library" && (
          <LibraryPicker
            kind="profile"
            onClose={() => setDialog(null)}
            onAdd={([profile]) => {
              if (profile) change((old) => ({ ...old, profile }));
              setDialog(null);
            }}
          />
        )}
      </section>
    );
  }
  const content = contentOf(item, library);
  const used = statuses.get(item.id)?.used_in;
  return (
    <section className={item.visible ? "section-card" : "section-card is-hidden"} aria-labelledby="contact-heading" data-item={item.id}>
      <div className="section-head">
        <h2 id="contact-heading">Contact details</h2>
        <StateLabel item={item} />
        {!item.visible && <span className="tag">Hidden</span>}
        <span className="spacer" />
        <button
          type="button"
          className="btn"
          aria-label={`${item.visible ? "Hide" : "Show"} contact details`}
          onClick={() => change((old) => updateItem(old, item.id, (i) => ({ ...i, visible: !i.visible })))}
        >
          {item.visible ? "Hide" : "Show"}
        </button>
      </div>
      <p>{content?.kind === "profile" && [content.name, content.email, content.phone].filter(Boolean).join(", ")}</p>
      <ItemNotices item={item} />
      <details className="entry-fields">
        <summary>Edit contact details</summary>
        <div data-live className="stack-small">
          {content?.kind === "profile" && <ProfileFields content={content} onChange={(next, field) => editContent(item, next, field)} />}
          <div className="row">
            {item.mode === "edited" && (
              <>
                {used !== undefined && used > 1 && (
                  <button type="button" className="btn" onClick={() => void updateEverywhere(item)}>
                    Update everywhere (used in {used})
                  </button>
                )}
                <button type="button" className="btn" onClick={() => reset(item)}>
                  Reset to shared
                </button>
              </>
            )}
            <button
              type="button"
              className="btn"
              onClick={() => {
                change((old) => removeItem(old, item.id));
                say("Removed the contact details from this document. They are still in your library, and Undo brings them back.");
              }}
            >
              Remove from this document
            </button>
          </div>
        </div>
      </details>
    </section>
  );
}
