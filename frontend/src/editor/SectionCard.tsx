import { useState } from "react";
import { KIND_FOR_SECTION, KIND_NAMES, contentLabel, contentOf } from "../document/content";
import { SECTIONS, removeSection, reorder, updateSection } from "../document/edit";
import type { DocSection } from "../document/types";
import { CheckField, TextField } from "../ui/fields";
import { ChevronIcon } from "../ui/Icons";
import { MoveButtons } from "../ui/MoveButtons";
import { AddContent } from "./AddContent";
import { useEditor } from "./EditorContext";
import { EntryCard } from "./EntryCard";
import { LineItem } from "./LineItem";
import { SortableList, SortableRow } from "./SortableList";

const EMPTY: Record<DocSection["kind"], string> = {
  entries: "Jobs, degrees or projects go here.",
  bullets: "Bullets from any entry go here. Move one with its More button, or add one below.",
  text: "Paragraphs go here, such as a summary.",
  skills: "Skill lines go here, such as Languages: Python, SQL.",
};

function SectionActions({ section, index }: { section: DocSection; index: number }) {
  const { draft, change, say } = useEditor();
  const name = section.title || "Untitled section";
  return (
    <div className="actions row" id={`actions-${section.id}`} role="group" aria-label={`Actions for ${name}`}>
      <div data-live className="title-field">
        <TextField
          label="Section title"
          name="title"
          value={section.title}
          onChange={(title) => change((old) => updateSection(old, section.id, { title }), `${section.id}:title`)}
        />
      </div>
      <MoveButtons index={index} count={draft.sections.length} onMove={(to) => change((old) => reorder(old, SECTIONS, index, to))} />
      <button
        type="button"
        className="btn"
        onClick={() => {
          change((old) => removeSection(old, section.id));
          say(`Removed ${name} from this document. Its items are still in your library, and Undo brings it back.`);
        }}
      >
        Remove from this document
      </button>
      {section.kind === "entries" && (
        <div className="stack-small">
          <CheckField
            label="Condensed: one line per entry, no bullets"
            checked={section.condensed}
            onChange={(condensed) => change((old) => updateSection(old, section.id, { condensed }))}
          />
          {section.condensed && (
            <CheckField
              label="Show location"
              checked={section.condensed_location}
              onChange={(condensed_location) => change((old) => updateSection(old, section.id, { condensed_location }))}
            />
          )}
          <CheckField
            label="Title first, then the organization"
            checked={section.title_first}
            onChange={(title_first) => change((old) => updateSection(old, section.id, { title_first }))}
          />
        </div>
      )}
    </div>
  );
}

export function SectionCard({ section, index }: { section: DocSection; index: number }) {
  const { change, library, collapsed, toggleCollapsed } = useEditor();
  const [actions, setActions] = useState(false);
  const name = section.title || "Untitled section";
  const open = !collapsed.has(section.id);
  const kind = KIND_FOR_SECTION[section.kind];
  const rows = section.items.map((item) => ({ id: item.id, name: contentLabel(contentOf(item, library), item.phrasing_id) }));
  return (
    <SortableRow
      row={{ id: section.id, name }}
      className={section.visible ? "section-card" : "section-card is-hidden"}
      attributes={{ "data-section": section.id }}
    >
      {(handle) => (
        <>
          <div className="section-head">
            {handle}
            <h2>
              <button type="button" className="btn btn-plain" aria-expanded={open} onClick={() => toggleCollapsed(section.id)}>
                <ChevronIcon open={open} /> {name}
              </button>
            </h2>
            {!section.visible && <span className="tag">Hidden</span>}
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`${section.visible ? "Hide" : "Show"} section ${name}`}
              onClick={() => change((old) => updateSection(old, section.id, { visible: !section.visible }))}
            >
              {section.visible ? "Hide" : "Show"}
            </button>
            <button
              type="button"
              className="btn btn-plain"
              aria-label={`More for section ${name}`}
              aria-expanded={actions}
              aria-controls={actions ? `actions-${section.id}` : undefined}
              onClick={() => setActions(!actions)}
            >
              More
            </button>
          </div>
          {actions && <SectionActions section={section} index={index} />}
          {open && (
            <div className="section-body">
              {section.condensed && <p className="hint">Condensed: one line per entry. Bullets, detail lines and lines such as GPA or coursework are kept here but not printed.</p>}
              {section.items.length === 0 && <p className="state">{EMPTY[section.kind]}</p>}
              <SortableList listId={section.id} rows={rows}>
                {section.items.map((item, position) =>
                  section.kind === "entries" ? (
                    <EntryCard key={item.id} item={item} index={position} listId={section.id} count={section.items.length} />
                  ) : (
                    <LineItem
                      key={item.id}
                      item={item}
                      index={position}
                      listId={section.id}
                      count={section.items.length}
                      noun={KIND_NAMES[kind]}
                      canShowOrigin={section.kind === "bullets"}
                    />
                  ),
                )}
              </SortableList>
              <AddContent listId={section.id} kind={kind} place={name} />
            </div>
          )}
        </>
      )}
    </SortableRow>
  );
}
