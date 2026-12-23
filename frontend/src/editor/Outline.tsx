import { SECTIONS } from "../document/edit";
import { Empty } from "../ui/States";
import { AddSection } from "./AddSection";
import { useEditor } from "./EditorContext";
import { ProfileCard } from "./ProfileCard";
import { SectionCard } from "./SectionCard";
import { SortableList } from "./SortableList";

export function Outline() {
  const { draft } = useEditor();
  return (
    <div className="outline">
      <ProfileCard />
      {draft.sections.length === 0 ? (
        <Empty>
          <p>Sections such as Education and Experience go here. Add the first one below.</p>
        </Empty>
      ) : (
        <SortableList listId={SECTIONS} rows={draft.sections.map((s) => ({ id: s.id, name: s.title || "Untitled section" }))}>
          {draft.sections.map((section, index) => (
            <SectionCard key={section.id} section={section} index={index} />
          ))}
        </SortableList>
      )}
      <AddSection />
    </div>
  );
}
