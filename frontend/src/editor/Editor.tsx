import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createLibraryItem, getDocument, itemUsage } from "../api/calls";
import { api, messageOf, unwrap, type Schema } from "../api/client";
import { setLeaveGuard } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { allItems, findPlace, overrideItem, resetItem, updateItem } from "../document/edit";
import type { Library } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";
import { ChecksPane } from "./ChecksPane";
import { EditorContext, type EditorApi } from "./EditorContext";
import { EditorHeader } from "./EditorHeader";
import { LayoutPanel } from "./LayoutPanel";
import { Outline } from "./Outline";
import { PagePane } from "./PagePane";
import { focusField } from "./reveal";
import { useDocumentState } from "./useDocumentState";

const VIEWS = [
  ["edit", "Edit"],
  ["page", "Page"],
  ["checks", "Checks"],
] as const;
type View = (typeof VIEWS)[number][0];

interface Props {
  initial: Schema["Document-Output"];
  library: Library;
  onReload: () => Promise<unknown>;
}

/** Undo in a field that is not part of the document yet stays with the browser. */
function ownsUndo(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement) || target.closest("dialog, [data-local]")) return true;
  return target.matches("input, textarea") && !target.closest("[data-live]");
}

export function Editor({ initial, library, onReload }: Props) {
  const documentId = initial.id;
  const state = useDocumentState(initial);
  const { draft, change, queue, undo, redo, rebase } = state;
  const client = useQueryClient();
  const confirm = useConfirm();
  const [view, setView] = useState<View>("edit");
  const [panel, setPanel] = useState<"content" | "layout">("content");
  const [message, setMessage] = useState("");
  const [presetId, setPresetId] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set());
  const [target, setTarget] = useState<{ finding: Schema["Finding"] } | null>(null);
  usePageTitle(draft.title || "Untitled document");

  // Statuses depend on what is placed and its mode, not on the text, so typing does not refetch them.
  const statusKey = allItems(draft)
    .map((i) => `${i.id}:${i.mode}:${i.source_revision}:${library.get(i.library_id)?.revision ?? 0}`)
    .join();
  const statusResult = useDebouncedRequest(
    statusKey,
    (_, signal) => unwrap(api.POST("/api/drafts/item-statuses", { body: draft, signal })),
    300,
  );
  const statuses = useMemo(() => new Map((statusResult.data ?? []).map((s) => [s.item_id, s])), [statusResult.data]);

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (queue.dirty) event.preventDefault();
    };
    globalThis.addEventListener("beforeunload", warn);
    setLeaveGuard(async () => {
      if (!queue.dirty || (await queue.flush())) {
        void client.invalidateQueries({ queryKey: ["documents"] });
        return true;
      }
      return confirm({
        title: "Leave without saving?",
        body: <p>Your latest changes could not be saved: {queue.state.message}. If you leave now they are lost.</p>,
        confirm: "Leave without saving",
        cancel: "Stay here",
      });
    });
    return () => {
      globalThis.removeEventListener("beforeunload", warn);
      setLeaveGuard(null);
    };
  }, [queue, confirm, client]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== "z") return;
      if (ownsUndo(event.target)) return;
      event.preventDefault();
      if (event.shiftKey) redo();
      else undo();
    };
    globalThis.addEventListener("keydown", onKey);
    return () => globalThis.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  const refreshLibrary = useCallback(() => client.invalidateQueries({ queryKey: ["library"] }), [client]);

  const updateEverywhere = useCallback<EditorApi["updateEverywhere"]>(
    async (item) => {
      try {
        const documents = await itemUsage(item.library_id);
        const many = documents.length === 1 ? "1 document" : `${documents.length} documents`;
        const yes = await confirm({
          title: `Update everywhere (used in ${documents.length})?`,
          body: (
            <>
              <p>The shared text is replaced with what you wrote here. This changes {many}:</p>
              <ul>
                {documents.map((d) => (
                  <li key={d.id}>{d.title || "Untitled document"}</li>
                ))}
              </ul>
              <p>Documents marked Edited here keep their own text. Undo starts again after this; the earlier text stays in the library.</p>
            </>
          ),
          confirm: `Update ${many}`,
        });
        if (!yes) return;
        const done = await queue.exclusive(async () => {
          const updated = await unwrap(
            api.POST("/api/documents/{document_id}/items/{item_id}/update-everywhere", {
              params: { path: { document_id: documentId, item_id: item.id } },
            }),
          );
          const items = await client.fetchQuery({
            queryKey: ["library"],
            queryFn: () => unwrap(api.GET("/api/library", { params: { query: { include_archived: true } } })),
          });
          const source = items.find((i) => i.id === item.library_id);
          if (source) rebase((old) => updateItem(old, item.id, (i) => resetItem(i, source)));
          return updated.version;
        });
        setMessage(done ? `Updated in ${many}` : "Not updated, because this document could not be saved first");
      } catch (error) {
        setMessage(`Not updated: ${messageOf(error)}`);
      }
    },
    [client, confirm, documentId, queue, rebase],
  );

  const editor = useMemo<EditorApi>(
    () => ({
      documentId, draft, library, statuses, change, refreshLibrary, updateEverywhere, collapsed,
      say: setMessage,
      editContent: (item, content, field, factsConfirmed) => {
        const source = library.get(item.library_id);
        if (!source) return;
        change((old) => updateItem(old, item.id, (i) => overrideItem(i, source, content, factsConfirmed)), `${item.id}:${field}`);
      },
      reset: (item) => {
        const source = library.get(item.library_id);
        if (source) change((old) => updateItem(old, item.id, (i) => resetItem(i, source)));
      },
      create: async (content, parentId = null) => {
        const created = await createLibraryItem(content, parentId);
        client.setQueryData<Schema["LibraryItem"][]>(["library"], (old) => [...(old ?? []), created]);
        return created;
      },
      toggleCollapsed: (id) =>
        setCollapsed((old) => {
          const next = new Set(old);
          if (!next.delete(id)) next.add(id);
          return next;
        }),
    }),
    [documentId, draft, library, statuses, change, refreshLibrary, updateEverywhere, collapsed, client],
  );

  // Opens whatever hides the field first; the effect below then finds it in the page.
  const goTo = (finding: Schema["Finding"]) => {
    if (!finding.item_id && !finding.section_id) {
      setPanel("layout");
      setView("edit");
      return;
    }
    const place = finding.item_id ? findPlace(draft, finding.item_id) : null;
    const open = [finding.section_id, place?.section.id, place?.entry?.id, finding.item_id];
    setCollapsed((old) => new Set([...old].filter((id) => !open.includes(id))));
    setPanel("content");
    setView("edit");
    setTarget({ finding });
  };
  useEffect(() => {
    if (target) focusField(target.finding);
  }, [target]);

  const keepMine = async () => {
    try {
      const current = await getDocument(documentId);
      await queue.keepMine(current.version);
    } catch (error) {
      setMessage(`Still not saved: ${messageOf(error)}`);
    }
  };

  return (
    <EditorContext value={editor}>
      <div className="editor">
        <EditorHeader state={state} message={message} onReload={onReload} onKeepMine={keepMine} />
        <div className="view-tabs" role="group" aria-label="Show">
          {VIEWS.map(([key, name]) => (
            <button key={key} type="button" className="btn" aria-pressed={view === key} onClick={() => setView(key)}>
              {name}
            </button>
          ))}
        </div>
        <div className="panes" data-view={view}>
          <section className="pane pane-edit" aria-label="Edit">
            <div className="row panel-switch" role="group" aria-label="Edit content or layout">
              <button type="button" className="btn" aria-pressed={panel === "content"} onClick={() => setPanel("content")}>
                Content
              </button>
              <button type="button" className="btn" aria-pressed={panel === "layout"} onClick={() => setPanel("layout")}>
                Layout
              </button>
            </div>
            {panel === "content" ? <Outline /> : <LayoutPanel presetId={presetId} onPreset={setPresetId} />}
          </section>
          <PagePane />
          <ChecksPane presetId={presetId} onPreset={setPresetId} onGo={goTo} />
        </div>
      </div>
    </EditorContext>
  );
}
