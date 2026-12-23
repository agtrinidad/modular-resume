import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useLibrary } from "../api/calls";
import type { Schema } from "../api/client";
import { deleteDirection, saveDirection, type Direction } from "../api/tailoring";
import { contentLabel, sameValue } from "../document/content";
import { useConfirm } from "../ui/Confirm";
import { Dialog } from "../ui/Dialog";
import { ListField, SelectField, TextField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";

const BLANK = { name: "", summary_id: null, section_order: [], key_terms: [] };

export function DirectionDialog({ direction, onClose }: { direction?: Direction; onClose: () => void }) {
  const client = useQueryClient();
  const confirm = useConfirm();
  const library = useLibrary();
  const start: Required<Schema["DirectionInput"]> = direction
    ? {
        name: direction.name,
        summary_id: direction.summary_id ?? null,
        section_order: direction.section_order ?? [],
        key_terms: direction.key_terms ?? [],
      }
    : BLANK;
  const [form, setForm] = useState(start);
  const { busy, error, run } = useAction();
  const formId = useId();
  const set = (patch: Partial<typeof form>) => setForm((old) => ({ ...old, ...patch }));
  const texts = (library.data ?? []).filter((i) => i.content.kind === "text" && (!i.archived || i.id === form.summary_id));
  const finish = async (work: () => Promise<unknown>) => {
    const done = await run(async () => {
      await work();
      await client.invalidateQueries();
    });
    if (done) onClose();
  };
  const close = async () => {
    const lose = { title: "Close without saving?", body: <p>Your changes to this direction will be lost.</p>, confirm: "Close without saving", cancel: "Keep editing" };
    if (sameValue(form, start) || (await confirm(lose))) onClose();
  };
  const remove = async (old: Direction) => {
    const yes = await confirm({
      title: `Delete "${old.name}"?`,
      body: <p>Your applications, documents and library stay as they are.</p>,
      confirm: "Delete direction",
    });
    if (yes) await finish(() => deleteDirection(old.id));
  };
  return (
    <Dialog
      title={direction ? "Edit direction" : "New direction"}
      onClose={() => void close()}
      actions={
        <>
          {direction && (
            <button type="button" className="btn" disabled={busy} onClick={() => void remove(direction)}>
              Delete direction
            </button>
          )}
          <button type="button" className="btn" onClick={() => void close()}>
            Cancel
          </button>
          <button type="submit" form={formId} className="btn btn-primary" disabled={busy || !form.name.trim()}>
            Save direction
          </button>
        </>
      }
    >
      <form
        id={formId}
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void finish(() => saveDirection({ ...form, name: form.name.trim() }, direction));
        }}
      >
        <TextField label="Name" hint="The kind of work, such as Data analyst, public sector" value={form.name} onChange={(name) => set({ name })} />
        {texts.length > 0 && (
          <SelectField
            label="Summary to use"
            value={form.summary_id ?? ""}
            options={[["", "Keep the document's own"], ...texts.map((i) => [i.id, contentLabel(i.content).slice(0, 90)] as const)]}
            onChange={(id) => set({ summary_id: id || null })}
          />
        )}
        <ListField
          label="Sections that come first"
          hint="One section title per line, in order. Other sections follow as they are."
          as="lines"
          value={form.section_order}
          onChange={(section_order) => set({ section_order })}
        />
        <ListField
          label="Key terms, separated by commas"
          hint="Looked for in every application with this direction, along with the terms of the posting"
          as="commas"
          value={form.key_terms}
          onChange={(key_terms) => set({ key_terms })}
        />
        <p className="hint">To prefer a wording for this direction, open the bullet in your Library and give it another wording.</p>
        {error && <ErrorNote error={error} />}
      </form>
    </Dialog>
  );
}
