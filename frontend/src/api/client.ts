import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schema = components["schemas"];

export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  // Looked up per call so tests and the mock mode can replace fetch.
  fetch: (request) => globalThis.fetch(request),
});

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

const NO_ANSWER =
  "The app did not answer. Check that Modular Resume is still running, then try again.";

/** Unwraps a response, turning the server's plain-language detail into an Error. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result;
  try {
    result = await call;
  } catch (reason) {
    if (reason instanceof DOMException && reason.name === "AbortError") throw reason;
    throw new ApiError(NO_ANSWER, 0);
  }
  const { data, error, response } = result;
  if (response.ok) return data as T;
  throw new ApiError(describe(error, response.status), response.status);
}

function describe(error: unknown, status: number): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { loc?: unknown[]; msg?: string } | undefined;
    const field = first?.loc?.at(-1);
    if (first?.msg) return `One value was not accepted (${String(field)}): ${first.msg}`;
  }
  return `The request failed (${status}). Try again.`;
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}
