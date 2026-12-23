import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { createDocument, startImport } from "../api/calls";
import { api, unwrap, type Schema } from "../api/client";
import { go } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { DEFAULT_LAYOUT } from "../document/types";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { DocumentList } from "./DocumentList";

function ImportBox({ onFile, busy }: { onFile: (file: File) => void; busy: boolean }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <section
      className={over ? "drop drop-over" : "drop"}
      aria-labelledby="import-heading"
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        const file = event.dataTransfer.files[0];
        if (file && !busy) onFile(file);
      }}
    >
      <h2 id="import-heading">Import a resume you already have</h2>
      <p>Choose a PDF, a Word file (DOCX), JSON Resume or Markdown, or drop it here. You review everything before it is saved.</p>
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx,.json,.md,.markdown"
        hidden
        aria-label="Resume file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) onFile(file);
        }}
      />
      <button type="button" className="btn btn-primary" disabled={busy} onClick={() => input.current?.click()}>
        {busy ? "Reading the file" : "Choose a file"}
      </button>
    </section>
  );
}

export function StartScreen() {
  usePageTitle("Documents");
  const client = useQueryClient();
  const { busy, error, run } = useAction();
  const open = (work: Promise<{ id: string }>) =>
    run(async () => {
      const { id } = await work;
      await client.invalidateQueries();
      go(`/documents/${id}`);
    });
  const blank = (type: Schema["DocumentType"], title: string) =>
    createDocument({
      type,
      title,
      template_id: "classic",
      layout: { ...DEFAULT_LAYOUT, page_limit: type === "cv" ? null : 1 },
      sections: [],
    });
  return (
    <div className="page">
      <h1>Your documents</h1>
      {error && <ErrorNote error={error} />}
      <div className="start">
        <DocumentList />
        <div className="stack">
          <ImportBox
            busy={busy}
            onFile={(file) =>
              void run(async () => {
                const draft = await startImport(file);
                client.setQueryData(["import", draft.id], draft);
                go(`/import/${draft.id}`);
              })
            }
          />
          <section className="stack-small" aria-labelledby="other-heading">
            <h2 id="other-heading">Or start another way</h2>
            <div className="row">
              <button type="button" className="btn" disabled={busy} onClick={() => void open(unwrap(api.POST("/api/sample")))}>
                Try the sample
              </button>
              <button type="button" className="btn" disabled={busy} onClick={() => void open(blank("resume", "Untitled resume"))}>
                Start blank
              </button>
              <button type="button" className="btn" disabled={busy} onClick={() => void open(blank("cv", "Untitled CV"))}>
                Start a blank CV
              </button>
            </div>
            <p className="hint">The sample is a made-up person. A CV starts with no page limit.</p>
          </section>
        </div>
      </div>
    </div>
  );
}
