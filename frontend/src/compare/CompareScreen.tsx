import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useDocuments } from "../api/calls";
import { api, unwrap } from "../api/client";
import { useSnapshots, useVersions } from "../api/tailoring";
import { go } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { CheckField, SelectField } from "../ui/fields";
import { Empty, ErrorNote, Loading } from "../ui/States";
import { showDate } from "../ui/showDate";
import { CompareRows } from "./CompareRows";
import { readSide, writeSide, type Side } from "./sides";

function SidePicker({ name, side, onChange }: { name: string; side: Side | null; onChange: (side: Side | null) => void }) {
  const documents = useDocuments(true);
  const documentId = side?.documentId ?? "";
  const versions = useVersions(documentId);
  const snapshots = useSnapshots(documentId);
  const states = [
    ...(versions.data ?? []).map((v) => [writeSide({ kind: "version", documentId, id: v.id }), `Version: ${v.name}, ${showDate(v.created_at)}`] as const),
    ...(snapshots.data ?? []).map(
      (s) => [writeSide({ kind: "export", documentId, id: s.id }), `Export: ${s.label || s.filename}, ${showDate(s.created_at)}`] as const,
    ),
  ];
  return (
    <fieldset className="stack-small">
      <legend className="visually-hidden">{name}</legend>
      <SelectField
        label={`${name} document`}
        value={documentId}
        options={[["", "Choose a document"] as const, ...(documents.data ?? []).map((d) => [d.id, d.title || "Untitled document"] as const)]}
        onChange={(id) => onChange(id ? { kind: "document", documentId: id, id } : null)}
      />
      {states.length > 0 && (
        <SelectField
          label={`${name} state`}
          value={writeSide(side)}
          options={[[writeSide({ kind: "document", documentId, id: documentId }), "As it is now"] as const, ...states]}
          onChange={(text) => onChange(readSide(text))}
        />
      )}
      {side && (
        <a className="row-link" href={`#/documents/${documentId}`} aria-label={`Edit this document (${name.toLowerCase()})`}>
          Edit this document
        </a>
      )}
    </fieldset>
  );
}

function Result({ left, right }: { left: Side; right: Side }) {
  const [all, setAll] = useState(false);
  const found = useQuery({
    queryKey: ["compare", writeSide(left), writeSide(right)],
    queryFn: () =>
      unwrap(api.POST("/api/compare", { body: { left: { kind: left.kind, id: left.id }, right: { kind: right.kind, id: right.id } } })),
    // Either side may have been edited since the last look.
    gcTime: 0,
  });
  if (found.isPending) return <Loading what="the comparison" />;
  if (found.isError) return <ErrorNote error={found.error} onRetry={() => void found.refetch()} />;
  const { rows, layout_changes: layout } = found.data;
  const different = rows.filter((row) => row.status !== "same" || row.moved);
  const shown = all ? rows : different;
  // Two states of one document often have the same title, which would make the columns unclear.
  const same = found.data.left_title === found.data.right_title;
  const title = (text: string, side: string) => (same ? `${side}: ${text || "Untitled document"}` : text || "Untitled document");
  return (
    <section className="stack" aria-label="Differences">
      <p role="status">
        {different.length === 0
          ? "No differences in the text."
          : `${different.length} of ${rows.length} lines differ.`}
        {layout.length > 0 && ` Layout: ${layout.join(", ")}.`}
      </p>
      <CheckField label="Show lines that are the same" checked={all} onChange={setAll} />
      {shown.length > 0 && <CompareRows rows={shown} left={title(found.data.left_title, "Left")} right={title(found.data.right_title, "Right")} />}
    </section>
  );
}

export function CompareScreen({ left: leftText, right: rightText }: { left?: string; right?: string }) {
  usePageTitle("Compare");
  const left = readSide(leftText);
  const right = readSide(rightText);
  const choose = (nextLeft: Side | null, nextRight: Side | null) => go(`/compare/${writeSide(nextLeft)}/${writeSide(nextRight)}`);
  return (
    <div className="page">
      <h1>Compare</h1>
      <div className="compare-sides">
        <SidePicker name="Left" side={left} onChange={(side) => choose(side, right)} />
        <SidePicker name="Right" side={right} onChange={(side) => choose(left, side)} />
      </div>
      {left && right ? <Result left={left} right={right} /> : <Empty>Choose two documents, or two versions of one, to see what differs.</Empty>}
    </div>
  );
}
