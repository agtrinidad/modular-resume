import type { Schema } from "../api/client";

const FOCUSABLE = "textarea, input, select, button";

/** Moves focus to the field a check is about, or to the closest thing that contains it. */
export function focusField({ item_id, section_id, field }: Schema["Finding"]) {
  const box =
    (item_id && document.querySelector<HTMLElement>(`[data-item="${CSS.escape(item_id)}"]`)) ||
    (section_id && document.querySelector<HTMLElement>(`[data-section="${CSS.escape(section_id)}"]`)) ||
    null;
  if (!box) return;
  const details = box.querySelector<HTMLDetailsElement>(":scope > details.entry-fields");
  if (details && field && field !== "bullets") details.open = true;
  const wanted = field ? box.querySelector<HTMLElement>(`[data-field="${CSS.escape(field)}"]`) : null;
  const control = wanted?.matches(FOCUSABLE) ? wanted : (wanted ?? box).querySelector<HTMLElement>(FOCUSABLE);
  const more = control?.closest("details");
  if (more) more.open = true;
  control?.scrollIntoView({ block: "center" });
  control?.focus({ preventScroll: true });
}
