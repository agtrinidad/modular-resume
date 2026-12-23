import { useState } from "react";
import { contentLabel, contentOf } from "../document/content";
import { moveTargets, relocate, removeItem, reorder, updateItem } from "../document/edit";
import type { DocItem } from "../document/types";
import { CheckField, SelectField } from "../ui/fields";
import { useEditor } from "./EditorContext";
import { MoveButtons } from "./MoveButtons";
import { WordingDialog } from "./WordingDialog";

export interface PlacedProps {
  item: DocItem;
  index: number;
  count: number;
  listId: string;
}

function MoveTo({ item }: { item: DocItem }) {
  const { draft, library, change, say } = useEditor();
  const targets = moveTargets(draft, item.id, library);
  const [chosen, setChosen] = useState("");
  if (targets.length === 0) return null;
  const target = targets.find((t) => t.listId === chosen) ?? targets[0]!;
  return (
    <div className="row">
      <SelectField label="Move to" value={target.listId} onChange={setChosen} options={targets.map((t) => [t.listId, t.label] as const)} />
      <button
        type="button"
        className="btn"
        onClick={() => {
          change((old) => relocate(old, item.id, target.listId));
          say(`Moved to ${target.label}`);
        }}
      >
        Move
      </button>
    </div>
  );
}

export function ItemActions({ item, index, count, listId, canShowOrigin }: PlacedProps & { canShowOrigin?: boolean }) {
  const { change, library, statuses, reset, updateEverywhere, say } = useEditor();
  const [wording, setWording] = useState(false);
  const content = contentOf(item, library);
  const status = statuses.get(item.id);
  const used = status?.used_in;
  // ItemNotices already offers the update when only this document uses the item.
  const offerUpdate = used !== undefined && (used !== 1 || status?.shared_changed);
  const hasWordings = content?.kind === "bullet" || content?.kind === "text";
  return (
    <div className="actions stack-small" id={`actions-${item.id}`} role="group" aria-label={`Actions for ${contentLabel(content, item.phrasing_id)}`}>
      {used !== undefined && <p>Used in {used === 1 ? "1 document" : `${used} documents`}</p>}
      <div className="row">
        {item.mode === "edited" && (
          <>
            {offerUpdate && (
              <button type="button" className="btn" onClick={() => void updateEverywhere(item)}>
                Update everywhere (used in {used})
              </button>
            )}
            <button type="button" className="btn" onClick={() => reset(item)}>
              Reset to shared
            </button>
          </>
        )}
        {hasWordings && (
          <button type="button" className="btn" onClick={() => setWording(true)}>
            Save as another wording
          </button>
        )}
        <MoveButtons index={index} count={count} onMove={(to) => change((old) => reorder(old, listId, index, to))} />
        <button
          type="button"
          className="btn"
          onClick={() => {
            change((old) => removeItem(old, item.id));
            say("Removed from this document. It is still in your library, and Undo brings it back.");
          }}
        >
          Remove from this document
        </button>
      </div>
      {canShowOrigin && (
        <CheckField
          label="Print where it happened"
          checked={item.show_origin}
          onChange={(show_origin) => change((old) => updateItem(old, item.id, (i) => ({ ...i, show_origin })))}
        />
      )}
      <MoveTo item={item} />
      {wording && <WordingDialog item={item} onClose={() => setWording(false)} />}
    </div>
  );
}
