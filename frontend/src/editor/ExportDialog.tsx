import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { downloadSnapshot } from "../api/calls";
import { api, unwrap, type Schema } from "../api/client";
import { useApplication } from "../api/tailoring";
import { Dialog } from "../ui/Dialog";
import { TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { showDate } from "../ui/showDate";
import { useAction } from "../ui/useAction";
import { useEditor } from "./EditorContext";
import { ScoreField } from "./ScoreField";

const FORMATS = [
  ["pdf", "PDF", "For applications and printing"],
  ["markdown", "Markdown", "Clean text with headings"],
  ["text", "Plain text", "For pasting into web forms"],
  ["json", "JSON", "For other programs"],
] as const;
type Format = (typeof FORMATS)[number][0];
const formatName = (format: Schema["ExportFormat"]) => FORMATS.find(([key]) => key === format)?.[1] ?? format.toUpperCase();

function SnapshotRow({ snapshot }: { snapshot: Schema["SnapshotInfo"] }) {
  const [result, setResult] = useState<Schema["VerifyResult"] | null>(null);
  const { busy, error, run } = useAction();
  const verify = () =>
    run(async () =>
      setResult(
        await unwrap(api.POST("/api/snapshots/{snapshot_id}/verify", { params: { path: { snapshot_id: snapshot.id } } })),
      ),
    );
  return (
    <li className="snapshot">
      <p>
        <strong>{snapshot.label || snapshot.filename}</strong>
      </p>
      <p>
        {formatName(snapshot.format)}, {showDate(snapshot.created_at)}
        {snapshot.label && `, ${snapshot.filename}`}
      </p>
      <div className="row">
        <button type="button" className="btn" disabled={busy} aria-label={`Download ${snapshot.filename}`} onClick={() => void run(() => downloadSnapshot(snapshot))}>
          Download
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => void verify()}>
          Check it still reproduces
        </button>
      </div>
      <ScoreField snapshot={snapshot} />
      <p role="status">{result?.message}</p>
      {error && <ErrorNote error={error} />}
    </li>
  );
}

export function ExportDialog({ flush, onClose }: { flush: () => Promise<boolean>; onClose: () => void }) {
  const { documentId, draft } = useEditor();
  const application = useApplication(draft.application_id);
  const client = useQueryClient();
  const [format, setFormat] = useState<Format>("pdf");
  const [typed, setCompany] = useState<string | null>(null);
  const company = typed ?? application.data?.company ?? "";
  const [label, setLabel] = useState("");
  const [done, setDone] = useState("");
  const { busy, error, run } = useAction();
  const params = { path: { document_id: documentId } };
  const snapshots = useQuery({
    queryKey: ["snapshots", documentId],
    queryFn: () => unwrap(api.GET("/api/documents/{document_id}/snapshots", { params })),
  });
  const save = () =>
    run(async () => {
      setDone("");
      if (!(await flush())) throw new Error("Your latest changes could not be saved, so nothing was exported. Close this and see the message at the top.");
      const snapshot = await unwrap(
        api.POST("/api/documents/{document_id}/export", { params, body: { format, label: label.trim(), company: company.trim() } }),
      );
      await client.invalidateQueries({ queryKey: ["snapshots", documentId] });
      void client.invalidateQueries({ queryKey: ["documents"] });
      await downloadSnapshot(snapshot);
      setDone(`Downloaded ${snapshot.filename}`);
    });
  return (
    <Dialog title="Export" onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <fieldset className="stack-small">
          <legend>Format</legend>
          {FORMATS.map(([value, name, use]) => (
            <label className="check" key={value}>
              <input type="radio" name="format" checked={format === value} onChange={() => setFormat(value)} />
              <span>
                {name}: {use}
              </span>
            </label>
          ))}
        </fieldset>
        <TextField label="Company (optional)" hint="Added to the file name, which starts with your name" value={company} onChange={setCompany} />
        <TextField label="Label (optional)" hint="Helps you find this export later. Only you see it." value={label} onChange={setLabel} />
        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Exporting" : `Export ${formatName(format)}`}
          </button>
        </div>
        <p role="status">{done}</p>
        {error && <ErrorNote error={error} />}
      </form>
      <section aria-labelledby="exports-heading" className="stack-small">
        <h3 id="exports-heading">Earlier exports</h3>
        {snapshots.isPending && <Loading what="earlier exports" />}
        {snapshots.isError && <ErrorNote error={snapshots.error} onRetry={() => void snapshots.refetch()} />}
        {snapshots.data?.length === 0 && <p>Each export is kept here exactly as you sent it.</p>}
        <ul className="plain">
          {[...(snapshots.data ?? [])]
            .sort((a, b) => b.created_at.localeCompare(a.created_at))
            .map((snapshot) => (
              <SnapshotRow key={snapshot.id} snapshot={snapshot} />
            ))}
        </ul>
      </section>
    </Dialog>
  );
}
