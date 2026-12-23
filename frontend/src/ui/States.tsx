import type { ReactNode } from "react";
import { messageOf } from "../api/client";
import { AlertIcon } from "./Icons";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="state">
      Loading {what}
    </p>
  );
}

export function ErrorNote({ error, onRetry, children }: { error: unknown; onRetry?: () => void; children?: ReactNode }) {
  return (
    <div role="alert" className="notice">
      <AlertIcon />
      <div className="stack-small">
        <p>{typeof error === "string" ? error : messageOf(error)}</p>
        {children}
        {onRetry && (
          <button type="button" className="btn" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="state empty">{children}</div>;
}
