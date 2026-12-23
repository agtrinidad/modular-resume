import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type Announcements, type DragEndEvent, type UniqueIdentifier } from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import type { ReactNode } from "react";
import { reorder } from "../document/edit";
import { GripIcon } from "../ui/Icons";
import { useEditor } from "./EditorContext";

interface Row {
  id: string;
  name: string;
}

/** One reorderable list. Lists nest, and each one only moves its own rows. */
export function SortableList({ listId, rows, children }: { listId: string; rows: Row[]; children: ReactNode }) {
  const { change } = useEditor();
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const ids = rows.map((row) => row.id);
  const name = (id: UniqueIdentifier) => rows.find((row) => row.id === id)?.name ?? "Item";
  const position = (id: UniqueIdentifier | undefined) => `position ${ids.indexOf(String(id)) + 1} of ${ids.length}`;
  // Both use the same words, because a drag reports being over its own row as soon as it starts.
  const holding = (id: UniqueIdentifier, over: UniqueIdentifier) => `Holding ${name(id)}, ${position(over)}`;
  const announcements: Announcements = {
    onDragStart: ({ active }) => holding(active.id, active.id),
    onDragOver: ({ active, over }) => (over ? holding(active.id, over.id) : undefined),
    onDragEnd: ({ active, over }) => `Dropped ${name(active.id)} at ${position(over?.id ?? active.id)}`,
    onDragCancel: ({ active }) => `Put ${name(active.id)} back`,
  };
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    const from = ids.indexOf(String(active.id));
    const to = ids.indexOf(String(over.id));
    if (from >= 0 && to >= 0) change((old) => reorder(old, listId, from, to));
  };
  return (
    <DndContext
      id={`list-${listId}`}
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={onDragEnd}
      accessibility={{
        announcements,
        screenReaderInstructions: {
          draggable: "Press Space to pick up, the arrow keys to move, Space to drop, and Escape to cancel.",
        },
      }}
    >
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        <ul className="plain sortable">{children}</ul>
      </SortableContext>
    </DndContext>
  );
}

interface SortableRowProps {
  row: Row;
  className: string;
  attributes?: Record<string, string>;
  children: (handle: ReactNode) => ReactNode;
}

export function SortableRow({ row, className, attributes, children }: SortableRowProps) {
  const { setNodeRef, setActivatorNodeRef, listeners, attributes: drag, transform, transition, isDragging } = useSortable({ id: row.id });
  const handle = (
    <button
      type="button"
      ref={setActivatorNodeRef}
      className="btn btn-icon grip"
      aria-label={`Reorder ${row.name}`}
      aria-describedby={drag["aria-describedby"]}
      {...listeners}
    >
      <GripIcon />
    </button>
  );
  return (
    <li
      ref={setNodeRef}
      className={isDragging ? `${className} dragging` : className}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      {...attributes}
    >
      {children(handle)}
    </li>
  );
}
