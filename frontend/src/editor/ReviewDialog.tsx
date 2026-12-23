import { useMemo, useRef, useState } from "react";
import type { Schema } from "../api/client";
import { reviewMarkdown } from "../api/tailoring";
import { applyChanges } from "../document/apply-review";
import { splitItems } from "../document/content";
import { addItems, newItem, type MoveTarget } from "../document/edit";
import { homesFor, isAtHome } from "../document/homes";
import type { Content, DocItem } from "../document/types";
import { Dialog } from "../ui/Dialog";
import { AreaField, CheckField, SelectField } from "../ui/fields";
import { AlertIcon } from "../ui/Icons";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";

type Change = Schema["MarkdownChange"];
type Unplaced = Schema["MarkdownUnplaced"];
type Review = Schema["MarkdownReview"];

const FIELD_NAMES: Record<string, string> = {
  section_title: "Section title", organization: "Organization", title: "Title", dates: "Dates", location: "Location",
  descriptor: "Clarifier", scope_line: "Scope", url: "Link", details: "Detail lines", label: "Group name", items: "Skills",
  name: "Name", headline: "Headline", email: "Email", phone: "Phone", links: "Links",
};

function Diff({ change }: { change: Change }) {
  const side = (mine: "removed" | "added") =>
    change.parts
      .filter((p) => p.change === "same" || p.change === mine)
      .map((p, i) => (p.change === "same" ? p.text : mine === "removed" ? <del key={i}>{p.text}</del> : <ins key={i}>{p.text}</ins>));
  return (
    <div className="diff">
      <div>
        <p className="hint">Now</p>
        <p>{change.before ? side("removed") : <span className="hint">Empty</span>}</p>
      </div>
      <div>
        <p className="hint">Returned</p>
        <p>{change.after ? side("added") : <span className="hint">Empty</span>}</p>
      </div>
    </div>
  );
}

function ChangeRow({ change, accepted, onChange }: { change: Change; accepted: boolean; onChange: (accepted: boolean) => void }) {
  const field = FIELD_NAMES[change.field];
  const name = [change.label, field].filter(Boolean).join(": ");
  const cautions = [
    change.suspicious,
    change.changed_since_export && `You also edited this after copying it. When copied it said: ${change.exported}`,
    (change.highlights ?? []).length > 0 && `Check: ${change.highlights?.join(", ")}`,
    change.is_fact && "This changes a fact about your history.",
  ].filter(Boolean);
  return (
    <li className="change">
      <CheckField label={<>Use the returned text for {name}</>} checked={accepted} onChange={onChange} />
      <Diff change={change} />
      {cautions.map((text) => (
        <p key={String(text)} className="caution">
          <AlertIcon /> {text}
        </p>
      ))}
    </li>
  );
}

/** Text that can become one library item. Whole entries and sections need more than the text holds. */
function contentFor(row: Unplaced): Content | null {
  if (row.kind === "bullet" || row.kind === "text") return { kind: row.kind, text: row.text, phrasings: [] };
  if (row.kind !== "skill") return null;
  const [, label = "", items = ""] = /^(?:([^:,]*):)?(.*)$/s.exec(row.text) ?? [];
  return { kind: "skill", label: label.trim(), items: splitItems(items) };
}

function UnplacedRow({ row, homes, listId, onPick }: { row: Unplaced; homes: MoveTarget[]; listId: string; onPick: (listId: string) => void }) {
  return (
    <li className="change">
      <p className="returned">{row.text}</p>
      <p className="hint">{row.reason}</p>
      {homes.length > 0 ? (
        <SelectField
          label="Where does it go?"
          value={listId}
          options={[["", "Leave it out"], ...homes.map((h) => [h.listId, h.label] as const)]}
          onChange={onPick}
        />
      ) : (
        <p className="hint">Add this one by hand if you want it.</p>
      )}
    </li>
  );
}

