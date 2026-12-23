import type { FieldTarget } from "./EditorContext";

const FOCUSABLE = "textarea, input, select, button";

/** Moves focus to the field a check or a click is about, or to the closest thing that contains it. */
export function focusField({ item_id, section_id, field }: FieldTarget) {
  const box =
    (item_id && document.querySelector<HTMLElement>(`[data-item="${CSS.escape(item_id)}"]`)) ||
    (section_id && document.querySelector<HTMLElement>(`[data-section="${CSS.escape(section_id)}"]`)) ||
    null;
  if (!box) return;
  const details = box.querySelector<HTMLDetailsElement>(":scope > details.entry-fields");
  if (details && field && field !== "bullets") details.open = true;
  // A section contains its entries' fields too, so its own are looked up by its action group.
  const own = item_id ? "" : `#actions-${CSS.escape(section_id ?? "")} `;
  // Without a named field, the first one is still better than the drag handle before it.
  const any = item_id && !field ? "[data-field]" : null;
  const selector = field ? `${own}[data-field="${CSS.escape(field)}"]` : any;
  const wanted = selector ? box.querySelector<HTMLElement>(selector) : null;
  // A section's title field is often closed, and its first control is the drag handle.
  const heading = !wanted && !item_id ? box.querySelector<HTMLElement>("h2 button") : null;
  const control = heading ?? (wanted?.matches(FOCUSABLE) ? wanted : (wanted ?? box).querySelector<HTMLElement>(FOCUSABLE));
  const more = control?.closest("details");
  if (more) more.open = true;
  control?.scrollIntoView({ block: "center" });
  control?.focus({ preventScroll: true });
}
