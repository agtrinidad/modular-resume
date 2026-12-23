import { useEffect, useRef, useState } from "react";
import { contentLabel, contentOf, dateText } from "../document/content";
import { findPlace, updateItem } from "../document/edit";
import {
  hiddenPartsOf, hidePart, partLine, printStudy, printedTitle, withStatus, withoutBlankParts, type StudyPart,
} from "../document/study";
import type { DocItem, EntryContent } from "../document/types";
import { EntryFactFields, MoreEntryFields, factPatch } from "../ui/ContentFields";
import { AddContent } from "./AddContent";
import { useEditor } from "./EditorContext";
import { ItemActions, type PlacedProps } from "./ItemActions";
import { ItemNotices, StateLabel } from "./ItemState";
import { LineItem } from "./LineItem";
import { SortableList, SortableRow } from "./SortableList";
import { useFactEdit } from "./useFactEdit";

/** Hides or shows one line of a degree in this document, and says so. */
function useHidePart(item: DocItem) {
  const { change, say } = useEditor();
  return (part: StudyPart, hide: boolean) => {
    change((old) => updateItem(old, item.id, (i) => ({ ...i, hidden_parts: hidePart(i.hidden_parts, part.id ?? "", hide) })));
    say(`${hide ? "Hidden in this document" : "Shown again"}: ${partLine(part)}`);
  };
}

/** Longer than useKeepFocus takes to put the focus back. */
const FOCUS_SETTLES_MS = 400;

/**
 * Organization, title, dates, status and study are facts, so they apply together when focus leaves
 * the group.
 */
function FactEditor({ item, content }: { item: DocItem; content: EntryContent }) {
  const { draft, hold, say } = useEditor();
  const onHide = useHidePart(item);
  const section = findPlace(draft, item.id)?.section;
  const edit = useFactEdit();
  const [local, setLocal] = useState<EntryContent | null>(null);
  const [version, setVersion] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const shown = local ? { ...content, ...factPatch(local) } : content;
  const applyOnce = async () => {
    if (!local) return;
    if (!(await edit(item, content, withoutBlankParts(shown)))) setVersion((n) => n + 1);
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
  // A removed button takes the focus with it, so leaving after that sends no blur either.
  useEffect(() => {
    if (!local) return;
    const timer = setTimeout(() => {
      if (!box.current?.contains(document.activeElement)) void latest.current();
    }, FOCUS_SETTLES_MS);
    return () => clearTimeout(timer);
  }, [local]);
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
      <EntryFactFields
        key={version}
        content={shown}
        onChange={setLocal}
        inDocument={{
          hidden: item.hidden_parts,
          layout: draft.layout,
          section,
          onHide,
          say,
        }}
      />
      <p className="hint">These apply when you leave the fields.</p>
    </div>
  );
}

/** Parts left out of this document only. Said on the closed entry too, or a missing minor looks like a loss. */
function HiddenParts({ item, content }: { item: DocItem; content: EntryContent }) {
  const onHide = useHidePart(item);
  const hidden = hiddenPartsOf(content, item.hidden_parts);
  if (hidden.length === 0) return null;
  return (
    <ul className="plain hidden-parts">
      {hidden.map((part) => (
        <li key={part.id}>
          <span>Hidden here: {partLine(part)}</span>
          <button
            type="button"
            className="btn btn-plain"
            aria-label={`Show ${partLine(part)} again`}
            onClick={() => onHide(part, false)}
          >
            Show
          </button>
        </li>
      ))}
    </ul>
  );
}

export function EntryCard(placed: PlacedProps) {
  const { item } = placed;
  const { library, change, editContent, collapsed, draft, goTo } = useEditor();
  const [actions, setActions] = useState(false);
  const content = contentOf(item, library);
  const unfinished = content?.kind === "entry" && content.status === "not_completed";
  // An unfinished degree under its bare title would read as an earned one.
  const name = unfinished ? [content.organization, printedTitle(content)].filter(Boolean).join(", ") : contentLabel(content);
  const condensed = draft.sections.find((s) => s.id === placed.listId)?.condensed;
  const rows = item.children.map((c) => ({ id: c.id, name: contentLabel(contentOf(c, library), c.phrasing_id) }));
  if (content?.kind !== "entry") return null;
  const dates = withStatus(dateText(content.dates), printStudy(content));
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
            {dates && (
              <button
                type="button"
                className="btn btn-plain entry-dates"
                aria-label={`Change dates: ${dates}, ${name}`}
                onClick={() => goTo({ item_id: item.id, section_id: null, field: "dates" })}
              >
                {dates}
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
          <HiddenParts item={item} content={content} />
          <ItemNotices item={item} />
          <details className="entry-fields">
            <summary>Edit entry details</summary>
            <div className="stack-small">
              <FactEditor item={item} content={content} />
              <div data-live className="stack-small">
                <MoreEntryFields content={content} onChange={(next, field) => editContent(item, next, field)} />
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
