import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useDebouncedRequest } from "./useDebouncedRequest";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

it("drops an answer that arrives after a newer input", async () => {
  const answers = new Map<string, (value: string) => void>();
  const send = (input: string) => new Promise<string>((resolve) => answers.set(input, resolve));
  const { result, rerender } = renderHook(({ input }) => useDebouncedRequest(input, send, 150), { initialProps: { input: "old" } });
  await pass(150);
  rerender({ input: "new" });
  await pass(150);
  answers.get("new")!("new page");
  answers.get("old")!("old page");
  await pass(0);
  expect(result.current).toMatchObject({ data: "new page", pending: false });
});

it("sends once per pause and keeps the last good answer on error", async () => {
  const send = vi.fn(async (input: string) => {
    if (input === "bad") throw new Error("Could not draw the page");
    return `page ${input}`;
  });
  const { result, rerender } = renderHook(({ input }) => useDebouncedRequest(input, send, 150), { initialProps: { input: "a" } });
  await pass(100);
  rerender({ input: "ab" });
  await pass(150);
  expect(send).toHaveBeenCalledTimes(1);
  rerender({ input: "bad" });
  await pass(150);
  expect(result.current).toMatchObject({ data: "page ab", error: "Could not draw the page" });
});
