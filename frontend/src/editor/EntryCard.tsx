import { useRef, useState } from "react";
import { contentLabel, contentOf, dateText, entryName, factsDiffer, sameValue } from "../document/content";
import { updateItem } from "../document/edit";
import type { DocItem, EntryContent } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { EntryDetailFields, EntryFactFields } from "../ui/ContentFields";
import { AddContent } from "./AddContent";
import { useEditor } from "./EditorContext";
import { ItemActions, type PlacedProps } from "./ItemActions";
import { ItemNotices, StateLabel } from "./ItemState";
import { LineItem } from "./LineItem";
import { SortableList, SortableRow } from "./SortableList";

const describe = (entry: EntryContent) => [entryName(entry), dateText(entry.dates)].filter(Boolean).join(", ");

/**
 * Organization, title and dates are facts, so they apply together when focus leaves the group,
 * after a confirmation the first time they stop matching the library.
 */
function FactEditor({ item, content }: { item: DocItem; content: EntryContent }) {
  const { library, editContent } = useEditor();
  const confirm = useConfirm();
  const [local, setLocal] = useState<EntryContent | null>(null);
  const [version, setVersion] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const shown = local ? { ...content, organization: local.organization, title: local.title, dates: local.dates } : content;
  const apply = async () => {
    if (!local) return;
    if (!sameValue(shown, content)) {
      const source = library.get(item.library_id)?.content;
      const needsConfirm = !item.facts_confirmed && factsDiffer(shown, source);
      const yes =
        !needsConfirm ||
        (await confirm({
          title: "Change a fact in this document?",
          body: (
            <>
              <p>Your library says: {source?.kind === "entry" ? describe(source) : ""}</p>
              <p>This document will say: {describe(shown)}</p>
              <p>Documents with different employers, titles or dates can raise questions, so check that this is right.</p>
            </>
          ),
          confirm: "Yes, change it here",
          cancel: "Go back to the library version",
        }));
      if (yes) editContent(item, shown, "facts", true);
      else setVersion((n) => n + 1);
    }
    setLocal(null);
  };
  return (
    <div
      ref={box}
      data-local
      className="stack-small"
      onBlur={(event) => {
        if (!box.current?.contains(event.relatedTarget)) void apply();
      }}
    >
      <EntryFactFields key={version} content={shown} onChange={setLocal} />
      <p className="hint">These apply when you leave the fields.</p>
    </div>
  );
}

export function EntryCard(placed: PlacedProps) {
  const { item } = placed;
  const { library, change, editContent, collapsed, draft } = useEditor();
  const [actions, setActions] = useState(false);
  const content = contentOf(item, library);
  const name = contentLabel(content);
  const condensed = draft.sections.find((s) => s.id === placed.listId)?.condensed;
  const rows = item.children.map((c) => ({ id: c.id, name: contentLabel(contentOf(c, library), c.phrasing_id) }));
  if (content?.kind !== "entry") return null;
  return (
    <SortableRow
      row={{ id: item.id, name }}
      className={item.visible ? "entry-card" : "entry-card is-hidden"}
      attributes={{ "data-item": item.id }}
    >
      {(handle) => (
        <>
          <div className="item-head">
            {handle}
            <h3>{name}</h3>
          </div>
          <div className="item-head entry-meta">
            {dateText(content.dates) && <span>{dateText(content.dates)}</span>}
            <StateLabel item={item} />
            {!item.visible && <span className="tag">Hidden</span>}
            <span className="spacer" />
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`${item.visible ? "Hide" : "Show"} ${name}`}
              onClick={() => change((old) => updateItem(old, item.id, (i) => ({ ...i, visible: !i.visible })))}
            >
              {item.visible ? "Hide" : "Show"}
            </button>
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`More for ${name}`}
              aria-expanded={actions}
              aria-controls={actions ? `actions-${item.id}` : undefined}
              onClick={() => setActions(!actions)}
            >
              More
            </button>
          </div>
          {actions && <ItemActions {...placed} />}
          <ItemNotices item={item} />
          <details className="entry-fields">
            <summary>Edit entry details</summary>
            <div className="stack-small">
              <FactEditor item={item} content={content} />
              <div data-live className="stack-small">
                <EntryDetailFields content={content} onChange={(next, field) => editContent(item, next, field)} />
              </div>
            </div>
          </details>
          {!collapsed.has(item.id) && !condensed && (
            <>
              <SortableList listId={item.id} rows={rows}>
                {item.children.map((bullet, index) => (
                  <LineItem key={bullet.id} item={bullet} index={index} count={item.children.length} listId={item.id} noun="Bullet" />
                ))}
              </SortableList>
              <AddContent listId={item.id} kind="bullet" place={name} parentId={item.library_id} />
            </>
          )}
        </>
      )}
    </SortableRow>
  );
}
