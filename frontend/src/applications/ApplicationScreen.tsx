import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useDocuments } from "../api/calls";
import {
  addApplicationDocument, applicationInput, archiveApplication, deleteApplication, saveApplication, useApplication, type Application,
} from "../api/tailoring";
import { go, setLeaveGuard } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { sameValue } from "../document/content";
import { useConfirm } from "../ui/Confirm";
import { SelectField } from "../ui/fields";
import { AlertIcon } from "../ui/Icons";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { ApplicationFields } from "./ApplicationFields";
import { DirectionFit } from "./DirectionFit";
import { HiddenInCopy } from "./HiddenInCopy";
import { applicationName, webAddress } from "./words";

const LOSE_CHANGES = {
  title: "Leave without saving?",
  body: <p>Your changes to this application will be lost.</p>,
  confirm: "Leave without saving",
  cancel: "Keep editing",
};

function MadeFor({ application }: { application: Application }) {
  const client = useQueryClient();
  const documents = useDocuments(true);
  const { busy, error, run } = useAction();
  const [base, setBase] = useState("");
  if (documents.isPending) return <Loading what="its documents" />;
  if (documents.isError) return <ErrorNote error={documents.error} onRetry={() => void documents.refetch()} />;
  const made = documents.data.filter((d) => d.application_id === application.id);
  const chosen = base || documents.data[0]?.id || "";
  return (
    <section className="stack-small" aria-labelledby="made-heading">
      <h2 id="made-heading">Documents for this application</h2>
      {made.length === 0 && <p>None yet. Copy one of your documents and edit the copy for this job.</p>}
      <ul className="plain">
        {made.map((d) => (
          <li key={d.id}>
            <a className="row-link" href={`#/documents/${d.id}`}>
              {d.title || "Untitled document"}
            </a>
          </li>
        ))}
      </ul>
      {documents.data.length > 0 ? (
        <div className="row">
          <SelectField
            label="Make a copy of"
            value={chosen}
            options={documents.data.map((d) => [d.id, d.title || "Untitled document"] as const)}
            onChange={setBase}
          />
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const { id } = await addApplicationDocument(application.id, chosen);
                await client.invalidateQueries({ queryKey: ["documents"] });
                go(`/documents/${id}`);
              })
            }
          >
            Copy and open
          </button>
        </div>
      ) : (
        <p>
          <a href="#/">Import a resume or start a document</a>
        </p>
      )}
      <DirectionFit directionId={application.direction_id ?? null} documentId={chosen} />
      <HiddenInCopy documentId={chosen} />
      {error && <ErrorNote error={error} />}
    </section>
  );
}

function ApplicationEditor({ application }: { application: Application }) {
  const client = useQueryClient();
  const confirm = useConfirm();
  // What the form started from. `application` follows the server, so a save elsewhere shows up as a difference.
  const [base, setBase] = useState(application);
  const [form, setForm] = useState(applicationInput(application));
  const [message, setMessage] = useState("");
  const { busy, error, run } = useAction();
  const changed = !sameValue(form, applicationInput(base));
  const newer = application.version !== base.version;
  const link = webAddress(form.url);
  useEffect(() => {
    if (!changed) return;
    setLeaveGuard(() => confirm(LOSE_CHANGES));
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    globalThis.addEventListener("beforeunload", warn);
    return () => {
      setLeaveGuard(null);
      globalThis.removeEventListener("beforeunload", warn);
    };
  }, [changed, confirm]);
  const save = async () => {
    setMessage("");
    const done = await run(async () => {
      const saved = await saveApplication(base, { ...form, company: form.company.trim() });
      client.setQueryData(["applications", saved.id], saved);
      setBase(saved);
      // Anything typed while this was saving stays, and counts as a new change.
      setForm((now) => (now === form ? applicationInput(saved) : now));
    });
    await client.invalidateQueries({ queryKey: ["applications"] });
    if (done) setMessage("Saved");
  };
  const remove = async () => {
    const yes = await confirm({
      title: `Delete ${applicationName(application)}?`,
      body: <p>This permanently deletes the posting, notes and terms. Documents made for it stay in your list.</p>,
      confirm: "Delete application",
    });
    if (!yes) return;
    setLeaveGuard(null);
    await run(async () => {
      await deleteApplication(application.id);
      go("/applications");
      await client.invalidateQueries({ queryKey: ["applications"], refetchType: "none" });
      await client.invalidateQueries({ queryKey: ["documents"] });
    });
  };
  return (
    <>
      <MadeFor application={application} />
      <form
        className="stack"
        aria-labelledby="details-heading"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <h2 id="details-heading">Details</h2>
        {newer && (
          <div role="alert" className="notice">
            <AlertIcon />
            <div className="stack-small">
              <p>This application was changed somewhere else, perhaps in another window.</p>
              <div className="row">
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setBase(application);
                    setForm(applicationInput(application));
                  }}
                >
                  Load the newer version
                </button>
                <button type="button" className="btn" onClick={() => setBase(application)}>
                  Keep what is in this form
                </button>
              </div>
            </div>
          </div>
        )}
        <ApplicationFields
          value={form}
          onChange={setForm}
          directionHint="Used for new copies. Documents you already made stay as they are."
        />
        {link && (
          <p>
            <a className="row-link" href={link} target="_blank" rel="noreferrer">
              Open the posting in a new tab
            </a>
          </p>
        )}
        {error && !newer && <ErrorNote error={error} />}
        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={busy || !changed || newer || !form.company.trim()}>
            Save application
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy || changed}
            title={changed ? "Save your changes first" : undefined}
            onClick={() =>
              void run(async () => {
                await archiveApplication(application.id, !application.archived);
                await client.invalidateQueries({ queryKey: ["applications"] });
              })
            }
          >
            {application.archived ? "Restore from archive" : "Archive"}
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => void remove()}>
            Delete
          </button>
        </div>
        <p role="status">{changed ? "" : message}</p>
      </form>
    </>
  );
}

export function ApplicationScreen({ id }: { id: string }) {
  const found = useApplication(id);
  usePageTitle(found.data ? applicationName(found.data) : "Application");
  if (found.isPending) return <Loading what="the application" />;
  return (
    <div className="page page-narrow">
      <h1>{found.data ? applicationName(found.data) : "Application"}</h1>
      {found.data ? (
        <ApplicationEditor application={found.data} />
      ) : (
        <ErrorNote error={found.error} onRetry={() => void found.refetch()}>
          <a href="#/applications">Go to your applications</a>
        </ErrorNote>
      )}
    </div>
  );
}
