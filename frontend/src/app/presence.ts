import { useSyncExternalStore } from "react";

/**
 * Tells the app that a tab is open, and tells the tab when the app has stopped.
 *
 * One tab keeps one request open, and the app sees it end when that tab closes. There is no regular
 * signal to miss, so slowed or frozen background tabs and a sleeping computer change nothing.
 * Browsers allow about six connections to one address, so tabs share that single one: a Web Lock
 * picks its holder, and the next tab takes over when the holder closes. A tab that comes into view
 * takes the lock, because only tabs out of view can be frozen and miss that the app stopped.
 */

/** "updated" means the app came back as a newer version than this page. */
export type AppState = "running" | "stopped" | "quit" | "updated";

const LOCK = "modular-resume-tab";
const RETRY_MS = 1500;

let state: AppState = "running";
let build: string | null = null;
let waiting: AbortController | null = null;
let holding = false;
const listeners = new Set<() => void>();
const returning = new Set<() => void>();
const others = "BroadcastChannel" in globalThis ? new BroadcastChannel(LOCK) : null;

function become(next: AppState) {
  if (next === state) return;
  const back = state === "stopped" || state === "quit";
  state = next;
  for (const listener of listeners) listener();
  if (back && (next === "running" || next === "updated")) for (const act of returning) act();
}

/** What the connected tab found out. The other tabs hear the same and work out their own state. */
function learn(news: { build: string | null }) {
  if (news.build === null) return become(state === "quit" ? "quit" : "stopped");
  build ??= news.build;
  become(news.build === build ? "running" : "updated");
}

function announce(news: { build: string | null }) {
  learn(news);
  others?.postMessage(news);
}

/** Resolves when the connection ends, whichever side ended it. */
async function connect(signal: AbortSignal) {
  try {
    const response = await fetch(new URL("/api/presence", globalThis.location.origin), { method: "POST", cache: "no-store", signal });
    if (!response.ok || !response.body) return;
    announce({ build: response.headers.get("X-App-Build") ?? "" });
    const reader = response.body.getReader();
    while (!(await reader.read()).done);
  } catch {
    // Refused, cut off or given up: the caller handles all three the same way.
  }
}

async function stayConnected(signal: AbortSignal) {
  while (!signal.aborted) {
    await connect(signal);
    if (signal.aborted) return;
    announce({ build: null });
    await new Promise((done) => setTimeout(done, RETRY_MS));
  }
}

function takePart(steal: boolean) {
  waiting?.abort();
  const queued = new AbortController();
  const connection = new AbortController();
  waiting = queued;
  const hold = () => {
    waiting = null;
    holding = true;
    return stayConnected(connection.signal);
  };
  if (!navigator.locks) return void hold();
  navigator.locks.request(LOCK, steal ? { steal } : { signal: queued.signal }, hold).catch(() => {
    if (queued.signal.aborted) return;
    // Another tab came into view and took over. This one waits for its turn again.
    connection.abort();
    holding = false;
    takePart(false);
  });
}

export function watchApp() {
  others?.addEventListener("message", (event: MessageEvent<{ build: string | null }>) => learn(event.data));
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !holding) takePart(true);
  });
  takePart(document.visibilityState === "visible");
}

/** Call after asking the app to stop, so the notice can say that it did as told. */
export const expectQuit = () => become("quit");

/** Runs `act` each time the app answers again after it had stopped. */
export function whenAppReturns(act: () => void) {
  returning.add(act);
  return () => void returning.delete(act);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export const useAppState = () => useSyncExternalStore(subscribe, () => state);
