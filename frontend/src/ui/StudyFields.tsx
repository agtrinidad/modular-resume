import { useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { dateText } from "../document/content";
import {
  DEGREE, STATUS_NAMES, USUAL_WORDING, filled, moveDetails, partFromLine, partLine, printStudy, titleNames, withStatus, withoutHidden, type StudyKind, type StudyPart,
} from "../document/study";
import { newId, type DocSection, type EntryContent, type Layout } from "../document/types";
import { AreaField, CheckField, TextField } from "./fields";
import { AlertIcon } from "./Icons";
import { MoveButtons } from "./MoveButtons";

/** Set when the entry is shown in a document, where a part can be left out without changing the entry. */
export interface InDocument {
  hidden: readonly string[];
  onHide: (part: StudyPart, hide: boolean) => void;
  layout: Layout;
  section?: Pick<DocSection, "condensed" | "condensed_location">;
  /** Announces what a button did. */
  say: (message: string) => void;
}

interface Props {
  content: EntryContent;
  onChange: (content: EntryContent, field: string) => void;
  uncertain?: readonly string[];
  inDocument?: InDocument;
}

const NOUNS: Record<StudyKind, string> = {
  major: "major", minor: "minor", concentration: "concentration", gpa: "GPA", honors: "honors",
  coursework: "coursework", thesis: "thesis", other: "other line",
};
const ADDABLE: StudyKind[] = ["minor", "concentration", "gpa", "honors", "coursework", "thesis", "other"];
const CAN_BE_UNDER_WAY: StudyKind[] = ["major", "minor", "concentration", "coursework", "thesis"];
const titled = (noun: string) => noun.charAt(0).toUpperCase() + noun.slice(1);

const blankPart = (kind: StudyKind): StudyPart => ({ id: newId(), kind, label: "", text: "", in_progress: false });

function hintFor(part: StudyPart): string | undefined {
  if (part.kind === "gpa" && filled(part) && !/\/|\bof\b|%/.test(part.text)) return "Add the scale, such as 3.8/4.0";
  if (part.kind === "coursework") return "Separate courses with commas. Mark the ones you are taking now as in progress, under More.";
  return undefined;
}

interface RowProps {
  part: StudyPart;
  name: string;
  hint?: string;
  uncertain?: boolean;
  isNew?: boolean;
  inDocument?: InDocument;
  /** Left out for a row that has a fixed place. */
  move?: { index: number; count: number; onMove: (to: number) => void };
  onChange: (part: StudyPart) => void;
  onRemove: () => void;
}

/** One line under a degree. The controls most people never need wait behind More. */
function PartRow({ part, name, hint = hintFor(part), uncertain, isNew, inDocument, move, onChange, onRemove }: RowProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const hidden = inDocument?.hidden.includes(part.id ?? "") ?? false;
  const noun = name.toLowerCase().replace("gpa", "GPA");
  return (
    <div className="study-part" data-hidden={hidden || undefined} data-part={part.id}>
      <div className="item-head">
        <span className="part-name" id={id}>
          {name}
          {uncertain && (
            <span className="flag">
              <AlertIcon /> Check this
            </span>
          )}
        </span>
        {hidden && <span className="tag">Hidden here</span>}
        <span className="spacer" />
        {inDocument && filled(part) && (
          <button type="button" className="btn btn-plain" aria-label={`${hidden ? "Show" : "Hide"} ${noun} in this document`} onClick={() => inDocument.onHide(part, !hidden)}>
            {hidden ? "Show" : "Hide"}
          </button>
        )}
        {(filled(part) || isNew) && (
          <button type="button" className="btn btn-plain" aria-label={`More for ${noun}`} aria-expanded={open} aria-controls={open ? `${id}-more` : undefined} onClick={() => setOpen(!open)}>
            More
          </button>
        )}
      </div>
      <AreaField
        label={name}
        labelledBy={id}
        name={`study-${part.kind}`}
        singleParagraph
        hint={hint}
        value={part.text}
        onChange={(text) => onChange({ ...part, text })}
        inputRef={(element) => {
          if (!isNew || !element || element.dataset.ready) return;
          element.dataset.ready = "true";
          element.focus();
        }}
      />
      {open && (
        <div className="actions stack-small" id={`${id}-more`} role="group" aria-label={`More for ${noun}`}>
          <TextField label="Your own label (optional)" hint="Such as Track. It prints before the text." value={part.label ?? ""} onChange={(label) => onChange({ ...part, label })} />
          {(CAN_BE_UNDER_WAY.includes(part.kind) || part.in_progress) && (
            <CheckField label="In progress" checked={!!part.in_progress} onChange={(in_progress) => onChange({ ...part, in_progress })} />
          )}
          <div className="row">
            {move && move.count > 1 && <MoveButtons {...move} />}
            <button type="button" className="btn" onClick={onRemove}>
              Remove {noun}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/** The major has a place of its own in the form, so it is asked for without being demanded. */
export function MajorField({ content, onChange, uncertain, inDocument }: Props) {
  const [blank, setBlank] = useState(() => blankPart("major"));
  const study = content.study ?? [];
  const major = study.find((p) => p.kind === "major");
  const save = (next: StudyPart[]) => onChange({ ...content, study: next }, "study");
  const remove = () => {
    // A new id, or the next major typed here would inherit "hidden" from this one.
    setBlank(blankPart("major"));
    save(study.filter((p) => p !== major));
  };
  const repeated = major && titleNames(content.title, major.text) && !inDocument?.hidden.includes(major.id ?? "");
  return (
    <div className="stack-small">
      <PartRow
        part={major ?? blank}
        name="Major"
        hint={major ? undefined : "Leave this empty if the degree already names it"}
        uncertain={!!major && filled(major) && uncertain?.includes("study")}
        inDocument={inDocument}
        onChange={(part) => save(major ? study.map((p) => (p === major ? part : p)) : [part, ...study])}
        onRemove={remove}
      />
      {repeated && (
        <div className="quiet-offer">
          <p className="hint">Your degree already says {major.text.trim()}.</p>
          <button type="button" className="btn btn-plain" onClick={() => (inDocument ? inDocument.onHide(major, true) : remove())}>
            {inDocument ? "Hide the major line here" : "Leave the major line out"}
          </button>
        </div>
      )}
    </div>
  );
}

/** Minors, GPA and the rest. With `canAdd` false it shows only what the entry already has. */
export function StudyParts({ content, onChange, uncertain, inDocument, canAdd = true }: Props & { canAdd?: boolean }) {
  const [adding, setAdding] = useState<StudyPart | null>(null);
  const [note, setNote] = useState("");
  const tell = inDocument?.say ?? setNote;
  const doubt = !!uncertain?.includes("study");
  const study = content.study ?? [];
  const lead = canAdd ? study.find((p) => p.kind === "major") : undefined;
  const placed = study.filter((p) => p !== lead);
  const save = (next: StudyPart[]) => onChange({ ...content, study: next }, "study");
  const rows = adding ? [...placed, adding] : placed;
  const name = (part: StudyPart, index: number) => {
    const earlier = rows.slice(0, index).filter((p) => p.kind === part.kind).length + (part.kind === "major" && lead ? 1 : 0);
    return titled(NOUNS[part.kind]) + (earlier > 0 ? ` ${earlier + 1}` : "");
  };
  const moveTo = (from: number, to: number) => {
    const moving = placed[from]!;
    const place = study.indexOf(placed[to]!);
    const rest = study.filter((p) => p !== moving);
    save([...rest.slice(0, place), moving, ...rest.slice(place)]);
    tell(`Moved ${to < from ? "up" : "down"}: ${partLine(moving)}`);
  };
  const box = useRef<HTMLDivElement>(null);
  const moveLines = () => {
    const next = moveDetails(content);
    const count = (next.study ?? []).length - study.length;
    const first = next.study?.[study.length]?.id;
    const form = box.current?.parentElement;
    // The button is gone after this, and the new field is what the user came for. Focus moves at
    // once, because a frame later it could take the keys meant for a field chosen meanwhile.
    flushSync(() => onChange(next, "study"));
    form?.querySelector<HTMLElement>(`[data-part="${first}"] textarea`)?.focus();
    tell(`Moved ${count === 1 ? "1 line" : `${count} lines`}`);
  };
  const oldLines = canAdd ? (content.details ?? []).filter((line) => partFromLine(line)) : [];
  return (
    <>
      {rows.map((part, index) => (
        <PartRow
          key={part.id ?? index}
          part={part}
          name={name(part, index)}
          uncertain={doubt && filled(part)}
          isNew={part === adding}
          inDocument={inDocument}
          move={part === adding ? undefined : { index, count: placed.length, onMove: (to) => moveTo(index, to) }}
          onChange={(next) => {
            if (part !== adding) save(study.map((p) => (p === part ? next : p)));
            else if (!filled(next)) setAdding(next);
            else {
              // Only a row with text becomes part of the entry, so an unused one leaves no trace.
              save([...study, next]);
              setAdding(null);
            }
          }}
          onRemove={() => (part === adding ? setAdding(null) : save(study.filter((p) => p !== part)))}
        />
      ))}
      {oldLines.length > 0 && (
        <div className="quiet-offer" ref={box}>
          <p className="hint">These detail lines have fields of their own now: {oldLines.join("; ")}</p>
          <button type="button" className="btn" onClick={moveLines}>
            Move to education fields
          </button>
        </div>
      )}
      {canAdd && (
        <fieldset className="stack-small">
          <legend>
            Add to this degree (all optional)
            {/* With no line to mark, the doubt is about what may be missing. */}
            {doubt && !study.some(filled) && (
              <span className="flag">
                <AlertIcon /> Check this
              </span>
            )}
          </legend>
          <div className="row">
            {(lead ? (["major", ...ADDABLE] as const) : ADDABLE).map((kind) => (
              <button key={kind} type="button" className="btn" aria-label={`Add ${kind === "major" ? "another major" : NOUNS[kind]}`} onClick={() => setAdding(blankPart(kind))}>
                {kind === "major" ? "Another major" : titled(NOUNS[kind])}
              </button>
            ))}
          </div>
        </fieldset>
      )}
      {!inDocument && (
        <p className="visually-hidden" role="status">
          {note}
        </p>
      )}
    </>
  );
}

const STATUSES = ["completed", "expected", "not_completed"] as const;
const WORDINGS = ["", `Studies toward ${DEGREE}`];

function Wording({ content, onChange }: Props) {
  const name = useId();
  const wording = content.unfinished_wording ?? "";
  const [own, setOwn] = useState(!WORDINGS.includes(wording));
  const set = (unfinished_wording: string) => onChange({ ...content, unfinished_wording }, "unfinished_wording");
  const degree = content.title.trim() || "your degree";
  return (
    <fieldset className="choices" data-field="unfinished_wording">
      <legend>How to say it</legend>
      {WORDINGS.map((pattern) => (
        <label key={pattern} className="check">
          <input
            type="radio"
            name={name}
            checked={!own && wording === pattern}
            onChange={() => {
              setOwn(false);
              set(pattern);
            }}
          />
          <span>{(pattern || USUAL_WORDING).replace(DEGREE, () => degree)}</span>
        </label>
      ))}
      <label className="check">
        <input
          type="radio"
          name={name}
          checked={own}
          onChange={() => {
            setOwn(true);
            set(wording || USUAL_WORDING);
          }}
        />
        <span>My own words</span>
      </label>
      {own && <TextField label="Your words" hint={`${DEGREE} is replaced by the degree. You can leave it out.`} value={wording} onChange={set} />}
    </fieldset>
  );
}

export function StatusFields({ content, onChange, uncertain }: Props) {
  const name = useId();
  const set = (status: EntryContent["status"]) => {
    // A degree that is over cannot also be current.
    const over = (status === "completed" || status === "not_completed") && content.dates?.present;
    onChange({ ...content, status, ...(over && { dates: { ...content.dates, present: false } }) }, "status");
  };
  const chosen = STATUSES.some((status) => status === content.status);
  return (
    <>
      <fieldset className="choices" data-field="status">
        <legend>
          Did you finish? (optional)
          {uncertain?.includes("status") && (
            <span className="flag">
              <AlertIcon /> Check this
            </span>
          )}
        </legend>
        <div className="choice-row">
          {STATUSES.map((status) => (
            <label key={status} className="check">
              <input type="radio" name={name} checked={content.status === status} onChange={() => set(status)} />
              <span>{STATUS_NAMES[status]}</span>
            </label>
          ))}
          {chosen && (
            <button type="button" className="btn btn-plain" onClick={() => set("not_stated")}>
              Clear this choice
            </button>
          )}
        </div>
      </fieldset>
      {content.status === "not_completed" && <Wording content={content} onChange={onChange} />}
    </>
  );
}

/** The words the page will use, because a status or a label changes them in ways a form cannot show. */
export function PrintsAs({ content, inDocument }: Pick<Props, "content" | "inDocument">) {
  const { layout, section, hidden = [] } = inDocument ?? {};
  const printed = printStudy(withoutHidden(content, hidden), layout?.study_style === "compact");
  const dates = withStatus(dateText(content.dates, layout?.date_format ?? "month_yyyy"), printed);
  if (!printed.title && printed.lines.length === 0) return null;
  return (
    <div className="prints-as" role="group" aria-label="Prints as">
      <p className="hint">Prints as</p>
      {printed.title && <p className="prints-title">{printed.title}</p>}
      {dates && <p>{dates}</p>}
      {section?.condensed && section.condensed_location && content.location && <p>{content.location}</p>}
      {section?.condensed
        ? printed.lines.length > 0 && <p className="hint">The other lines are not printed in a one-line section.</p>
        : printed.lines.map((line, index) => <p key={index}>{line}</p>)}
    </div>
  );
}
