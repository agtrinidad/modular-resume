import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useDocuments } from "../api/calls";
import { applicationInput, startApplication } from "../api/tailoring";
import { go } from "../app/router";
import { sameValue } from "../document/content";
import type { Draft } from "../document/types";
import { loseText, useConfirm } from "../ui/Confirm";
import { Dialog } from "../ui/Dialog";
import { SelectField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { ApplicationFields } from "./ApplicationFields";
import { DirectionFit } from "./DirectionFit";
import { HiddenInCopy } from "./HiddenInCopy";

interface Props {
  baseId?: string;
  /** That document as it is on screen. */
  open?: Draft;
  /** Saves the open document first, so the copy has its latest text. */
  save?: () => Promise<boolean>;
  onClose: () => void;
}

/** Copies a document for one job. Opened from a document, that one is already chosen. */
export function NewApplicationDialog({ baseId, open, save: saveBase, onClose }: Props) {
  const client = useQueryClient();
  const documents = useDocuments(false);
  const [form, setForm] = useState(applicationInput());
  const [picked, setPicked] = useState<string | undefined>(baseId);
  const confirm = useConfirm();
  const { busy, error, run } = useAction();
  const close = async () => {
    if (sameValue(form, applicationInput()) || (await confirm(loseText("What you entered for this application")))) onClose();
  };
  const formId = useId();
  const newest = [...(documents.data ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const chosen = picked ?? newest.find((d) => !d.application_id)?.id ?? newest[0]?.id ?? "";
  const save = () =>
    run(async () => {
      if (saveBase && !(await saveBase())) {
        throw new Error("This document has changes that could not be saved, so nothing was copied. Close this and see the message at the top.");
      }
      const { application, document_id } = await startApplication({ ...form, company: form.company.trim() }, chosen || null);
      // Not everything: reloading the open document would restart its editor.
      for (const key of ["applications", "documents", "library"]) await client.invalidateQueries({ queryKey: [key] });
      onClose();
      go(document_id ? `/documents/${document_id}` : `/applications/${application.id}`);
    });
  return (
    <Dialog
      title="New application"
      wide
      onClose={() => void close()}
      actions={
        <>
          <button type="button" className="btn" onClick={() => void close()}>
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
        <HiddenInCopy documentId={chosen} open={chosen === baseId ? open : undefined} />
        <ApplicationFields value={form} onChange={setForm} />
        <DirectionFit directionId={form.direction_id} documentId={chosen} />
        {error && <ErrorNote error={error} />}
      </form>
    </Dialog>
  );
}
