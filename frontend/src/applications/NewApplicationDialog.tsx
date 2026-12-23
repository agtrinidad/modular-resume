import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useDocuments } from "../api/calls";
import { applicationInput, startApplication } from "../api/tailoring";
import { go } from "../app/router";
import { Dialog } from "../ui/Dialog";
import { SelectField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { ApplicationFields } from "./ApplicationFields";

/** Copies a document for one job. Opened from a document, that one is already chosen. */
export function NewApplicationDialog({ baseId, onClose }: { baseId?: string; onClose: () => void }) {
  const client = useQueryClient();
  const documents = useDocuments(false);
  const [form, setForm] = useState(applicationInput());
  const [picked, setPicked] = useState<string | undefined>(baseId);
  const { busy, error, run } = useAction();
  const formId = useId();
  const newest = [...(documents.data ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const chosen = picked ?? newest.find((d) => !d.application_id)?.id ?? newest[0]?.id ?? "";
  const save = () =>
    run(async () => {
      const { application, document_id } = await startApplication({ ...form, company: form.company.trim() }, chosen || null);
      await client.invalidateQueries();
      onClose();
      go(document_id ? `/documents/${document_id}` : `/applications/${application.id}`);
    });
  return (
    <Dialog
      title="New application"
      wide
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" form={formId} className="btn btn-primary" disabled={busy || documents.isPending || !form.company.trim()}>
            {chosen ? "Create and open the copy" : "Create application"}
          </button>
        </>
      }
    >
      <form
        id={formId}
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        {documents.isPending && <Loading what="your documents" />}
        {documents.isError && <ErrorNote error={documents.error} onRetry={() => void documents.refetch()} />}
        {newest.length > 0 && (
          <SelectField
            label="Start from a copy of"
            value={chosen}
            options={[...newest.map((d) => [d.id, d.title || "Untitled document"] as const), ["", "No document yet"] as const]}
            onChange={setPicked}
          />
        )}
        <ApplicationFields value={form} onChange={setForm} />
        {error && <ErrorNote error={error} />}
      </form>
    </Dialog>
  );
}
