import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import type { Schema } from "../api/client";
import { jobTerms, saveApplication, useApplication, type Application } from "../api/tailoring";
import { applicationName } from "../applications/words";
import { TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";
import { useEditor } from "./EditorContext";
import { TermDialog } from "./TermDialog";

type JobTerm = Schema["JobTerm"];
const TERMS_DELAY_MS = 700;

const MATCHES: Record<Schema["TermPlace"]["match"], string> = {
  exact: "",
  inflected: "another form",
  alias: "another name",
};

function origin(term: JobTerm): string {
  if (term.source === "added") return "Added by you";
  if (term.source === "direction") return "From your direction";
  return term.mentions > 1 ? `In the posting ${term.mentions} times` : "";
}

function FoundTerm({ term }: { term: JobTerm }) {
  const { goTo } = useEditor();
  return (
    <li className="finding">
      <p>
        <strong>{term.term}</strong>
      </p>
      <ul className="plain">
        {(term.places ?? []).map((place, index) => {
          const note = MATCHES[place.match] && `Written as "${place.written}", ${MATCHES[place.match]}`;
          return (
            <li key={index}>
              {place.item_id || place.section_id ? (
                <button
                  type="button"
                  className="finding-link"
                  onClick={() => goTo({ item_id: place.item_id, section_id: place.section_id, field: null })}
                >
                  {place.excerpt}
                </button>
              ) : (
                <p>{place.excerpt}</p>
              )}
              {note && <p className="hint">{note}</p>}
            </li>
          );
        })}
      </ul>
    </li>
  );
}

function MissingTerm({ term, busy, onOpen, onHide }: { term: JobTerm; busy: boolean; onOpen: () => void; onHide: () => void }) {
  const hits = term.in_library?.length ?? 0;
  const notes = [origin(term), hits > 0 && (hits === 1 ? "1 item in your library mentions it" : `${hits} items in your library mention it`)];
  return (
    <li className="finding">
      <button type="button" className="finding-link" onClick={onOpen}>
        {term.term}
      </button>
      {term.sentence && <blockquote>{term.sentence}</blockquote>}
      {notes.some(Boolean) && <p className="hint">{notes.filter(Boolean).join(". ")}</p>}
      <button type="button" className="btn btn-plain" disabled={busy} aria-label={`Hide ${term.term}`} onClick={onHide}>
        {term.source === "added" ? "Remove" : "Hide"}
      </button>
    </li>
  );
}

const has = (list: string[] | undefined, term: string) => (list ?? []).some((t) => t.toLowerCase() === term.toLowerCase());
const without = (list: string[] | undefined, term: string) => (list ?? []).filter((t) => t.toLowerCase() !== term.toLowerCase());

function TermList({ application }: { application: Application }) {
  const { draft } = useEditor();
  const client = useQueryClient();
  const { busy, error, run } = useAction();
  const [openTerm, setOpenTerm] = useState<JobTerm | null>(null);
  const [typed, setTyped] = useState("");
  const [note, setNote] = useState("");
  // The application is part of the input, so a term added or hidden there is looked up again.
  const input = useMemo(() => ({ draft, application }), [draft, application]);
  const report = useDebouncedRequest(input, (now, signal) => jobTerms(now.application.id, now.draft, signal), TERMS_DELAY_MS);
  const save = (patch: Partial<Schema["ApplicationInput"]>) =>
    run(async () => {
      try {
        client.setQueryData(["applications", application.id], await saveApplication(application, patch));
      } finally {
        // After a conflict this loads the newer terms, so trying again works.
        await client.invalidateQueries({ queryKey: ["applications"] });
      }
    });
  const terms = report.data?.terms ?? [];
  const missing = terms.filter((t) => !t.places?.length);
  const found = terms.filter((t) => t.places?.length);
  const { added_terms: added, ignored_terms: ignored } = application;
  const hide = (term: JobTerm) =>
    void save(term.source === "added" ? { added_terms: without(added, term.term) } : { ignored_terms: [...(ignored ?? []), term.term] });
  const add = async () => {
    const term = typed.trim();
    if (!term) return;
    const known = has(added, term) || has(terms.map((t) => t.term), term);
    setNote("");
    if (known && !has(ignored, term)) return setNote(`${term} is already in the list`);
    const patch = { added_terms: known ? added : [...(added ?? []), term], ignored_terms: without(ignored, term) };
    if (await save(patch)) setTyped("");
  };
  return (
    <>
      {report.error && <ErrorNote error={report.error} onRetry={report.refresh} />}
      {!report.data && !report.error && <Loading what="job terms" />}
      {report.data && terms.length === 0 && (
        <p role="status">
          {application.posting ? "No terms were recognized in the posting. Add the ones you want to look for." : "Paste the posting into the application to list its terms, or add your own."}
        </p>
      )}
      {terms.length > 0 && (
        <p role="status">
          {missing.length === 0 ? "Every listed term is in this document" : `${missing.length === 1 ? "1 term" : `${missing.length} terms`} to look at, ${found.length} already in this document`}
        </p>
      )}
      {error && <ErrorNote error={error} />}
      {missing.length > 0 && (
        <section aria-label="Not in this document">
          <h3>Not in this document</h3>
          <p className="hint">Add one only if it is true of you. Select it to search your own experience.</p>
          <ul className="plain">
            {missing.map((term) => (
              <MissingTerm key={term.term} term={term} busy={busy} onOpen={() => setOpenTerm(term)} onHide={() => hide(term)} />
            ))}
          </ul>
        </section>
      )}
      {found.length > 0 && (
        <details>
          <summary>In this document ({found.length})</summary>
          <ul className="plain">
            {found.map((term) => (
              <FoundTerm key={term.term} term={term} />
            ))}
          </ul>
        </details>
      )}
      {(ignored?.length ?? 0) > 0 && (
        <details>
          <summary>Hidden ({ignored!.length})</summary>
          <ul className="plain">
            {ignored!.map((term) => (
              <li key={term} className="pick-row">
                <p>{term}</p>
                <button type="button" className="btn" disabled={busy} aria-label={`Show ${term} again`} onClick={() => void save({ ignored_terms: without(ignored, term) })}>
                  Show again
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      <form
        className="stack-small"
        data-local
        onSubmit={(event) => {
          event.preventDefault();
          void add();
        }}
      >
        <TextField label="Look for another term" value={typed} onChange={setTyped} />
        <button type="submit" className="btn" disabled={busy || !typed.trim()}>
          Add term
        </button>
        <p role="status">{note}</p>
      </form>
      {(report.data?.skipped_headings.length ?? 0) > 0 && (
        <p className="hint">Not searched in the posting: {report.data?.skipped_headings.join(", ")}</p>
      )}
      {openTerm && <TermDialog term={openTerm} onClose={() => setOpenTerm(null)} />}
    </>
  );
}

export function TermsPane({ applicationId }: { applicationId: string }) {
  const application = useApplication(applicationId);
  if (application.isPending) return <Loading what="the application" />;
  if (!application.data) return <ErrorNote error={application.error} onRetry={() => void application.refetch()} />;
  return (
    <>
      <p>
        For <a href={`#/applications/${applicationId}`}>{applicationName(application.data)}</a>. This compares words and can miss
        some, so read the posting too. It does not predict how anyone will judge your resume.
      </p>
      <TermList application={application.data} />
    </>
  );
}
