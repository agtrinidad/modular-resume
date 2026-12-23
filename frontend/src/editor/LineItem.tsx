import { useRef, useState, type KeyboardEvent } from "react";
import { contentLabel, contentOf, withWording, wordingOf } from "../document/content";
import { addItems, newItem, removeItem, updateItem } from "../document/edit";
import type { DocItem } from "../document/types";
import { SkillFields } from "../ui/ContentFields";
import { AreaField, SelectField } from "../ui/fields";
import { Composer } from "./AddContent";
import { useEditor } from "./EditorContext";
import { ItemActions, type PlacedProps } from "./ItemActions";
import { ItemNotices, StateLabel } from "./ItemState";
import { focusField } from "./reveal";
import { SortableRow } from "./SortableList";

const shorten = (text: string) => (text.length > 60 ? `${text.slice(0, 57)}...` : text);

function WordingSelect({ item }: { item: DocItem }) {
  const { library, change } = useEditor();
  const content = contentOf(item, library);
  if ((content?.kind !== "bullet" && content?.kind !== "text") || !content.phrasings?.length) return null;
  const options = [["", shorten(content.text)], ...content.phrasings.map((p) => [p.id ?? "", shorten(p.text)])] as [string, string][];
  return (
    <SelectField
      label="Wording"
      value={item.phrasing_id ?? ""}
      options={options}
      onChange={(id) => change((old) => updateItem(old, item.id, (i) => ({ ...i, phrasing_id: id || null })))}
    />
  );
}

/** A bullet, paragraph or skill line, edited in place. */
export function LineItem({ noun, canShowOrigin, parentId, ...placed }: PlacedProps & {
  noun: string;
  canShowOrigin?: boolean;
  /** The entry in the library that a bullet belongs to. */
  parentId?: string;
}) {
  const { item, index } = placed;
  const { library, change, create, editContent, say } = useEditor();
  const [actions, setActions] = useState(false);
  const content = contentOf(item, library);
  const name = `${noun} ${index + 1}`;
  const [adding, setAdding] = useState(false);
  const last = useRef(item.id);
  const kind = content?.kind === "text" ? "text" : "bullet";
  // A bullet in a mixed section names its entry, which only the full form asks for.
  const canAdd = kind === "text" || !!parentId;
  const onKeyDown = (event: KeyboardEvent<HTMLElement>, text: string) => {
    if (event.key === "Enter" && canAdd) {
      last.current = item.id;
      setAdding(true);
    }
    // Not while Backspace is held down, which is how a line gets cleared.
    if (event.key !== "Backspace" || text !== "" || event.repeat) return;
    event.preventDefault();
    const row = event.currentTarget.closest("[data-item]");
    const near = (row?.previousElementSibling ?? row?.nextElementSibling)?.getAttribute("data-item");
    change((old) => removeItem(old, item.id));
    say("Removed from this document. It is still in your library, and Undo brings it back.");
    if (near) requestAnimationFrame(() => focusField({ item_id: near, section_id: null, field: "text" }));
  };
  return (
    <SortableRow
      row={{ id: item.id, name: contentLabel(content, item.phrasing_id) }}
      className={item.visible ? "line-item" : "line-item is-hidden"}
      attributes={{ "data-item": item.id }}
    >
      {(handle) => (
        <>
          <div className="item-head">
            {handle}
            <span className="item-name" id={`name-${item.id}`}>
              {name}
            </span>
            <StateLabel item={item} />
            {!item.visible && <span className="tag">Hidden</span>}
            <span className="spacer" />
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`${item.visible ? "Hide" : "Show"} ${name.toLowerCase()}`}
              onClick={() => change((old) => updateItem(old, item.id, (i) => ({ ...i, visible: !i.visible })))}
            >
              {item.visible ? "Hide" : "Show"}
            </button>
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`More for ${name.toLowerCase()}`}
              aria-expanded={actions}
              aria-controls={actions ? `actions-${item.id}` : undefined}
              onClick={() => setActions(!actions)}
            >
              More
            </button>
          </div>
          <div data-live className="stack-small">
            {!content && <p>This library item is missing. Remove it from this document, or restore a backup.</p>}
            {(content?.kind === "bullet" || content?.kind === "text") && (
              <AreaField
                label={name}
                labelledBy={`name-${item.id}`}
                name="text"
                singleParagraph
                value={wordingOf(content, item.phrasing_id)}
                hint={wordingOf(content, item.phrasing_id).trim() ? undefined : "Empty, so it is not printed"}
                onKeyDown={(event) => onKeyDown(event, wordingOf(content, item.phrasing_id))}
                onChange={(text) => editContent(item, withWording(content, item.phrasing_id, text), "text")}
              />
            )}
            {content?.kind === "skill" && <SkillFields content={content} onChange={(next, field) => editContent(item, next, field)} />}
            <WordingSelect item={item} />
          </div>
          <ItemNotices item={item} />
          {adding && (
            <Composer
              kind={kind}
              onDone={() => {
                setAdding(false);
                focusField({ item_id: last.current, section_id: null, field: "text" });
              }}
              onAdd={async (text) => {
                const placedItem = newItem(await create({ kind, text, phrasings: [] }, parentId ?? null));
                const after = last.current;
                change((old) => addItems(old, placed.listId, [placedItem], after));
                last.current = placedItem.id;
              }}
            />
          )}
          {actions && <ItemActions {...placed} canShowOrigin={canShowOrigin} />}
        </>
      )}
    </SortableRow>
  );
}
