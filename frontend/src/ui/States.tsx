import { createContext, useContext, type ReactNode } from "react";
import { messageOf } from "../api/client";
import { AlertIcon } from "./Icons";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="state">
      Loading {what}
    </p>
  );
}

/** True while the app behind the page is not running. The notice at the top says so for every pane. */
export const AppAway = createContext(false);

export function ErrorNote({ error, onRetry, children }: { error: unknown; onRetry?: () => void; children?: ReactNode }) {
  const away = useContext(AppAway);
  // Trying again cannot work yet, and each pane asks by itself when the app is back.
  if (onRetry && away) return null;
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
