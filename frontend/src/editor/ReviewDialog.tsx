import { useMemo, useRef, useState } from "react";
import type { Schema } from "../api/client";
import { reviewMarkdown } from "../api/tailoring";
import { applyChanges, replaceWords } from "../document/apply-review";
import { contentLabel, contentOf, splitItems } from "../document/content";
import { addItems, findPlace, newItem, type MoveTarget } from "../document/edit";
import { homesFor, isAtHome } from "../document/homes";
import {
  STATUS_NAMES, USUAL_WORDING, hiddenPartsOf, printStudy, withoutHidden, type StudyPart,
} from "../document/study";
import type { Content, DocItem, EntryContent, LibraryItem } from "../document/types";
import { loseText, useConfirm } from "../ui/Confirm";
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
  study: "Majors, minors, GPA and similar", status: "Finished or not", unfinished_wording: "Wording for an unfinished degree",
};

/** The lines of one side, with the ones the other side lacks marked. */
function Lines({ lines, others, mark: Mark }: { lines: string[]; others: string[]; mark: "del" | "ins" }) {
  if (lines.length === 0) return <p className="hint">Empty</p>;
  return lines.map((text, index) => <p key={index}>{others.includes(text) ? text : <Mark>{text}</Mark>}</p>);
}

/**
 * These fields hold codes and lists, so both sides are put in the words the page prints.
 * Hidden parts are not compared, because accepting a change never touches them.
 */
function studyWords(change: Change, item: DocItem, content: EntryContent): { before: string[]; after: string[]; hidden: number } | null {
  const parts = (study: StudyPart[]) => printStudy(withoutHidden({ ...content, title: "", status: "not_stated", study }, item.hidden_parts)).lines;
  const wording = (text: string) => [text.trim() || USUAL_WORDING];
  const statusName = (status: unknown) => [STATUS_NAMES[status as EntryContent["status"]] ?? String(status)];
  switch (change.field) {
    case "study":
      return { before: parts(content.study ?? []), after: parts((change.value ?? []) as StudyPart[]), hidden: hiddenPartsOf(content, item.hidden_parts).length };
    case "status":
      return { before: statusName(content.status), after: statusName(change.value), hidden: 0 };
    case "unfinished_wording":
      return { before: wording(content.unfinished_wording), after: wording(String(change.value ?? "")), hidden: 0 };
    default:
      return null;
  }
}

function Diff({ change }: { change: Change }) {
  const { draft, library } = useEditor();
  const item = findPlace(draft, change.item_id)?.item;
  const content = item && contentOf(item, library);
  const words = item && content?.kind === "entry" ? studyWords(change, item, content) : null;
  if (words) {
    return (
      <>
        <div className="diff">
          <div>
            <p className="hint">Now</p>
            <Lines lines={words.before} others={words.after} mark="del" />
          </div>
          <div>
            <p className="hint">Returned</p>
            <Lines lines={words.after} others={words.before} mark="ins" />
          </div>
        </div>
        {words.hidden > 0 && <p className="hint">Lines hidden in this document stay as they are.</p>}
      </>
    );
  }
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
  const words = change.before.split(/\s+/);
  const coded = ["study", "status", "unfinished_wording"].includes(change.field);
  const start = change.before && !change.is_fact && !coded ? `"${words.slice(0, 6).join(" ")}${words.length > 6 ? "..." : ""}"` : "";
  const name = [change.label, field, start].filter(Boolean).join(": ");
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

interface UnplacedProps {
  row: Unplaced;
  homes: MoveTarget[];
  listId: string;
  onPick: (listId: string) => void;
  /** Lines already in the chosen place, as id and text. */
  lines: [string, string][];
  replaces: string;
  onReplace: (itemId: string) => void;
}

function UnplacedRow({ row, homes, listId, onPick, lines, replaces, onReplace }: UnplacedProps) {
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
      {listId && lines.length > 0 && (
        <SelectField
          label="Is it a new line?"
          value={replaces}
          options={[["", "Yes, add it and keep the others"] as const, ...lines.map(([id, text]) => [id, `No, it replaces: ${text}`] as const)]}
          onChange={onReplace}
        />
      )}
    </li>
  );
}

function Results({ review, onDone, onBack }: { review: Review; onDone: () => void; onBack: () => void }) {
  const { draft, library, change, create, say } = useEditor();
  const [accepted, setAccepted] = useState(() => new Set(review.changes.flatMap((c, i) => (c.preselected ? [i] : []))));
  const [homes, setHomes] = useState<Record<number, string>>({});
  const [replaced, setReplaced] = useState<Record<number, string>>({});
  const made = useRef(new Map<string, LibraryItem>());
  const confirm = useConfirm();
  const { busy, error, run } = useAction();
  const close = async () => {
    if (count === 0 || (await confirm(loseText("The pasted text and your choices")))) onDone();
  };
  const linesIn = (listId: string): [string, string][] => {
    const section = draft.sections.find((s) => s.id === listId);
    const items = section?.items ?? draft.sections.flatMap((s) => s.items).find((i) => i.id === listId)?.children ?? [];
    return items.map((i) => [i.id, contentLabel(contentOf(i, library), i.phrasing_id).slice(0, 90)]);
  };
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
      const swaps: [string, Content][] = [];
      const added: { listId: string; item: DocItem }[] = [];
      for (const [index, { content }] of unplaced.entries()) {
        const listId = homes[index];
        if (!listId || !content) continue;
        if (replaced[index]) {
          swaps.push([replaced[index], content]);
          continue;
        }
        const entry = draft.sections.flatMap((s) => s.items).find((i) => i.id === listId);
        const key = `${index}:${listId}`;
        // Kept across tries, so a failure halfway does not add the same line twice.
        const source = made.current.get(key) ?? (await create(content, entry?.library_id ?? null));
        made.current.set(key, source);
        added.push({ listId, item: newItem(source, { show_origin: !isAtHome(draft, source, listId) }) });
      }
      const chosen = review.changes.filter((_, index) => accepted.has(index));
      // One edit, so a single Undo takes all of it back.
      change((old) => added.reduce((next, { listId, item }) => addItems(next, listId, [item]), replaceWords(applyChanges(old, library, chosen), library, swaps)));
      say(`Applied ${count === 1 ? "1 change" : `${count} changes`}. Undo takes them out of this document.${added.length > 0 ? " New lines also stay in your library." : ""}`);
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
      onClose={() => void close()}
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
          dates and numbers start unselected. Check the verbs too: "helped with" and "led" are different claims. Accepted text is marked Edited here.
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
                onPick={(listId) => {
                  setHomes((old) => ({ ...old, [index]: listId }));
                  setReplaced((old) => ({ ...old, [index]: "" }));
                }}
                lines={linesIn(homes[index] ?? "")}
                replaces={replaced[index] ?? ""}
                onReplace={(id) => setReplaced((old) => ({ ...old, [index]: id }))}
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
  const confirm = useConfirm();
  const file = useRef<HTMLInputElement>(null);
  const close = async () => {
    if (!text.trim() || (await confirm(loseText("The pasted text")))) onClose();
  };
  if (review) return <Results review={review} onDone={onClose} onBack={() => setReview(null)} />;
  return (
    <Dialog
      title="Paste edited text"
      wide
      onClose={() => void close()}
      actions={
        <>
          <button type="button" className="btn" onClick={() => void close()}>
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
