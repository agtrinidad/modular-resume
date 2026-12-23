import { useState } from "react";
import { useDocuments } from "../api/calls";
import type { Schema } from "../api/client";
import { useApplications, useDirections, type Application, type Direction } from "../api/tailoring";
import { usePageTitle } from "../app/usePageTitle";
import { CheckField } from "../ui/fields";
import { Empty, ErrorNote, Loading } from "../ui/States";
import { DirectionDialog } from "./DirectionDialog";
import { NewApplicationDialog } from "./NewApplicationDialog";
import { TYPES } from "../start/DocumentList";
import { applicationName, showDay } from "./words";

function ApplicationRow({ application, documents, direction }: {
  application: Application;
  documents: Schema["DocumentSummary"][];
  direction?: Direction;
}) {
  const facts = [
    application.deadline && `Deadline ${showDay(application.deadline)}`,
    direction?.name,
    !application.posting && "No posting pasted",
    application.archived && "Archived",
  ].filter(Boolean);
  return (
    <li className="doc-row">
      <h2>
        <a href={`#/applications/${application.id}`}>{applicationName(application)}</a>
      </h2>
      {facts.length > 0 && <p>{facts.join(". ")}</p>}
      {documents.map((d) => (
        <p key={d.id}>
          <a className="row-link" href={`#/documents/${d.id}`}>
            Edit {TYPES[d.type]}: {d.title || "Untitled document"}
          </a>
        </p>
      ))}
    </li>
  );
}

/** Nearest deadline first, then the newest without one. */
function byDeadline(a: Application, b: Application): number {
  if (a.deadline && b.deadline) return a.deadline.localeCompare(b.deadline);
  if (a.deadline || b.deadline) return a.deadline ? -1 : 1;
  return b.created_at.localeCompare(a.created_at);
}

function ApplicationList({ onNew }: { onNew: () => void }) {
  const [showArchived, setShowArchived] = useState(false);
  const applications = useApplications();
  const documents = useDocuments(false);
  const directions = useDirections();
  if (applications.isPending) return <Loading what="your applications" />;
  if (applications.isError) return <ErrorNote error={applications.error} onRetry={() => void applications.refetch()} />;
  const archived = applications.data.filter((a) => a.archived).length;
  const shown = applications.data.filter((a) => showArchived || !a.archived).sort(byDeadline);
  return (
    <>
      {applications.data.length === 0 && (
        <Empty>
          <p>No applications yet. Each one keeps the posting beside a copy of your resume made for it.</p>
        </Empty>
      )}
      <div className="row">
        <button type="button" className="btn btn-primary" onClick={onNew}>
          New application
        </button>
      </div>
      <ul className="plain">
        {shown.map((a) => (
          <ApplicationRow
            key={a.id}
            application={a}
            documents={(documents.data ?? []).filter((d) => d.application_id === a.id)}
            direction={directions.data?.find((d) => d.id === a.direction_id)}
          />
        ))}
      </ul>
      {archived > 0 && <CheckField label={`Show archived (${archived})`} checked={showArchived} onChange={setShowArchived} />}
    </>
  );
}

function DirectionList({ onOpen }: { onOpen: (direction: Direction | "new") => void }) {
  const directions = useDirections();
  return (
    <section className="stack-small" aria-labelledby="directions-heading">
      <h2 id="directions-heading">Directions</h2>
      <p>
        A direction is a kind of work you apply for more than once. It says which summary, section order and wordings a new copy starts
        with. You can apply without one.
      </p>
      {directions.isPending && <Loading what="your directions" />}
      {directions.isError && <ErrorNote error={directions.error} onRetry={() => void directions.refetch()} />}
      <ul className="plain">
        {directions.data?.map((d) => (
          <li key={d.id}>
            <button type="button" className="library-row" onClick={() => onOpen(d)}>
              {d.name}
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="btn" onClick={() => onOpen("new")}>
        New direction
      </button>
    </section>
  );
}

export function ApplicationsScreen() {
  usePageTitle("Applications");
  const [adding, setAdding] = useState(false);
  const [direction, setDirection] = useState<Direction | "new" | null>(null);
  return (
    <div className="page">
      <h1>Applications</h1>
      <div className="start">
        <section className="stack" aria-label="Your applications">
          <ApplicationList onNew={() => setAdding(true)} />
        </section>
        <DirectionList onOpen={setDirection} />
      </div>
      {adding && <NewApplicationDialog onClose={() => setAdding(false)} />}
      {direction && <DirectionDialog direction={direction === "new" ? undefined : direction} onClose={() => setDirection(null)} />}
    </div>
  );
}
