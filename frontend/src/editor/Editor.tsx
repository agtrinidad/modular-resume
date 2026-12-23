import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createLibraryItem, getDocument, itemUsage } from "../api/calls";
import { api, messageOf, unwrap, type Schema } from "../api/client";
import { setLeaveGuard } from "../app/router";
import { usePageTitle } from "../app/usePageTitle";
import { contentOf } from "../document/content";
import { allItems, findPlace, overrideItem, resetItem, updateItem } from "../document/edit";
import { printStudy, withoutHidden } from "../document/study";
import type { Library } from "../document/types";
import { useConfirm } from "../ui/Confirm";
import { ChecksPane } from "./ChecksPane";
import { EditorContext, type EditorApi, type FieldTarget } from "./EditorContext";
import { EditorHeader } from "./EditorHeader";
import { LayoutPanel } from "./LayoutPanel";
import { Outline } from "./Outline";
import { PagePane } from "./PagePane";
import { focusField } from "./reveal";
import { useDocumentState } from "./useDocumentState";
import { useServerRequest } from "./useServerRequest";

const VIEWS = [
  ["edit", "Edit"],
  ["page", "Page"],
  ["checks", "Checks"],
] as const;
type View = (typeof VIEWS)[number][0];

interface Props {
  initial: Schema["Document-Output"];
  library: Library;
  /** Shown after loading, for a message that outlives this editor. */
  note?: string;
  onReload: (note?: string) => Promise<unknown>;
}

const NOT_SAVED_FIRST = "Not updated, because this document could not be saved first";
/** After someone chose to change a fact everywhere: the edit exists, but only here. */
const onlyHere = (why: string) =>
  `Changed only in this document: ${why}. Once it is saved, open More on this entry and choose "Update everywhere".`;

function DocumentNames({ documents }: { documents: Schema["ItemUse"][] }) {
  return (
    <ul>
      {documents.map((d) => (
        <li key={d.id}>{d.title || "Untitled document"}</li>
      ))}
    </ul>
  );
}

/** Undo in a field that is not part of the document yet stays with the browser. */
function ownsUndo(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement) || target.closest("dialog, [data-local]")) return true;
  return target.matches("input, textarea") && !target.closest("[data-live]");
}

