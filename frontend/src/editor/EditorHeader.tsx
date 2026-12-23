import { useContext, useState } from "react";
import { NewApplicationDialog } from "../applications/NewApplicationDialog";
import type { SaveState } from "../document/save-queue";
import { TextField } from "../ui/fields";
import { AlertIcon } from "../ui/Icons";
import { AppAway } from "../ui/States";
import { CopyForAiDialog } from "./CopyForAiDialog";
import { useEditor } from "./EditorContext";
import { ExportDialog } from "./ExportDialog";
import { ReviewDialog } from "./ReviewDialog";
import type { useDocumentState } from "./useDocumentState";
import { VersionsDialog } from "./VersionsDialog";

const STATUS: Record<SaveState["status"], string> = {
  saved: "Saved",
  waiting: "Unsaved changes",
  saving: "Saving",
  failed: "Not saved",
  conflict: "Not saved: changed in another window",
};

/** Only outcomes are announced; "Unsaved changes" after every pause would be noise. */
function SaveStatus({ status }: { status: SaveState["status"] }) {
  const settled = status === "saved" || status === "failed" || status === "conflict";
  const [announced, setAnnounced] = useState(STATUS.saved);
  if (settled && announced !== STATUS[status]) setAnnounced(STATUS[status]);
  return (
    <>
      <span className="save-status" aria-hidden="true" data-testid="save-status">
        {status !== "saved" && settled && <AlertIcon />} {STATUS[status]}
      </span>
      <span className="visually-hidden" aria-live="polite">
        {announced}
      </span>
    </>
  );
}

interface Props {
  state: ReturnType<typeof useDocumentState>;
  /** Typing that waits for its group of fields to be left. */
  holding: boolean;
  /** Applies that typing and saves. True when nothing is left unsaved. */
  save: () => Promise<boolean>;
  message: string;
  onReload: (note?: string) => Promise<unknown>;
  onKeepMine: () => Promise<void>;
}

export function EditorHeader({ state, holding, save, message, onReload, onKeepMine }: Props) {
  const { documentId, draft, change } = useEditor();
  const { saveState, queue, canUndo, canRedo, undo, redo } = state;
  const [dialog, setDialog] = useState<"export" | "copy" | "paste" | "versions" | "apply" | null>(null);
  const [busy, setBusy] = useState(false);
  const away = useContext(AppAway);
  const settle = async (work: () => Promise<unknown>) => {
    setBusy(true);
    await work();
    setBusy(false);
  };
  return (
    <div className="editor-header">
      <h1 className="visually-hidden">{draft.title || "Untitled document"}</h1>
      <div className="editor-bar">
        <div data-live className="title-field">
          <TextField
            label="Document name (only you see this)"
            value={draft.title}
            onChange={(title) => change((old) => ({ ...old, title }), "title")}
          />
        </div>
        <div className="row">
          <SaveStatus status={holding && saveState.status === "saved" ? "waiting" : saveState.status} />
          <button type="button" className="btn" disabled={!canUndo} onClick={undo}>
            Undo
          </button>
          <button type="button" className="btn" disabled={!canRedo} onClick={redo}>
            Redo
          </button>
          <button type="button" className="btn" onClick={() => setDialog("copy")}>
            Copy for AI
          </button>
          <button type="button" className="btn" onClick={() => setDialog("versions")}>
            Versions
          </button>
          {!draft.application_id && (
            <button type="button" className="btn" onClick={() => setDialog("apply")}>
              Use for an application
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={() => setDialog("export")}>
            Export
          </button>
        </div>
      </div>
      {/* The notice about the stopped app says this already, and saving resumes by itself. */}
      {saveState.status === "failed" && !away && (
        <div role="alert" className="notice">
          <AlertIcon />
          <p>Your changes are not saved: {saveState.message}</p>
          <button type="button" className="btn" onClick={() => void queue.flush()}>
            Try again
          </button>
        </div>
      )}
      {saveState.status === "conflict" && (
        <div role="alert" className="notice">
          <AlertIcon />
          <p>
            This document was saved somewhere else since you opened it, perhaps in another window. Reload to see that version and lose
            your changes since the last save, or keep yours and replace it.
          </p>
          <button type="button" className="btn" disabled={busy} onClick={() => void settle(() => onReload())}>
            Reload the other version
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => void settle(onKeepMine)}>
            Keep mine
          </button>
        </div>
      )}
      <p className="editor-message" role="status">
        {message}
      </p>
      {dialog === "export" && <ExportDialog flush={save} onClose={() => setDialog(null)} />}
      {dialog === "paste" && <ReviewDialog onClose={() => setDialog(null)} />}
      {dialog === "versions" && <VersionsDialog queue={queue} save={save} onReload={onReload} onClose={() => setDialog(null)} />}
      {dialog === "apply" && <NewApplicationDialog baseId={documentId} open={draft} save={save} onClose={() => setDialog(null)} />}
      {dialog === "copy" && <CopyForAiDialog onPaste={() => setDialog("paste")} onClose={() => setDialog(null)} />}
    </div>
  );
}
