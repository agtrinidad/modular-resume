import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, unwrap } from "../api/client";
import { go, setLeaveGuard } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { useConfirm } from "../ui/Confirm";
import { ProfileFields } from "../ui/ContentFields";
import { TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { changeSection, countDraft, withoutBlanks, type ImportDraft } from "./draft";
import { ImportSectionFields } from "./ImportSectionFields";
import { SourceBeside } from "./SourceBeside";
import { UnassignedLines } from "./UnassignedLines";

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function summary(draft: ImportDraft): string {
  const found = countDraft(draft);
  const parts = [count(found.sections, "section"), count(found.entries, "entry", "entries"), count(found.bullets, "bullet")];
  return `Found ${parts.join(", ")}.`;
}

function ImportReview({ initial }: { initial: ImportDraft }) {
  const [draft, setDraft] = useState(initial);
  const [leftOut, setLeftOut] = useState<number[]>([]);
  const [title, setTitle] = useState(initial.filename.replace(/\.[^.]+$/, "") || "Imported resume");
  const client = useQueryClient();
  const confirm = useConfirm();
  const { busy, error, run } = useAction();
  const finished = useRef(false);
  const edited = draft !== initial || leftOut.length > 0;
  const { uncertain, unassigned } = countDraft(draft);
  const undecided = unassigned - leftOut.length;
  const params = { path: { import_id: initial.id ?? "" } };

  useEffect(() => {
    if (!edited) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    globalThis.addEventListener("beforeunload", warn);
    setLeaveGuard(async () =>
      finished.current ||
      confirm({
        title: "Leave this import?",
        body: <p>Your changes on this screen are not saved yet and will be lost.</p>,
        confirm: "Leave and lose changes",
        cancel: "Stay here",
      }),
    );
    return () => {
      globalThis.removeEventListener("beforeunload", warn);
      setLeaveGuard(null);
    };
  }, [edited, confirm]);

  const leave = (work: () => Promise<string>) =>
    void run(async () => {
      const path = await work();
      finished.current = true;
      await client.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "import" });
      go(path);
    });
  const commit = async () => {
    const document = await unwrap(api.POST("/api/imports/{import_id}/commit", { params, body: { draft: withoutBlanks(draft), title: title.trim() } }));
    return `/documents/${document.id}`;
  };
  const discard = async () => {
    await unwrap(api.DELETE("/api/imports/{import_id}", { params }));
    return "/";
  };

  return (
    <div className="page">
      <h1>Review the import</h1>
      <div className="confirm-bar">
        <div>
          <p>
            <strong>{summary(draft)}</strong> Nothing is saved to your library yet.
          </p>
          <p>
            {uncertain > 0 && `${count(uncertain, "field")} marked "Check this". `}
            {undecided > 0
              ? `${count(undecided, "line")} not placed. Lines you do not place are left out.`
              : "Every line is placed or left out."}
          </p>
        </div>
        <TextField label="Document name (only you see this)" value={title} onChange={setTitle} />
        <div className="row">
          <button type="button" className="btn btn-primary" disabled={busy || !title.trim()} onClick={() => leave(commit)}>
            {busy ? "Saving" : "Save to library and open"}
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => leave(discard)}>
            Discard this import
          </button>
        </div>
        {error && <ErrorNote error={error} />}
      </div>
      {(draft.warnings ?? []).length > 0 && (
        <div className="notice">
          <ul>
            {draft.warnings?.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        </div>
      )}
      <UnassignedLines draft={draft} leftOut={leftOut} onLeftOut={setLeftOut} onChange={setDraft} />
      <section aria-labelledby="import-contact">
        <h2 id="import-contact">Contact details</h2>
        <SourceBeside source={draft.source} lines={draft.profile_source_lines ?? []}>
          <ProfileFields
            content={draft.profile}
            uncertain={draft.uncertain_profile_fields}
            onChange={(profile) => setDraft({ ...draft, profile })}
          />
        </SourceBeside>
      </section>
      {(draft.sections ?? []).map((section, index) => (
        <ImportSectionFields
          key={index}
          section={section}
          source={draft.source}
          onChange={(change) => setDraft((old) => changeSection(old, index, change))}
          onRemove={() => setDraft((old) => ({ ...old, sections: (old.sections ?? []).filter((_, i) => i !== index) }))}
        />
      ))}
    </div>
  );
}

export function ImportScreen({ importId }: { importId: string }) {
  usePageTitle("Review the import");
  const found = useQuery({
    queryKey: ["import", importId],
    queryFn: () => unwrap(api.GET("/api/imports/{import_id}", { params: { path: { import_id: importId } } })),
    staleTime: Infinity,
  });
  if (found.isPending) return <Loading what="the import" />;
  if (found.isError) {
    return (
      <div className="page">
        <h1>Review the import</h1>
        <ErrorNote error={found.error} onRetry={() => void found.refetch()}>
          <a href="#/">Go to your documents</a>
        </ErrorNote>
      </div>
    );
  }
  return <ImportReview initial={found.data} />;
}
