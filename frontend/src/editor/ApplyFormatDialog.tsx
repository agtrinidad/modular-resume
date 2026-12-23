import { useState } from "react";
import type { Schema } from "../api/client";
import type { Layout } from "../document/types";
import { Dialog } from "../ui/Dialog";
import { CheckField } from "../ui/fields";
import { useEditor } from "./EditorContext";
import { layoutChanges } from "./layout-words";

/** Shows what a format would change, so a chosen margin is never replaced without a look. */
export function ApplyFormatDialog({ preset, onClose }: { preset: Schema["FormatPreset"]; onClose: () => void }) {
  const { draft, change, say } = useEditor();
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set());
  const rows: { key: string; text: string }[] = layoutChanges(draft.layout, preset.layout ?? draft.layout);
  if (preset.template_id !== draft.template_id) {
    rows.push({ key: "template_id", text: `Template: ${preset.template_id} (now ${draft.template_id})` });
  }
  const chosen = rows.filter((row) => !left.has(row.key)).map((row) => row.key);
  const order = preset.section_order ?? [];
  const toggle = (key: string, on: boolean) =>
    setLeft((old) => {
      const next = new Set(old);
      if (on) next.delete(key);
      else next.add(key);
      return next;
    });
  const apply = () => {
    const settings = Object.entries(preset.layout ?? {}).filter(([key]) => chosen.includes(key));
    change((old) => ({
      ...old,
      layout: { ...old.layout, ...(Object.fromEntries(settings) as Partial<Layout>) },
      template_id: chosen.includes("template_id") ? preset.template_id : old.template_id,
      preset_id: preset.id ?? null,
    }));
    say(
      chosen.length === 0
        ? `Checks now compare with ${preset.name}. The layout was not changed.`
        : `Applied format ${preset.name}. Checks now compare with it.`,
    );
    onClose();
  };
  return (
    <Dialog
      title={`Use the format ${preset.name}?`}
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={apply}>
            {chosen.length === 0 ? "Compare without changes" : chosen.length === 1 ? "Apply 1 change" : `Apply ${chosen.length} changes`}
          </button>
        </>
      }
    >
      {rows.length === 0 ? (
        <p>This document already has the layout of this format.</p>
      ) : (
        <fieldset>
          <legend>What to change</legend>
          {rows.map(({ key, text }) => (
            <div key={key}>
              <CheckField label={text} checked={!left.has(key)} onChange={(on) => toggle(key, on)} />
            </div>
          ))}
        </fieldset>
      )}
      <p>
        The checks will compare this document with the format. Your sections stay in the order they have
        {order.length > 0 && `. The format expects ${order.join(", ")}`}.
      </p>
    </Dialog>
  );
}
