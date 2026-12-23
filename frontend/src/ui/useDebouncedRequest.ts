import { useCallback, useEffect, useRef, useState } from "react";
import { messageOf } from "../api/client";

interface Result<T> {
  data?: T;
  error?: string;
  pending: boolean;
}

/** Sends the newest input after a pause. Older answers are dropped, and the last good one is kept on error. */
export function useDebouncedRequest<I, T>(
  input: I,
  send: (input: I, signal: AbortSignal) => Promise<T>,
  delay: number,
): Result<T> & { refresh: () => void } {
  const [result, setResult] = useState<Result<T>>({ pending: true });
  const [attempt, setAttempt] = useState(0);
  const latestSend = useRef(send);
  useEffect(() => {
    latestSend.current = send;
  });
  useEffect(() => {
    const controller = new AbortController();
    setResult((old) => ({ ...old, pending: true }));
    const timer = setTimeout(() => {
      latestSend.current(input, controller.signal).then(
        (data) => {
          if (!controller.signal.aborted) setResult({ data, pending: false });
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          setResult((old) => ({ data: old.data, error: messageOf(error), pending: false }));
        },
      );
    }, delay);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [input, delay, attempt]);
  const refresh = useCallback(() => {
    // The old error is about the attempt before this one.
    setResult((old) => ({ data: old.data, pending: true }));
    setAttempt((n) => n + 1);
  }, []);
  return { ...result, refresh };
}
