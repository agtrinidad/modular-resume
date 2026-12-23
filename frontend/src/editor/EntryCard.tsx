import { useEffect, useRef, useState } from "react";
import { contentLabel, contentOf, dateText, entryName, factsDiffer, sameValue } from "../document/content";
import { updateItem } from "../document/edit";
import type { DocItem, EntryContent } from "../document/types";
import { useChoice } from "../ui/Confirm";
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
  const { library, editContent, hold, statuses, updateEverywhere } = useEditor();
  const choose = useChoice();
  const [local, setLocal] = useState<EntryContent | null>(null);
  const [version, setVersion] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const shown = local ? { ...content, organization: local.organization, title: local.title, dates: local.dates } : content;
  const applyOnce = async () => {
    if (!local) return;
    if (!sameValue(shown, content)) {
      const source = library.get(item.library_id)?.content;
      const needsConfirm = !item.facts_confirmed && factsDiffer(shown, source);
      const used = statuses.get(item.id)?.used_in ?? 1;
      // Edits already made only here must not slip into the library along with the fact.
      const canShare = item.mode === "shared";
      const answer = needsConfirm
        ? await choose({
          title: "Change a fact in this document?",
          body: (
            <>
              <p>Your library says: {source?.kind === "entry" ? describe(source) : ""}</p>
              <p>This document will say: {describe(shown)}</p>
              <p>Documents with different employers, titles or dates can raise questions, so check that this is right.</p>
              {canShare && (
                <p>
                  To correct a mistake, change it everywhere. That updates your library
                  {used > 1 && ` and the ${used} documents that use this entry, except where it was edited separately`}.
                </p>
              )}
            </>
          ),
          confirm: "Yes, change it here",
          other: canShare ? "Change it everywhere" : undefined,
          cancel: "Go back to the library version",
        })
        : "yes";
      if (answer === "no") setVersion((n) => n + 1);
      else editContent(item, shown, "facts", true);
      if (answer === "other") await updateEverywhere(item, true);
    }
    setLocal(null);
  };
  // Leaving the page and leaving the fields can both ask; one question answers both.
  const running = useRef<Promise<void> | null>(null);
  const apply = () => (running.current ??= applyOnce().finally(() => (running.current = null)));
  const latest = useRef(apply);
  useEffect(() => {
    latest.current = apply;
  });
  useEffect(() => {
    hold(item.id, local ? () => latest.current() : null);
  }, [hold, item.id, local]);
  // Collapsing a section removes these fields without a blur.
  useEffect(
    () => () => {
      hold(item.id, null);
      void latest.current();
    },
    [hold, item.id],
  );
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
  const { library, change, editContent, collapsed, draft, goTo } = useEditor();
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
            {dateText(content.dates) && (
              <button
                type="button"
                className="btn btn-plain entry-dates"
                aria-label={`Change dates: ${dateText(content.dates)}, ${name}`}
                onClick={() => goTo({ item_id: item.id, section_id: null, field: "dates" })}
              >
                {dateText(content.dates)}
              </button>
            )}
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
                  <LineItem key={bullet.id} item={bullet} index={index} count={item.children.length} listId={item.id} noun="Bullet" parentId={item.library_id} />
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
