import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { SaveQueue, type SaveState } from "./save-queue";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

function setup(save: (draft: string, version: number) => Promise<number>) {
  const states: SaveState[] = [];
  return { queue: new SaveQueue(save, 1, (s) => states.push(s)), states };
}

it("waits for a pause and saves only the newest draft", async () => {
  const save = vi.fn(async (_: string, version: number) => version + 1);
  const { queue } = setup(save);
  queue.change("a");
  await vi.advanceTimersByTimeAsync(700);
  queue.change("ab");
  await vi.advanceTimersByTimeAsync(700);
  expect(save).not.toHaveBeenCalled();
  expect(queue.dirty).toBe(true);
  await vi.advanceTimersByTimeAsync(100);
  expect(save.mock.calls).toEqual([["ab", 1]]);
  expect(queue.state.status).toBe("saved");
});

it("never overlaps saves and sends the version the last one returned", async () => {
  const waiting: ((version: number) => void)[] = [];
  const save = vi.fn(() => new Promise<number>((resolve) => waiting.push(resolve)));
  const { queue } = setup(save);
  queue.change("a");
  const first = queue.flush();
  queue.change("b");
  const second = queue.flush();
  await vi.advanceTimersByTimeAsync(5000);
  expect(save).toHaveBeenCalledTimes(1);
  waiting[0]!(7);
  await vi.advanceTimersByTimeAsync(0);
  expect(save.mock.calls[1]).toEqual(["b", 7]);
  waiting[1]!(8);
  expect(await Promise.all([first, second])).toEqual([true, true]);
  expect(save).toHaveBeenCalledTimes(2);
});

it("keeps a failed draft and sends it on the next try", async () => {
  const save = vi.fn().mockRejectedValueOnce(new Error("Disk full")).mockResolvedValue(2);
  const { queue } = setup(save);
  queue.change("a");
  expect(await queue.flush()).toBe(false);
  expect(queue.state).toEqual({ status: "failed", message: "Disk full" });
  expect(await queue.flush()).toBe(true);
  expect(save).toHaveBeenLastCalledWith("a", 1);
});

it("stops on a conflict until the user keeps this copy", async () => {
  const save = vi.fn().mockRejectedValueOnce(new ApiError("Changed", 409)).mockResolvedValue(6);
  const { queue } = setup(save);
  queue.change("a");
  await queue.flush();
  queue.change("ab");
  await vi.advanceTimersByTimeAsync(5000);
  expect(await queue.flush()).toBe(false);
  expect(save).toHaveBeenCalledTimes(1);
  expect(await queue.keepMine(5)).toBe(true);
  expect(save).toHaveBeenLastCalledWith("ab", 5);
});

it("holds edits made during an exclusive request, then saves on its version", async () => {
  const save = vi.fn(async (_: string, version: number) => version + 1);
  const { queue } = setup(save);
  let finish: (version: number) => void = () => {};
  const sent: number[] = [];
  const work = queue.exclusive((version) => {
    sent.push(version);
    return new Promise((resolve) => (finish = resolve));
  });
  await vi.advanceTimersByTimeAsync(0);
  queue.change("typed meanwhile");
  expect(queue.dirty).toBe(true);
  await vi.advanceTimersByTimeAsync(2000);
  expect(save).not.toHaveBeenCalled();
  finish(9);
  expect(await work).toBe(true);
  expect(sent).toEqual([1]);
  await vi.advanceTimersByTimeAsync(800);
  expect(save).toHaveBeenCalledWith("typed meanwhile", 9);
});
