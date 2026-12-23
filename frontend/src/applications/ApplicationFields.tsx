import type { Schema } from "../api/client";
import { useDirections } from "../api/tailoring";
import { AreaField, SelectField, TextField } from "../ui/fields";

export type ApplicationForm = Required<Schema["ApplicationInput"]>;

interface Props {
  /** Shown under the direction. */
  directionHint?: string;
  value: ApplicationForm;
  onChange: (value: ApplicationForm) => void;
}

export function ApplicationFields({ value, onChange, directionHint }: Props) {
  const directions = useDirections();
  const set = (patch: Partial<ApplicationForm>) => onChange({ ...value, ...patch });
  return (
    <>
      <div className="field-pair">
        <TextField label="Company" required value={value.company} onChange={(company) => set({ company })} />
        <TextField label="Role (optional)" value={value.role} onChange={(role) => set({ role })} />
      </div>
      <div className="long-text">
        <AreaField
          label="Job posting (optional)"
          hint="Paste the whole text. The app lists the terms it finds and where your document has them. It stays on this computer."
          value={value.posting}
          onChange={(posting) => set({ posting })}
        />
      </div>
      {(directions.data?.length ?? 0) > 0 && (
        <SelectField
          label="Direction"
          hint={directionHint}
          value={value.direction_id ?? ""}
          options={[["", "None"], ...(directions.data ?? []).map((d) => [d.id, d.name] as const)]}
          onChange={(id) => set({ direction_id: id || null })}
        />
      )}
      <div className="field-pair">
        <TextField label="Deadline (optional)" type="date" value={value.deadline ?? ""} onChange={(day) => set({ deadline: day || null })} />
        <TextField label="Link to the posting (optional)" type="url" value={value.url} onChange={(url) => set({ url })} />
      </div>
      <AreaField label="Private notes (optional)" value={value.notes} onChange={(notes) => set({ notes })} />
    </>
  );
}
