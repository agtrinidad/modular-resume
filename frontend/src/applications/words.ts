import type { Application } from "../api/tailoring";

export const applicationName = (a: Pick<Application, "company" | "role">) =>
  [a.company, a.role].filter(Boolean).join(", ") || "Untitled application";

/** Read as a calendar day. Parsing the bare date would show the day before west of Greenwich. */
export const showDay = (day: string) => new Date(`${day}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "medium" });

/** Only addresses a browser opens as a page become links. */
export const webAddress = (url: string) => (/^https?:\/\//i.test(url.trim()) ? url.trim() : null);
