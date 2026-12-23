import type { Schema } from "../api/client";
import { EntryDetailFields, EntryFactFields, SkillFields } from "../ui/ContentFields";
import { AreaField, TextField } from "../ui/fields";
import { categoryOf, changeEntry, newEntry, type ImportEntry, type ImportSection } from "./draft";
import { SourceBeside } from "./SourceBeside";

type Source = Schema["SourceLine"][];

const replaceAt = <T,>(list: T[] | undefined, index: number, value: T) => (list ?? []).map((v, i) => (i === index ? value : v));
const without = <T,>(list: T[] | undefined, index: number) => (list ?? []).filter((_, i) => i !== index);

function Lines({ label, lines, onChange }: { label: string; lines: string[]; onChange: (lines: string[]) => void }) {
  return (
    <div className="stack-small">
      {lines.map((text, index) => (
        <div className="line-edit" key={index}>
          <AreaField label={`${label} ${index + 1}`} singleParagraph value={text} onChange={(next) => onChange(replaceAt(lines, index, next))} />
          <button type="button" className="btn" aria-label={`Remove ${label.toLowerCase()} ${index + 1}`} onClick={() => onChange(without(lines, index))}>
            Remove
          </button>
        </div>
      ))}
      <button type="button" className="btn" onClick={() => onChange([...lines, ""])}>
        Add {label.toLowerCase()}
      </button>
    </div>
  );
}

function EntryReview({ entry, source, onChange, onRemove }: {
  entry: ImportEntry;
  source: Source;
  onChange: (entry: ImportEntry) => void;
  onRemove: () => void;
}) {
  const uncertain = entry.uncertain_fields ?? [];
  const setContent = (content: ImportEntry["content"]) => onChange({ ...entry, content });
  const shown = entry.content.category === "education" ? /^(organization|title|dates|study|status|unfinished|location)/ : /^(organization|title|dates|study|status|unfinished)/;
  const hiddenDoubt = uncertain.some((field) => !shown.test(field));
  return (
    <SourceBeside source={source} lines={entry.source_lines ?? []}>
      <EntryFactFields content={entry.content} uncertain={uncertain} onChange={setContent} />
      <details open={hiddenDoubt || undefined}>
        <summary>More fields</summary>
        <div className="import-fields">
          <EntryDetailFields content={entry.content} uncertain={uncertain} onChange={setContent} />
        </div>
      </details>
      <Lines label="Bullet" lines={entry.bullets ?? []} onChange={(bullets) => onChange({ ...entry, bullets })} />
      <button type="button" className="btn" onClick={onRemove}>
        Remove this entry
      </button>
    </SourceBeside>
  );
}

export function ImportSectionFields({ section, source, onChange, onRemove }: {
  section: ImportSection;
  source: Source;
  onChange: (change: (section: ImportSection) => ImportSection) => void;
  onRemove: () => void;
}) {
  const name = section.title || "Untitled section";
  const patch = (value: Partial<ImportSection>) => onChange((old) => ({ ...old, ...value }));
  return (
    <section aria-label={name} className="stack">
      <h2>{name}</h2>
      <div className="row">
        <TextField label="Section title" value={section.title} onChange={(title) => patch({ title })} />
        <button type="button" className="btn" onClick={onRemove}>
          Remove section {name}
        </button>
      </div>
      {section.kind === "entries" && (
        <>
          {(section.entries ?? []).map((entry, index) => (
            <EntryReview
              key={index}
              entry={entry}
              source={source}
              onChange={(next) => onChange((old) => changeEntry(old, index, () => next))}
              onRemove={() => patch({ entries: without(section.entries, index) })}
            />
          ))}
          <button type="button" className="btn" onClick={() => patch({ entries: [...(section.entries ?? []), newEntry({ category: categoryOf(section) })] })}>
            Add entry to {name}
          </button>
        </>
      )}
      {section.kind === "skills" && (
        <SourceBeside source={source} lines={section.source_lines ?? []}>
          {(section.skills ?? []).map((skill, index) => (
            <div className="line-edit" key={index}>
              <div className="stack-small">
                <SkillFields content={skill} onChange={(next) => patch({ skills: replaceAt(section.skills, index, next as Schema["SkillContent"]) })} />
              </div>
              <button type="button" className="btn" aria-label={`Remove skill line ${index + 1}`} onClick={() => patch({ skills: without(section.skills, index) })}>
                Remove
              </button>
            </div>
          ))}
          <button type="button" className="btn" onClick={() => patch({ skills: [...(section.skills ?? []), { kind: "skill", label: "", items: [] }] })}>
            Add skill line
          </button>
        </SourceBeside>
      )}
      {(section.kind === "text" || section.kind === "bullets") && (
        <SourceBeside source={source} lines={section.source_lines ?? []}>
          <Lines label={section.kind === "text" ? "Paragraph" : "Bullet"} lines={section.texts ?? []} onChange={(texts) => patch({ texts })} />
        </SourceBeside>
      )}
    </section>
  );
}
