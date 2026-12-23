import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, unwrap, type Schema } from "../api/client";
import { newId } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { CheckField, TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { ApplyFormatDialog } from "./ApplyFormatDialog";
import { useEditor } from "./EditorContext";

export function usePresets() {
  return useQuery({ queryKey: ["presets"], queryFn: () => unwrap(api.GET("/api/presets")) });
}

export function PresetControls() {
  const { draft, change, say } = useEditor();
  const presets = usePresets();
  const client = useQueryClient();
  const confirm = useConfirm();
  const [name, setName] = useState("");
  const [required, setRequired] = useState(false);
  const [applying, setApplying] = useState<Schema["FormatPreset"] | null>(null);
  // A format deleted since then counts as none.
  const comparing = presets.data?.find((p) => p.id === draft.preset_id);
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
            description: "", built_in: false, checks: [],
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
      <h2 id="formats-heading">Formats</h2>
      {presets.isPending && <Loading what="formats" />}
      {presets.isError && <ErrorNote error={presets.error} onRetry={() => void presets.refetch()} />}
      {comparing && (
        <div className="stack-small">
          <p>Checks compare this document with {comparing.name}.</p>
          <button
            type="button"
            className="btn"
            onClick={() => {
              change((old) => ({ ...old, preset_id: null }));
              say(`Stopped comparing with ${comparing.name}. The layout stays as it is.`);
            }}
          >
            Stop comparing
          </button>
        </div>
      )}
      <ul className="plain">
        {presets.data?.map((preset) => (
          <li key={preset.id} className="pick-row">
            <div>
              <p className="preset-name">{preset.name}</p>
              {preset.built_in && <p className="hint">Comes with the app. {preset.description}</p>}
            </div>
            <div className="row">
              <button
                type="button"
                className="btn"
                aria-label={`Apply format ${preset.name}`}
                onClick={() => setApplying(preset)}
              >
                Apply
              </button>
              {!preset.built_in && (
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
                      if (draft.preset_id === preset.id) change((old) => ({ ...old, preset_id: null }));
                      await client.invalidateQueries({ queryKey: ["presets"] });
                    });
                  }}
                >
                  Delete
                </button>
              )}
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
        <h3>Save this layout as a format</h3>
        <TextField label="Name for this format" value={name} onChange={setName} />
        <CheckField label="Checks should expect the sections shown in this document" checked={required} onChange={setRequired} />
        <div className="row">
          <button type="submit" className="btn" disabled={busy || !name.trim()}>
            Save this format
          </button>
        </div>
      </form>
      {error && <ErrorNote error={error} />}
      {applying && <ApplyFormatDialog preset={applying} onClose={() => setApplying(null)} />}
    </section>
  );
}
