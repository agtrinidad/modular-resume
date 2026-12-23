import { useState } from "react";
import { addSection } from "../document/edit";
import type { SectionKind } from "../document/types";
import { SelectField, TextField } from "../ui/fields";
import { useEditor } from "./EditorContext";

const COMMON: [string, SectionKind][] = [
  ["Summary", "text"],
  ["Education", "entries"],
  ["Experience", "entries"],
  ["Projects", "entries"],
  ["Skills", "skills"],
  ["Leadership", "entries"],
  ["Research", "entries"],
  ["Honors", "entries"],
  ["Publications", "entries"],
];

const KINDS: [SectionKind, string][] = [
  ["entries", "Entries, such as jobs or degrees"],
  ["bullets", "Bullets from any entry"],
  ["text", "Paragraphs"],
  ["skills", "Skill lines"],
];

export function AddSection() {
  const { draft, change, say } = useEditor();
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<SectionKind>("entries");
  const add = (name: string, as: SectionKind) => {
    change((old) => addSection(old, as, name));
    say(`Added ${name}`);
  };
  const used = new Set(draft.sections.map((s) => s.title.trim().toLowerCase()));
  const offered = COMMON.filter(([name]) => !used.has(name.toLowerCase()));
  return (
    <section className="add-section stack-small" aria-labelledby="add-section-heading">
      <h2 id="add-section-heading">Add a section</h2>
      {offered.length > 0 && (
        <div className="row">
          {offered.map(([name, as]) => (
            <button key={name} type="button" className="btn" onClick={() => add(name, as)}>
              Add {name}
            </button>
          ))}
        </div>
      )}
      <form
        data-local
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          if (!title.trim()) return;
          add(title.trim(), kind);
          setTitle("");
        }}
      >
        <TextField label="Section title" value={title} onChange={setTitle} />
        <SelectField label="What it holds" value={kind} onChange={setKind} options={KINDS} />
        <button type="submit" className="btn" disabled={!title.trim()}>
          Add section
        </button>
      </form>
    </section>
  );
}
