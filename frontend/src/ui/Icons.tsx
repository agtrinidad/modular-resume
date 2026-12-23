import type { Schema } from "../api/client";

/** Three shapes, so severity never depends on color: a filled stop, a pencil mark, a plain note. */
export function SeverityIcon({ severity }: { severity: Schema["Severity"] }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      {severity === "error" && <path d="M5 1.5h6L14.5 5v6L11 14.5H5L1.5 11V5zM8 4.5v4M8 10.6v1.2" />}
      {severity === "suggestion" && <path d="M2.5 13.5l.8-3.3L10.8 2.7l2.5 2.5-7.5 7.5zM9 4.5L11.5 7" />}
      {severity === "note" && <path d="M2.5 2.5h11v8l-3 3h-8zM5 6h6M5 9h3" />}
    </svg>
  );
}

/** Marks a problem that needs the user, next to words that name it. */
export function AlertIcon() {
  return <SeverityIcon severity="error" />;
}

/** The usual grip dots: this is the part you can drag. */
export function GripIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="currentColor">
      {[3, 8, 13].flatMap((y) => [5, 11].map((x) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.4" />))}
    </svg>
  );
}

/** Points right when closed and down when open. */
export function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d={open ? "M3 5.5l5 5 5-5" : "M5.5 3l5 5-5 5"} />
    </svg>
  );
}
