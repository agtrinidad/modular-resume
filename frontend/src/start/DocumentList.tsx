import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useDocuments } from "../api/calls";
import { api, unwrap, type Schema } from "../api/client";
import { useConfirm } from "../ui/Confirm";
import { CheckField } from "../ui/fields";
import { Empty, ErrorNote, Loading } from "../ui/States";
import { showDate } from "../ui/showDate";
import { useAction } from "../ui/useAction";

export const TYPES: Record<Schema["DocumentType"], string> = {
  resume: "Resume",
  cv: "CV",
  cover_letter: "Cover letter",
  linkedin: "LinkedIn text",
};

function DocumentRow({ doc, archived }: { doc: Schema["DocumentSummary"]; archived: boolean }) {
  const client = useQueryClient();
  const confirm = useConfirm();
  const { busy, error, run } = useAction();
  const params = { path: { document_id: doc.id } };
  const act = (work: () => Promise<unknown>) =>
    void run(async () => {
      await work();
      await client.invalidateQueries();
    });
  return (
    <li className="doc-row">
      <div>
        <h3>
          <a href={`#/documents/${doc.id}`}>{doc.title || "Untitled document"}</a>
        </h3>
        <p>
          {TYPES[doc.type]}, edited {showDate(doc.updated_at)}
        </p>
        <p>
          {doc.last_exported_at ? `Exported ${showDate(doc.last_exported_at)}` : "Not exported yet"}
          {doc.changed_since_export && <strong>. Changed since last export</strong>}
        </p>
      </div>
      <div className="row">
        <button
          type="button"
          className="btn"
          disabled={busy}
          aria-label={`Duplicate ${doc.title}`}
          onClick={() => act(() => unwrap(api.POST("/api/documents/{document_id}/duplicate", { params, body: { title: `${doc.title} (copy)` } })))}
        >
          Duplicate
        </button>
        <a className="btn" aria-label={`Compare ${doc.title}`} href={`#/compare/document-${doc.id}/none`}>
          Compare
        </a>
        <button
          type="button"
          className="btn"
          disabled={busy}
          aria-label={`${archived ? "Restore" : "Archive"} ${doc.title}`}
          onClick={() => act(() => unwrap(api.POST("/api/documents/{document_id}/archive", { params, body: { archived: !archived } })))}
        >
          {archived ? "Restore" : "Archive"}
        </button>
        <button
          type="button"
          className="btn"
          disabled={busy}
          aria-label={`Delete ${doc.title}`}
          onClick={async () => {
            const yes = await confirm({
              title: `Delete "${doc.title}"?`,
              body: <p>This permanently deletes the document and its saved exports. Your library items stay.</p>,
              confirm: "Delete document",
            });
            if (yes) act(() => unwrap(api.DELETE("/api/documents/{document_id}", { params })));
          }}
        >
          Delete
        </button>
      </div>
      {error && <ErrorNote error={error} />}
    </li>
  );
}

export function DocumentList() {
  const [showArchived, setShowArchived] = useState(false);
  const active = useDocuments(false);
  const all = useDocuments(true);
  if (active.isPending || all.isPending) return <Loading what="your documents" />;
  const failed = active.isError ? active : all.isError ? all : null;
  if (failed) return <ErrorNote error={failed.error} onRetry={() => void failed.refetch()} />;
  // Summaries do not say whether they are archived, so the two lists are compared.
  const activeIds = new Set(active.data?.map((d) => d.id));
  const archived = (all.data ?? []).filter((d) => !activeIds.has(d.id));
  const shown = [...(active.data ?? []), ...(showArchived ? archived : [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  return (
    <section className="stack" aria-label="Existing documents">
      {shown.length === 0 && (
        <Empty>
          <p>No documents yet. Import a resume, try the sample or start blank, and it will be listed here.</p>
        </Empty>
      )}
      <ul className="plain">
        {shown.map((doc) => (
          <DocumentRow key={doc.id} doc={doc} archived={!activeIds.has(doc.id)} />
        ))}
      </ul>
      {archived.length > 0 && (
        <CheckField label={`Show archived (${archived.length})`} checked={showArchived} onChange={setShowArchived} />
      )}
    </section>
  );
}
