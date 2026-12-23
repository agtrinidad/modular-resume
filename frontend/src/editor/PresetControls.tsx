import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, unwrap } from "../api/client";
import { newId } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { CheckField, TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";

export function usePresets() {
  return useQuery({ queryKey: ["presets"], queryFn: () => unwrap(api.GET("/api/presets")) });
}

export function PresetControls({ presetId, onPreset }: { presetId: string | null; onPreset: (id: string | null) => void }) {
  const { draft, change, say } = useEditor();
  const presets = usePresets();
  const client = useQueryClient();
  const confirm = useConfirm();
  const [name, setName] = useState("");
  const [required, setRequired] = useState(false);
  const { busy, error, run } = useAction();
  const save = async () => {
    const id = newId();
    const titles = draft.sections.filter((s) => s.visible).map((s) => s.title);
    const done = await run(async () => {
      await unwrap(
        api.PUT("/api/presets/{preset_id}", {
          params: { path: { preset_id: id } },
          body: {
            id, name: name.trim(), template_id: draft.template_id, layout: draft.layout,
            section_order: titles, required_sections: required ? titles : [],
          },
        }),
      );
      await client.invalidateQueries({ queryKey: ["presets"] });
    });
    if (done) {
      say(`Saved format ${name.trim()}`);
      setName("");
    }
  };
  return (
    <section className="stack-small" aria-labelledby="formats-heading" data-local>
      <h2 id="formats-heading">Saved formats</h2>
      {presets.isPending && <Loading what="saved formats" />}
      {presets.isError && <ErrorNote error={presets.error} onRetry={() => void presets.refetch()} />}
      {presets.data?.length === 0 && <p>Save this layout under a name to use it in other documents.</p>}
      <ul className="plain">
        {presets.data?.map((preset) => (
          <li key={preset.id} className="pick-row">
            <p>{preset.name}</p>
            <div className="row">
              <button
                type="button"
                className="btn"
                aria-label={`Apply format ${preset.name}`}
                onClick={() => {
                  change((old) => ({ ...old, layout: preset.layout ?? old.layout, template_id: preset.template_id }));
                  onPreset(preset.id ?? null);
                  say(`Applied format ${preset.name}. Checks now compare with it.`);
                }}
              >
                Apply
              </button>
              <button
                type="button"
                className="btn"
                aria-label={`Delete format ${preset.name}`}
                onClick={async () => {
                  const yes = await confirm({
                    title: `Delete format "${preset.name}"?`,
                    body: <p>Documents that used it keep their layout.</p>,
                    confirm: "Delete format",
                  });
                  if (!yes) return;
                  await run(async () => {
                    await unwrap(api.DELETE("/api/presets/{preset_id}", { params: { path: { preset_id: preset.id ?? "" } } }));
                    if (presetId === preset.id) onPreset(null);
                    await client.invalidateQueries({ queryKey: ["presets"] });
                  });
                }}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
      <form
        className="stack-small"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) void save();
        }}
      >
        <TextField label="Name for this format" value={name} onChange={setName} />
        <CheckField label="Checks should expect the sections shown in this document" checked={required} onChange={setRequired} />
        <div className="row">
          <button type="submit" className="btn" disabled={busy || !name.trim()}>
            Save this format
          </button>
        </div>
      </form>
      {error && <ErrorNote error={error} />}
    </section>
  );
}
