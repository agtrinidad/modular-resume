import { useSyncExternalStore } from "react";

/** Answers whether the current screen may be left, saving first if it can. */
export type LeaveGuard = () => Promise<boolean>;

const listeners = new Set<() => void>();
let guard: LeaveGuard | null = null;
let current = readPath();
let restoring = false;

function readPath(): string {
  return globalThis.location.hash.replace(/^#/, "") || "/";
}

async function onHashChange() {
  const next = readPath();
  if (restoring || next === current) {
    restoring = false;
    return;
  }
  if (guard && !(await guard())) {
    restoring = true;
    globalThis.location.hash = current;
    return;
  }
  current = readPath();
  for (const listener of listeners) listener();
}

globalThis.addEventListener("hashchange", () => void onHashChange());

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export const usePath = () => useSyncExternalStore(subscribe, () => current);

export function go(path: string) {
  globalThis.location.hash = path;
}

export function setLeaveGuard(next: LeaveGuard | null) {
  guard = next;
}
