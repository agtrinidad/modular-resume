import { contentLabel, contentOf } from "../document/content";
import { acknowledgeShared, updateItem } from "../document/edit";
import type { DocItem } from "../document/types";
import { AlertIcon } from "../ui/Icons";
import { useEditor } from "./EditorContext";

export function StateLabel({ item }: { item: DocItem }) {
  return (
    <span className={item.mode === "edited" ? "tag tag-edited" : "tag"}>{item.mode === "edited" ? "Edited here" : "Shared"}</span>
  );
}

/** What an edited item needs next to it: news about the shared text, or the offer to update it. */
export function ItemNotices({ item }: { item: DocItem }) {
  const { statuses, library, change, reset, updateEverywhere } = useEditor();
  const status = statuses.get(item.id);
  const source = library.get(item.library_id);
  if (item.mode !== "edited" || !source) return null;
  if (status?.shared_changed && item.source_revision < source.revision) {
    return (
      <div className="notice item-notice">
        <AlertIcon />
        <div className="stack-small">
          <p>The shared text changed since you edited this. It now says: {contentLabel(source.content, item.phrasing_id)}</p>
          <div className="row">
            <button type="button" className="btn" onClick={() => reset(item)}>
              Use the shared text
            </button>
            <button type="button" className="btn" onClick={() => change((old) => updateItem(old, item.id, (i) => acknowledgeShared(i, source)))}>
              Keep my text
            </button>
          </div>
        </div>
      </div>
    );
  }
  if (status?.used_in !== 1) return null;
  return (
    <div className="row item-offer">
      <p>Only this document uses it.</p>
      <button
        type="button"
        className="btn"
        aria-label={`Update everywhere (used in 1): ${contentLabel(contentOf(item, library), item.phrasing_id)}`}
        onClick={() => void updateEverywhere(item)}
      >
        Update everywhere (used in 1)
      </button>
    </div>
  );
}
