import { useState } from "react";
import { contentLabel, contentOf, withWording, wordingOf } from "../document/content";
import { updateItem } from "../document/edit";
import type { DocItem } from "../document/types";
import { SkillFields } from "../ui/ContentFields";
import { AreaField, SelectField } from "../ui/fields";
import { useEditor } from "./EditorContext";
import { ItemActions, type PlacedProps } from "./ItemActions";
import { ItemNotices, StateLabel } from "./ItemState";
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
export function LineItem({ noun, canShowOrigin, ...placed }: PlacedProps & { noun: string; canShowOrigin?: boolean }) {
  const { item, index } = placed;
  const { library, change, editContent } = useEditor();
  const [actions, setActions] = useState(false);
  const content = contentOf(item, library);
  const name = `${noun} ${index + 1}`;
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
                onChange={(text) => editContent(item, withWording(content, item.phrasing_id, text), "text")}
              />
            )}
            {content?.kind === "skill" && <SkillFields content={content} onChange={(next, field) => editContent(item, next, field)} />}
            <WordingSelect item={item} />
          </div>
          <ItemNotices item={item} />
          {actions && <ItemActions {...placed} canShowOrigin={canShowOrigin} />}
        </>
      )}
    </SortableRow>
  );
}
