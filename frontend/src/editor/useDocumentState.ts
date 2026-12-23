import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { saveDocument } from "../api/calls";
import type { Schema } from "../api/client";
import { whenAppReturns } from "../app/presence";
import { record, redo, startHistory, undo, type History } from "../document/history";
import { SaveQueue, type SaveState } from "../document/save-queue";
import { toDraft, type Draft } from "../document/types";

/** The draft, its undo history and its save queue. A ref holds the truth so fast edits never read old state. */
export function useDocumentState(initial: Schema["Document-Output"]) {
  const [history, setHistory] = useState(() => startHistory(toDraft(initial)));
  const latest = useRef(history);
  const [saveState, setSaveState] = useState<SaveState>({ status: "saved", message: "" });
  const [queue] = useState(
    () =>
      new SaveQueue<Draft>(
        async (draft, version) => {
          const { id, archived, created_at, updated_at } = initial;
          return (await saveDocument({ ...draft, id, version, archived, created_at, updated_at })).version;
        },
        initial.version,
        setSaveState,
      ),
  );
  useEffect(() => () => queue.stopTimer(), [queue]);
  useEffect(() => whenAppReturns(() => void queue.flush()), [queue]);

  const commit = useCallback(
    (next: History<Draft>) => {
      const changed = next.present !== latest.current.present;
      latest.current = next;
      setHistory(next);
      if (changed) queue.change(next.present);
    },
    [queue],
  );

  return useMemo(
    () => ({
      draft: history.present,
      canUndo: history.past.length > 0,
      canRedo: history.future.length > 0,
      saveState,
      queue,
      change: (edit: (draft: Draft) => Draft, tag?: string) =>
        commit(record(latest.current, edit(latest.current.present), tag ?? null, Date.now())),
      undo: () => commit(undo(latest.current)),
      redo: () => commit(redo(latest.current)),
      /** Applies an edit the server already made, and forgets steps that no longer make sense. */
      rebase: (edit: (draft: Draft) => Draft) => commit(startHistory(edit(latest.current.present))),
    }),
    [history, saveState, queue, commit],
  );
}