export function Editor({ initial, library, note = "", onReload }: Props) {
  const documentId = initial.id;
  const state = useDocumentState(initial);
  const { draft, change, queue, undo, redo, rebase } = state;
  const client = useQueryClient();
  const confirm = useConfirm();
  const [view, setView] = useState<View>("edit");
  const [panel, setPanel] = useState<"content" | "layout">("content");
  const [message, setMessage] = useState(note);
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set());
  const [target, setTarget] = useState<{ field: FieldTarget } | null>(null);
  const held = useRef(new Map<string, () => Promise<void>>());
  const [holding, setHolding] = useState(false);
  usePageTitle(draft.title || "Untitled document");

  // Statuses depend on what is placed and its mode, not on the text, so typing does not refetch them.
  const statusKey = allItems(draft)
    .map((i) => `${i.id}:${i.mode}:${i.source_revision}:${library.get(i.library_id)?.revision ?? 0}`)
    .join();
  const statusResult = useServerRequest(
    statusKey,
    (_, signal) => unwrap(api.POST("/api/drafts/item-statuses", { body: draft, signal })),
    300,
  );
  const statuses = useMemo(() => new Map((statusResult.data ?? []).map((s) => [s.item_id, s])), [statusResult.data]);

  const hold = useCallback<EditorApi["hold"]>((id, apply) => {
    if (apply) held.current.set(id, apply);
    else held.current.delete(id);
    setHolding(held.current.size > 0);
  }, []);
  /** Applies what is typed but not yet in the draft, then saves. */
  const saveAll = useCallback(async () => {
    for (const apply of [...held.current.values()]) await apply();
    return queue.flush();
  }, [queue]);

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (queue.dirty || held.current.size > 0) event.preventDefault();
    };
    globalThis.addEventListener("beforeunload", warn);
    setLeaveGuard(async () => {
      if (await saveAll()) {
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
  }, [queue, saveAll, confirm, client]);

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
    async (item, agreed = false) => {
      try {
        // Saved first, so the list below counts this document as it is now.
        if (!(await queue.flush())) return setMessage(agreed ? onlyHere("it could not be saved") : NOT_SAVED_FIRST);
        const documents = await itemUsage(item.library_id);
        const changing = documents.filter((d) => d.id === documentId || !d.keeps_own_text);
        const keeping = documents.filter((d) => !changing.includes(d));
        const many = changing.length === 1 ? "1 document" : `${changing.length} documents`;
        const yes =
          agreed ||
          (await confirm({
            title: "Update everywhere?",
            body: (
              <>
                <p>The shared text is replaced with what you wrote here. This changes {many}:</p>
                <DocumentNames documents={changing} />
                {keeping.length > 0 && (
                  <>
                    <p>These were edited separately and keep their own text:</p>
                    <DocumentNames documents={keeping} />
                  </>
                )}
                <p>Undo starts again after this. The earlier text stays in the library.</p>
              </>
            ),
            confirm: `Update ${many}`,
          }));
        if (!yes) return;
        const done = await queue.exclusive(async (version) => {
          const updated = await unwrap(
            api.POST("/api/documents/{document_id}/items/{item_id}/update-everywhere", {
              params: { path: { document_id: documentId, item_id: item.id } },
              body: { version },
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
        const kept = keeping.length === 1 ? ". 1 other keeps its own text" : `. ${keeping.length} others keep their own text`;
        setMessage(done ? `Updated in ${many}${keeping.length > 0 ? kept : ""}` : agreed ? onlyHere("it could not be saved") : NOT_SAVED_FIRST);
      } catch (error) {
        setMessage(agreed ? onlyHere(messageOf(error).replace(/\.$/, "")) : `Not updated: ${messageOf(error)}`);
      }
    },
    [client, confirm, documentId, queue, rebase],
  );

  // Opens whatever hides the field first; the effect below then finds it in the page.
  const goTo = useCallback<EditorApi["goTo"]>(
    ({ item_id: wanted, section_id, field: named, excerpt }) => {
      // The page and the job terms do not know the id of the placed contact details.
      const item_id = wanted === "profile" ? draft.profile?.id : wanted;
      setView((old) => {
        places.current[old] = globalThis.scrollY;
        return "edit";
      });
      if (!item_id && !section_id) {
        setPanel("layout");
        return;
      }
      const place = item_id ? findPlace(draft, item_id) : null;
      // The page names a study line by its number. Templates written before that say only "study".
      const [, line] = /^study\.(\d+)$/.exec(named ?? "") ?? [];
      const field = line ? "study" : named;
      const content = place && contentOf(place.item, library);
      const part_id = line && content?.kind === "entry"
        ? printStudy(withoutHidden(content, place!.item.hidden_parts), draft.layout.study_style === "compact").parts[Number(line)]?.id
        : undefined;
      const open = [section_id, place?.section.id, place?.entry?.id, item_id];
      setCollapsed((old) => new Set([...old].filter((id) => !open.includes(id))));
      setPanel("content");
      setTarget({ field: { item_id, section_id, field, excerpt, part_id } });
    },
    [draft, library],
  );
  useEffect(() => {
    if (target) focusField(target.field);
  }, [target]);

  const editor = useMemo<EditorApi>(
    () => ({
      documentId, draft, library, statuses, change, refreshLibrary, updateEverywhere, hold, goTo, collapsed,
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
    [documentId, draft, library, statuses, change, refreshLibrary, updateEverywhere, hold, goTo, collapsed, client],
  );

  // One pane shows at a time on small screens, and each keeps its own place.
  const tabs = useRef<HTMLDivElement>(null);
  const places = useRef<Partial<Record<View, number>>>({});
  const [moved, setMoved] = useState<{ to: number } | null>(null);
  const show = (next: View) => {
    const start = tabs.current?.parentElement?.querySelector<HTMLElement>(".panes")?.offsetTop ?? 0;
    places.current[view] = globalThis.scrollY;
    setView(next);
    setMoved({ to: places.current[next] ?? Math.min(globalThis.scrollY, start - (tabs.current?.offsetHeight ?? 0)) });
  };
  useLayoutEffect(() => {
    if (moved) globalThis.scrollTo(0, moved.to);
  }, [moved]);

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
        <EditorHeader state={state} holding={holding} save={saveAll} message={message} onReload={onReload} onKeepMine={keepMine} />
        <div className="view-tabs" ref={tabs} role="group" aria-label="Show">
          {VIEWS.map(([key, name]) => (
            <button key={key} type="button" className="btn" aria-pressed={view === key} onClick={() => show(key)}>
              {key === "checks" && draft.application_id ? "Terms and checks" : name}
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
            {panel === "content" ? <Outline /> : <LayoutPanel />}
          </section>
          <PagePane />
          <ChecksPane />
        </div>
      </div>
    </EditorContext>
  );
}
