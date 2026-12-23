import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { sameValue, splitItems } from "../document/content";
import type { DateRange } from "../document/types";
import { AlertIcon } from "./Icons";

interface FieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  /** Used to find the field again, for example from a check. */
  name?: string;
  hint?: string;
  /** The importer was not sure about this value. */
  uncertain?: boolean;
  type?: string;
  required?: boolean;
  onKeyDown?: (event: KeyboardEvent<HTMLElement>) => void;
}

function Label({ id, label, uncertain }: { id: string; label: string; uncertain?: boolean }) {
  return (
    <label htmlFor={id}>
      {label}
      {uncertain && (
        <span className="flag">
          <AlertIcon /> Check this
        </span>
      )}
    </label>
  );
}

export function TextField({ label, value, onChange, name, hint, uncertain, type = "text", required, onKeyDown }: FieldProps) {
  const id = useId();
  return (
    <div className="field">
      <Label id={id} label={label} uncertain={uncertain} />
      <input
        id={id}
        type={type}
        value={value}
        data-field={name}
        required={required}
        autoComplete="off"
        aria-describedby={hint ? `${id}-hint` : undefined}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {hint && (
        <p id={`${id}-hint`} className="hint">
          {hint}
        </p>
      )}
    </div>
  );
}

const GROWS_BY_ITSELF = typeof CSS !== "undefined" && CSS.supports?.("field-sizing", "content");

interface AreaProps extends FieldProps {
  /** One paragraph: line breaks become spaces, and Enter does not add one. */
  singleParagraph?: boolean;
  /** For a field whose visible label sits elsewhere in its row. */
  labelledBy?: string;
  inputRef?: (element: HTMLTextAreaElement | null) => void;
}

export function AreaField({ label, value, onChange, name, hint, uncertain, singleParagraph, labelledBy, onKeyDown, inputRef }: AreaProps) {
  const id = useId();
  const ref = useRef<HTMLTextAreaElement | null>(null);
  useLayoutEffect(() => {
    const area = ref.current;
    if (!area || GROWS_BY_ITSELF) return;
    area.style.height = "auto";
    area.style.height = `${area.scrollHeight + 2}px`;
  }, [value]);
  return (
    <div className="field">
      {!labelledBy && <Label id={id} label={label} uncertain={uncertain} />}
      <textarea
        id={id}
        ref={(element) => {
          ref.current = element;
          inputRef?.(element);
        }}
        rows={1}
        value={value}
        data-field={name}
        aria-labelledby={labelledBy}
        aria-describedby={hint ? `${id}-hint` : undefined}
        onChange={(event) =>
          onChange(singleParagraph ? event.target.value.replace(/\s*\n\s*/g, " ") : event.target.value)
        }
        onKeyDown={(event) => {
          if (singleParagraph && event.key === "Enter") event.preventDefault();
          onKeyDown?.(event);
        }}
      />
      {hint && (
        <p id={`${id}-hint`} className="hint">
          {hint}
        </p>
      )}
    </div>
  );
}

interface ListProps extends Omit<FieldProps, "value" | "onChange"> {
  value: string[];
  onChange: (value: string[]) => void;
  /** "commas" for short items on one line, "lines" for one item per line. */
  as: "commas" | "lines";
}

const PARSE = {
  commas: splitItems,
  lines: (text: string) => text.split("\n").map((line) => line.trim()).filter(Boolean),
};

/** Keeps the raw text while typing, so a trailing comma or line break is not swallowed. */
export function ListField({ value, onChange, as, ...rest }: ListProps) {
  const join = as === "commas" ? ", " : "\n";
  const [text, setText] = useState(value.join(join));
  const shown = sameValue(PARSE[as](text), value) ? text : value.join(join);
  return (
    <AreaField
      {...rest}
      value={shown}
      singleParagraph={as === "commas"}
      onChange={(next) => {
        setText(next);
        onChange(PARSE[as](next));
      }}
    />
  );
}

export function SelectField<T extends string>({ label, value, onChange, options, name, hint, uncertain }: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: readonly (readonly [T, string])[];
  name?: string;
  hint?: string;
  uncertain?: boolean;
}) {
  const id = useId();
  return (
    <div className="field">
      <Label id={id} label={label} uncertain={uncertain} />
      <select id={id} value={value} data-field={name} aria-describedby={hint ? `${id}-hint` : undefined} onChange={(event) => onChange(event.target.value as T)}>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
      {hint && (
        <p id={`${id}-hint`} className="hint">
          {hint}
        </p>
      )}
    </div>
  );
}

export function CheckField({ label, checked, onChange }: { label: ReactNode; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span>{label}</span>
    </label>
  );
}

type PartialDate = NonNullable<DateRange["start"]>;

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"].map((name, index) => [String(index + 1), name] as const);

function DatePart({ label, value, onChange, name }: {
  label: string;
  value: PartialDate | null;
  onChange: (value: PartialDate | null) => void;
  name?: string;
}) {
  const [text, setText] = useState(value ? String(value.year) : "");
  const id = useId();
  const valid = /^(19\d\d|20\d\d|2100)$/.test(text);
  useEffect(() => {
    setText((old) => (value ? String(value.year) : /^\d{4}$/.test(old) ? "" : old));
  }, [value]);
  const typed = (next: string) => {
    setText(next);
    if (next === "") onChange(null);
    else if (/^(19\d\d|20\d\d|2100)$/.test(next)) onChange({ year: Number(next), month: value?.month ?? null });
  };
  return (
    <div className="date-part">
      <div className="field">
        <label htmlFor={id}>{label} year</label>
        <input
          id={id}
          inputMode="numeric"
          maxLength={4}
          value={text}
          data-field={name}
          aria-invalid={text !== "" && !valid}
          aria-describedby={text !== "" && !valid ? `${id}-hint` : undefined}
          onChange={(event) => typed(event.target.value.replace(/\D/g, ""))}
        />
        {text !== "" && !valid && (
          <p id={`${id}-hint`} className="hint">
            Use four digits, 1900 to 2100
          </p>
        )}
      </div>
      {value && (
        <SelectField
          label={`${label} month`}
          value={value.month ? String(value.month) : ""}
          options={[["", "Not given"], ...MONTHS]}
          onChange={(month) => onChange({ year: value.year, month: month ? Number(month) : null })}
        />
      )}
    </div>
  );
}

export function DateRangeFields({ value, onChange, uncertain, canBeCurrent = true }: {
  value: DateRange | undefined;
  onChange: (value: DateRange) => void;
  uncertain?: boolean;
  /** False hides "Still current", unless it is on and has to be turned off. */
  canBeCurrent?: boolean;
}) {
  const dates = { start: value?.start ?? null, end: value?.end ?? null, present: value?.present ?? false };
  return (
    <fieldset className="dates">
      <legend>
        Dates
        {uncertain && (
          <span className="flag">
            <AlertIcon /> Check this
          </span>
        )}
      </legend>
      <DatePart label="Start" name="dates" value={dates.start} onChange={(start) => onChange({ ...dates, start })} />
      {!dates.present && <DatePart label="End" value={dates.end} onChange={(end) => onChange({ ...dates, end })} />}
      {(canBeCurrent || dates.present) && (
        <CheckField
          label="Still current"
          checked={dates.present}
          onChange={(present) => onChange({ ...dates, present, end: present ? null : dates.end })}
        />
      )}
    </fieldset>
  );
}