function Results({ review, onDone, onBack }: { review: Review; onDone: () => void; onBack: () => void }) {
  const { draft, library, change, create, say } = useEditor();
  const [accepted, setAccepted] = useState(() => new Set(review.changes.flatMap((c, i) => (c.preselected ? [i] : []))));
  const [homes, setHomes] = useState<Record<number, string>>({});
  const { busy, error, run } = useAction();
  const unplaced = useMemo(
    () =>
      review.unplaced.map((row) => {
        const content = contentFor(row);
        const entry = draft.sections.flatMap((s) => s.items).find((i) => i.id === row.entry_id);
        return { row, content, homes: content ? homesFor(draft, { content, parent_id: entry?.library_id ?? null }, library) : [] };
      }),
    [review, draft, library],
  );
  const placing = Object.values(homes).filter(Boolean).length;
  const count = accepted.size + placing;
  const apply = () =>
    run(async () => {
      const added: { listId: string; item: DocItem }[] = [];
      for (const [index, { content }] of unplaced.entries()) {
        const listId = homes[index];
        if (!listId || !content) continue;
        const entry = draft.sections.flatMap((s) => s.items).find((i) => i.id === listId);
        const source = await create(content, entry?.library_id ?? null);
        added.push({ listId, item: newItem(source, { show_origin: !isAtHome(draft, source, listId) }) });
      }
      const chosen = review.changes.filter((_, index) => accepted.has(index));
      // One edit, so a single Undo takes all of it back.
      change((old) => added.reduce((next, { listId, item }) => addItems(next, listId, [item]), applyChanges(old, library, chosen)));
      say(`Applied ${count === 1 ? "1 change" : `${count} changes`}. Undo takes them all back.`);
      onDone();
    });
  const toggle = (index: number, on: boolean) =>
    setAccepted((old) => {
      const next = new Set(old);
      if (on) next.add(index);
      else next.delete(index);
      return next;
    });
  const nothing = review.changes.length === 0 && review.unplaced.length === 0;
  return (
    <Dialog
      title="Review the returned text"
      wide
      onClose={onDone}
      actions={
        <>
          <button type="button" className="btn" onClick={onBack}>
            Back
          </button>
          <button type="button" className="btn btn-primary" disabled={busy || count === 0} onClick={() => void apply()}>
            {count === 1 ? "Apply 1 change" : `Apply ${count} changes`}
          </button>
        </>
      }
    >
      {!review.matched_by_marker && (
        <p>The text came back without its markers, so lines were matched only where the words are identical.</p>
      )}
      {review.warnings.map((warning) => (
        <div key={warning} className="notice">
          <AlertIcon />
          <p>{warning}</p>
        </div>
      ))}
      {nothing && <p role="status">Nothing in the returned text differs from this document.</p>}
      {!nothing && (
        <p>
          {review.changes.length} changed, {review.unplaced.length} without a certain place, {review.unchanged} the same. Changes to names,
          dates and numbers start unselected. Accepted text is marked Edited here.
        </p>
      )}
      {review.changes.length > 0 && (
        <section aria-label="Changed">
          <h3>Changed</h3>
          <ul className="plain">
            {review.changes.map((c, index) => (
              <ChangeRow key={`${c.item_id}-${c.field}`} change={c} accepted={accepted.has(index)} onChange={(on) => toggle(index, on)} />
            ))}
          </ul>
        </section>
      )}
      {unplaced.length > 0 && (
        <section aria-label="Without a certain place">
          <h3>Without a certain place</h3>
          <ul className="plain">
            {unplaced.map((u, index) => (
              <UnplacedRow
                key={index}
                row={u.row}
                homes={u.homes}
                listId={homes[index] ?? ""}
                onPick={(listId) => setHomes((old) => ({ ...old, [index]: listId }))}
              />
            ))}
          </ul>
        </section>
      )}
      {review.not_returned.length > 0 && (
        <details>
          <summary>Not returned, so kept as they are ({review.not_returned.length})</summary>
          <ul>
            {review.not_returned.map((label, index) => (
              <li key={index}>{label}</li>
            ))}
          </ul>
        </details>
      )}
      {error && <ErrorNote error={error} />}
    </Dialog>
  );
}

/** Takes text copied with "Copy for AI" back in, one accepted change at a time. */
export function ReviewDialog({ onClose }: { onClose: () => void }) {
  const { documentId, draft } = useEditor();
  const [text, setText] = useState("");
  const [review, setReview] = useState<Review | null>(null);
  const { busy, error, run } = useAction();
  const file = useRef<HTMLInputElement>(null);
  if (review) return <Results review={review} onDone={onClose} onBack={() => setReview(null)} />;
  return (
    <Dialog
      title="Paste edited text"
      wide
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy || !text.trim()}
            onClick={() => void run(async () => setReview(await reviewMarkdown(documentId, text, draft)))}
          >
            {busy ? "Comparing" : "Compare with this document"}
          </button>
        </>
      }
    >
      <p>
        Paste what the AI or another person gave back after you used Copy for AI. You choose what to accept, and nothing missing from the
        text is deleted.
      </p>
      <div className="long-text">
        <AreaField label="Edited text" value={text} onChange={setText} />
      </div>
      <div className="row">
        <button type="button" className="btn" onClick={() => file.current?.click()}>
          Open a Markdown file
        </button>
        <input
          ref={file}
          type="file"
          accept=".md,.markdown,.txt"
          hidden
          aria-label="Edited Markdown file"
          onChange={(event) => {
            const chosen = event.target.files?.[0];
            event.target.value = "";
            if (chosen) void run(async () => setText(await chosen.text()));
          }}
        />
      </div>
      {error && <ErrorNote error={error} />}
    </Dialog>
  );
}
