import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { itemUsage, updateLibraryItem } from "../api/calls";
import { api, unwrap } from "../api/client";
import { setLeaveGuard } from "../app/router";
import { KIND_NAMES, contentLabel, sameValue } from "../document/content";
import { withoutBlankParts } from "../document/study";
import type { Content, LibraryItem } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { ContentFields } from "../ui/ContentFields";
import { Dialog } from "../ui/Dialog";
import { AreaField, ListField } from "../ui/fields";
import { AlertIcon } from "../ui/Icons";
import { ErrorNote, Loading } from "../ui/States";
import { showDate } from "../ui/showDate";
import { useAction } from "../ui/useAction";

function UsedIn({ item }: { item: LibraryItem }) {
  const usage = useQuery({ queryKey: ["usage", item.id], queryFn: () => itemUsage(item.id) });
  if (usage.isPending) return <Loading what="where this is used" />;
  if (usage.isError) return <ErrorNote error={usage.error} onRetry={() => void usage.refetch()} />;
  if (usage.data.length === 0) return <p>Not used in any document.</p>;
  return (
    <div>
      <p>Used in {usage.data.length === 1 ? "1 document" : `${usage.data.length} documents`}. Documents marked Edited here keep their own text.</p>
      <ul>
        {usage.data.map((doc) => (
          <li key={doc.id}>
            <a href={`#/documents/${doc.id}`}>{doc.title || "Untitled document"}</a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function History({ item, onUse }: { item: LibraryItem; onUse: (content: Content) => void }) {
  const [open, setOpen] = useState(false);
  const revisions = useQuery({
    queryKey: ["revisions", item.id, item.revision],
    queryFn: () => unwrap(api.GET("/api/library/{item_id}/revisions", { params: { path: { item_id: item.id } } })),
    enabled: open,
  });
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Earlier versions</summary>
      {revisions.isPending && <Loading what="earlier versions" />}
      {revisions.isError && <ErrorNote error={revisions.error} onRetry={() => void revisions.refetch()} />}
      <ol className="plain">
        {[...(revisions.data ?? [])]
          .sort((a, b) => b.revision - a.revision)
          .map((revision) => (
            <li key={revision.revision} className="revision">
              <p>
                <strong>Version {revision.revision}</strong>, {showDate(revision.created_at)}
                {revision.revision === item.revision && " (current)"}
              </p>
              <p>{contentLabel(revision.content)}</p>
              {revision.revision !== item.revision && (
                <button type="button" className="btn" onClick={() => onUse(revision.content)}>
                  Put version {revision.revision} in the form
                </button>
              )}
            </li>
          ))}
      </ol>
    </details>
  );
}

const LOSE_CHANGES = {
  title: "Close without saving?",
  body: <p>Your changes to this item will be lost.</p>,
  confirm: "Close without saving",
  cancel: "Keep editing",
};

export function LibraryEditor({ item, onClose }: { item: LibraryItem; onClose: () => void }) {
  // What the form started from. `item` follows the library, so a save elsewhere shows up as a difference.
  const [base, setBase] = useState(item);
  const [content, setContent] = useState(item.content);
  const [tags, setTags] = useState(item.tags ?? []);
  const [note, setNote] = useState(item.evidence_note);
  const client = useQueryClient();
  const confirm = useConfirm();
  const { busy, error, run } = useAction();
  const changed = !sameValue([content, tags, note], [base.content, base.tags ?? [], base.evidence_note]);
  const newer = item.revision !== base.revision;
  const params = { path: { item_id: item.id } };
  const finish = async (work: () => Promise<unknown>) => {
    const done = await run(async () => {
      await work();
      await client.invalidateQueries();
    });
    if (done) onClose();
    // After a conflict this loads the newer version, and the notice below asks which to keep.
    else await client.invalidateQueries({ queryKey: ["library"] });
  };
  useEffect(() => {
    if (!changed) return;
    setLeaveGuard(() => confirm(LOSE_CHANGES));
    return () => setLeaveGuard(null);
  }, [changed, confirm]);
  const close = async () => {
    if (!changed || (await confirm(LOSE_CHANGES))) onClose();
  };
  const remove = async () => {
    const yes = await confirm({
      title: "Delete this from your library?",
      body: (
        <p>
          This permanently deletes the item and its earlier wordings from the library. It only works when no document uses it. Exports,
          saved versions of documents and backups made before still contain the text.
        </p>
      ),
      confirm: "Delete from library",
    });
    if (yes) await finish(() => unwrap(api.DELETE("/api/library/{item_id}", { params })));
  };
  return (
    <Dialog
      title={`Edit ${KIND_NAMES[item.content.kind].toLowerCase()}`}
      wide
      onClose={() => void close()}
      actions={
        <>
          <button type="button" className="btn" disabled={busy} onClick={() => void remove()}>
            Delete from library
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy || changed}
            title={changed ? "Save or close your changes first" : undefined}
            onClick={() => void finish(() => unwrap(api.POST("/api/library/{item_id}/archive", { params, body: { archived: !item.archived } })))}
          >
            {item.archived ? "Restore from archive" : "Archive"}
          </button>
          <button type="button" className="btn" onClick={() => void close()}>
            Close
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy || !changed || newer}
            onClick={() => void finish(() => updateLibraryItem(base, { content: withoutBlankParts(content), tags, evidence_note: note }))}
          >
            Save everywhere
          </button>
        </>
      }
    >
      {error && !newer && <ErrorNote error={error} />}
      {newer && (
        <div role="alert" className="notice">
          <AlertIcon />
          <div className="stack-small">
            <p>This was changed somewhere else while the form was open. It now says: {contentLabel(item.content)}</p>
            <div className="row">
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setBase(item);
                  setContent(item.content);
                  setTags(item.tags ?? []);
                  setNote(item.evidence_note);
                }}
              >
                Load the newer version
              </button>
              <button type="button" className="btn" onClick={() => setBase(item)}>
                Keep what is in this form
              </button>
            </div>
          </div>
        </div>
      )}
      <UsedIn item={item} />
      <ContentFields content={content} onChange={setContent} />
      <ListField label="Tags, separated by commas" as="commas" value={tags} onChange={setTags} />
      <AreaField
        label="Private evidence note"
        hint="Where a number came from, or who can confirm it. Never included in exports or Copy for AI."
        value={note}
        onChange={setNote}
      />
      <History item={item} onUse={setContent} />
    </Dialog>
  );
}
