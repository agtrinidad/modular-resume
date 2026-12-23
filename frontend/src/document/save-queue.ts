import { ApiError, messageOf } from "../api/client";

export type SaveStatus = "saved" | "waiting" | "saving" | "failed" | "conflict";
export interface SaveState {
  status: SaveStatus;
  message: string;
}

export const SAVE_DELAY_MS = 800;

/** Saves the newest draft after a pause, one request at a time, so versions never race. */
export class SaveQueue<T> {
  state: SaveState = { status: "saved", message: "" };
  private pending: { draft: T } | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private running: Promise<unknown> | null = null;

  constructor(
    private readonly save: (draft: T, version: number) => Promise<number>,
    private version: number,
    private readonly onState: (state: SaveState) => void,
    private readonly delay = SAVE_DELAY_MS,
  ) {}

  get dirty(): boolean {
    return this.pending !== null || this.state.status !== "saved";
  }

  change(draft: T): void {
    this.pending = { draft };
    // A conflict needs the user's decision, so nothing is sent until then.
    if (this.state.status === "conflict") return;
    if (!this.running) this.set("waiting");
    this.stopTimer();
    this.timer = setTimeout(() => void this.flush(), this.delay);
  }

  /** True when everything is saved. */
  async flush(): Promise<boolean> {
    this.stopTimer();
    while (this.running) await this.running;
    if (this.state.status === "conflict") return false;
    if (!this.pending) return true;
    return this.track(this.drain());
  }

  /** Runs a request that changes the saved version, with no save before it is done. */
  async exclusive(change: (version: number) => Promise<number>): Promise<boolean> {
    if (!(await this.flush())) return false;
    await this.track(
      change(this.version).then((version) => {
        this.version = version;
      }),
    );
    if (this.pending) this.change(this.pending.draft);
    return true;
  }

  /** After a conflict: overwrite the other copy with this one. */
  keepMine(currentVersion: number): Promise<boolean> {
    this.version = currentVersion;
    this.set("waiting");
    return this.flush();
  }

  stopTimer(): void {
    clearTimeout(this.timer);
  }

  private async track<R>(work: Promise<R>): Promise<R> {
    const settled = work.then(
      () => undefined,
      () => undefined,
    );
    this.running = settled;
    try {
      return await work;
    } finally {
      if (this.running === settled) this.running = null;
    }
  }

  private async drain(): Promise<boolean> {
    while (this.pending) {
      const { draft } = this.pending;
      this.pending = null;
      this.set("saving");
      try {
        this.version = await this.save(draft, this.version);
      } catch (error) {
        this.pending ??= { draft };
        const conflict = error instanceof ApiError && error.status === 409;
        this.stopTimer();
        this.set(conflict ? "conflict" : "failed", messageOf(error));
        return false;
      }
    }
    this.stopTimer();
    this.set("saved");
    return true;
  }

  private set(status: SaveStatus, message = ""): void {
    this.state = { status, message };
    this.onState(this.state);
  }
}
