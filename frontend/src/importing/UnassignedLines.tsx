import { useState } from "react";
import type { Schema } from "../api/client";
import { SelectField } from "../ui/fields";
import { lineTargets, placeLine, type ImportDraft } from "./draft";

function Line({ line, draft, onPlace, onLeaveOut }: {
  line: Schema["SourceLine"];
  draft: ImportDraft;
  onPlace: (target: string) => void;
  onLeaveOut: () => void;
}) {
  const targets = lineTargets(draft);
  const [target, setTarget] = useState(targets[0]?.value ?? "");
  return (
    <li className="unassigned">
      <blockquote>{line.text}</blockquote>
      <div className="row">
        <SelectField label="Place into" value={target} onChange={setTarget} options={targets.map((t) => [t.value, t.label] as const)} />
        <button type="button" className="btn" aria-label={`Place line: ${line.text}`} onClick={() => onPlace(target)}>
          Place
        </button>
        <button type="button" className="btn" aria-label={`Leave out line: ${line.text}`} onClick={onLeaveOut}>
          Leave out
        </button>
      </div>
    </li>
  );
}

export function UnassignedLines({ draft, leftOut, onLeftOut, onChange }: {
  draft: ImportDraft;
  leftOut: number[];
  onLeftOut: (lines: number[]) => void;
  onChange: (draft: ImportDraft) => void;
}) {
  const lines = draft.source.filter((line) => draft.unassigned?.includes(line.number));
  if (lines.length === 0) return null;
  const open = lines.filter((line) => !leftOut.includes(line.number));
  const skipped = lines.filter((line) => leftOut.includes(line.number));
  return (
    <section aria-labelledby="unassigned-heading" className="stack">
      <h2 id="unassigned-heading">Lines without a place</h2>
      <ul className="plain">
        {open.map((line) => (
          <Line
            key={line.number}
            line={line}
            draft={draft}
            onPlace={(target) => onChange(placeLine(draft, line.number, target))}
            onLeaveOut={() => onLeftOut([...leftOut, line.number])}
          />
        ))}
        {skipped.map((line) => (
          <li key={line.number} className="unassigned">
            <p>Left out: {line.text}</p>
            <button
              type="button"
              className="btn"
              aria-label={`Bring back line: ${line.text}`}
              onClick={() => onLeftOut(leftOut.filter((n) => n !== line.number))}
            >
              Bring back
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
