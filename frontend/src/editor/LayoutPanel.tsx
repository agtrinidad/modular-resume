import { useId, useState } from "react";
import type { Layout } from "../document/types";
import { CheckField, SelectField } from "../ui/fields";
import { useEditor } from "./EditorContext";
import { LIMITS, type LimitedKey } from "./limits";
import { PresetControls } from "./PresetControls";

const PAPERS: [Layout["paper"], string][] = [
  ["us-letter", "US Letter"],
  ["a4", "A4"],
];
const DATES: [Layout["date_format"], string][] = [
  ["month_yyyy", "June 2024"],
  ["mon_yyyy", "Jun 2024"],
  ["mm_yyyy", "06/2024"],
  ["yyyy", "2024"],
];

/** Values out of range stay in the field with a message and are never applied. */
function NumberField({ name, value, onChange }: { name: LimitedKey; value: number; onChange: (value: number) => void }) {
  const { min, max, step, label, unit } = LIMITS[name];
  const id = useId();
  const [typed, setTyped] = useState<string | null>(null);
  const number = Number(typed);
  const allowed = (n: number) => n >= min && n <= max && (name !== "page_limit" || Number.isInteger(n));
  const bad = typed !== null && (typed.trim() === "" || !allowed(number));
  return (
    <div className="field">
      <label htmlFor={id}>
        {label} ({unit})
      </label>
      <input
        id={id}
        type="number"
        min={min}
        max={max}
        step={step}
        value={typed ?? value}
        aria-invalid={bad}
        aria-describedby={`${id}-hint`}
        onChange={(event) => {
          const next = event.target.value;
          setTyped(next);
          if (next.trim() !== "" && allowed(Number(next))) onChange(Number(next));
        }}
        onBlur={() => setTyped(null)}
      />
      <p id={`${id}-hint`} className="hint">
        {bad ? `Enter a number from ${min} to ${max}. Now using ${value}.` : `${min} to ${max}`}
      </p>
    </div>
  );
}

export function LayoutPanel({ presetId, onPreset }: { presetId: string | null; onPreset: (id: string | null) => void }) {
  const { draft, change } = useEditor();
  const { layout } = draft;
  const set = <K extends keyof Layout>(key: K, value: Layout[K]) =>
    change((old) => ({ ...old, layout: { ...old.layout, [key]: value } }), `layout:${key}`);
  const number = (name: Exclude<LimitedKey, "page_limit">) => (
    <NumberField key={name} name={name} value={layout[name]} onChange={(value) => set(name, value)} />
  );
  return (
    <div className="stack" data-live>
      <h2 className="visually-hidden">Layout</h2>
      <div className="field-grid">
        <SelectField label="Paper" value={layout.paper} options={PAPERS} onChange={(paper) => set("paper", paper)} />
        <SelectField label="Dates look like" value={layout.date_format} options={DATES} onChange={(format) => set("date_format", format)} />
        {number("font_size_pt")}
        {number("line_spacing")}
        {number("margin_x_in")}
        {number("margin_y_in")}
        {number("section_spacing_pt")}
        {number("entry_spacing_pt")}
        {layout.page_limit !== null && (
          <NumberField name="page_limit" value={layout.page_limit} onChange={(limit) => set("page_limit", limit)} />
        )}
      </div>
      <CheckField label="Limit the number of pages" checked={layout.page_limit !== null} onChange={(on) => set("page_limit", on ? 1 : null)} />
      <PresetControls presetId={presetId} onPreset={onPreset} />
    </div>
  );
}
