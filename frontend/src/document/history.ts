const LIMIT = 200;
const COALESCE_MS = 1000;

export interface History<T> {
  past: T[];
  present: T;
  future: T[];
  /** Identifies a run of typing in one field, which undoes as one step. */
  tag: string | null;
  at: number;
}

export function startHistory<T>(present: T): History<T> {
  return { past: [], present, future: [], tag: null, at: 0 };
}

export function record<T>(history: History<T>, next: T, tag: string | null, now: number): History<T> {
  if (next === history.present) return history;
  const continues = tag !== null && tag === history.tag && now - history.at < COALESCE_MS;
  const past = continues ? history.past : [...history.past, history.present].slice(-LIMIT);
  return { past, present: next, future: [], tag, at: now };
}

export function undo<T>(history: History<T>): History<T> {
  const previous = history.past.at(-1);
  if (previous === undefined) return history;
  return {
    past: history.past.slice(0, -1),
    present: previous,
    future: [history.present, ...history.future],
    tag: null,
    at: 0,
  };
}

export function redo<T>(history: History<T>): History<T> {
  const next = history.future[0];
  if (next === undefined) return history;
  return {
    past: [...history.past, history.present],
    present: next,
    future: history.future.slice(1),
    tag: null,
    at: 0,
  };
}
