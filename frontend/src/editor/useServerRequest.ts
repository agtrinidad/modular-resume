import { useEffect } from "react";
import { whenAppReturns } from "../app/presence";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";

/** A debounced request that asks again once the app is back, or its last error would stay for good. */
export function useServerRequest<I, T>(input: I, send: (input: I, signal: AbortSignal) => Promise<T>, delay: number) {
  const request = useDebouncedRequest(input, send, delay);
  const { refresh } = request;
  useEffect(() => whenAppReturns(refresh), [refresh]);
  return request;
}
