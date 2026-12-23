import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Schema } from "../api/client";
import { createVersion, deleteVersion, restoreVersion, useVersions } from "../api/tailoring";
import type { SaveQueue } from "../document/save-queue";
import type { Draft } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { Dialog } from "../ui/Dialog";
import { TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { showDate } from "../ui/showDate";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";

type Version = Schema["DocumentVersion"];
const NOT_SAVED = "Your latest changes could not be saved. Close this and see the message at the top.";

interface Props {
  queue: SaveQueue<Draft>;
  save: () => Promise<boolean>;
  onReload: (note?: string) => Promise<unknown>;
  onClose: () => void;
}

export function VersionsDialog({ queue, save, onReload, onClose }: Props) {
  const { documentId } = useEditor();
  const client = useQueryClient();
  const confirm = useConfirm();
  const versions = useVersions(documentId);
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const { busy, error, run } = useAction();
  const refresh = () => client.invalidateQueries({ queryKey: ["versions", documentId] });
  const keep = () =>
    run(async () => {
      setMessage("");
      if (!(await save())) throw new Error(NOT_SAVED);
      const made = await createVersion(documentId, name.trim());
      await refresh();
      setName("");
      setMessage(`Saved as ${made.name}`);
    });
  const goBack = async (version: Version) => {
    const yes = await confirm({
      title: `Go back to "${version.name}"?`,
      body: (
        <>
          <p>This document returns to how it was on {showDate(version.created_at)}. What it says now is saved as a version first.</p>
          <p>Your library is not changed back. Text that differs from it, including job titles and dates, is marked Edited here. An employer printed beside a separate bullet follows your library.</p>
        </>
      ),
      confirm: "Go back to this version",
    });
    if (!yes) return;
    await run(async () => {
      if (!(await save())) throw new Error(NOT_SAVED);
      const done = await queue.exclusive(async (current) => (await restoreVersion(version.id, current)).version);
      if (!done) throw new Error(NOT_SAVED);
      // Deleted items may be back in the library, and the document needs them to load.
      await client.invalidateQueries({ queryKey: ["library"] });
      await onReload(`Went back to ${version.name}. What you had is under Versions as Before going back to ${version.name}.`);
    });
  };
  const remove = async (version: Version) => {
    const yes = await confirm({
      title: `Delete "${version.name}"?`,
      body: <p>This permanently deletes the saved version. The document stays as it is.</p>,
      confirm: "Delete version",
    });
    if (!yes) return;
    await run(async () => {
      await deleteVersion(version.id);
      await refresh();
    });
  };
  return (
    <Dialog title="Versions" onClose={onClose}>
      <form
        className="stack-small"
        onSubmit={(event) => {
          event.preventDefault();
          void keep();
        }}
      >
        <TextField label="Name for this version" hint="Such as Before shortening, or Sent to Moss Agency" value={name} onChange={setName} />
        <button type="submit" className="btn btn-primary" disabled={busy || !name.trim()}>
          Save this version
        </button>
      </form>
      <p role="status">{message}</p>
      {error && <ErrorNote error={error} />}
      {versions.isPending && <Loading what="versions" />}
      {versions.isError && <ErrorNote error={versions.error} onRetry={() => void versions.refetch()} />}
      {versions.data?.length === 0 && <p>No versions yet. Save one before a big change, and you can compare with it or go back.</p>}
      <ul className="plain">
        {versions.data?.map((version) => (
          <li key={version.id} className="snapshot">
            <p>
              <strong>{version.name}</strong>
            </p>
            <p>{showDate(version.created_at)}</p>
            <div className="row">
              <a className="btn" aria-label={`Compare with now: ${version.name}`} href={`#/compare/version-${documentId}-${version.id}/document-${documentId}`}>
                Compare with now
              </a>
              <button type="button" className="btn" disabled={busy} aria-label={`Go back to this: ${version.name}`} onClick={() => void goBack(version)}>
                Go back to this
              </button>
              <button type="button" className="btn" disabled={busy} aria-label={`Delete ${version.name}`} onClick={() => void remove(version)}>
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
