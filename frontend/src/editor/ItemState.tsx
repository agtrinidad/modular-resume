import { contentLabel } from "../document/content";
import { acknowledgeShared, updateItem } from "../document/edit";
import type { DocItem } from "../document/types";
import { AlertIcon } from "../ui/Icons";
import { useEditor } from "./EditorContext";

export function StateLabel({ item }: { item: DocItem }) {
  return (
    <span className={item.mode === "edited" ? "tag tag-edited" : "tag"}>{item.mode === "edited" ? "Edited here" : "Shared"}</span>
  );
}

/** Tells the user of an edited item that the shared text has moved on. */
export function ItemNotices({ item }: { item: DocItem }) {
  const { statuses, library, change, reset } = useEditor();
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
  return null;
}
