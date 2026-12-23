import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api, unwrap } from "../api/client";
import { AlertIcon } from "../ui/Icons";
import { useAppState } from "./presence";

/** Says that the app behind this tab has stopped, or came back newer than the page. */
export function AppStopped() {
  const state = useAppState();
  // Asked for while the app still runs, because afterwards it cannot say how it was started.
  const status = useQuery({ queryKey: ["status"], queryFn: () => unwrap(api.GET("/api/status")) });
  const notice = useRef<HTMLDivElement>(null);
  // The button that was pressed is disabled now, so the answer to it takes the focus.
  useEffect(() => {
    if (state === "quit") notice.current?.focus();
  }, [state]);
  if (state === "running") return null;
  return (
    <div ref={notice} tabIndex={-1} role="alert" className="notice app-stopped">
      <AlertIcon />
      {state === "quit" && <p>Modular Resume has stopped. You can close this tab.</p>}
      {state === "stopped" && (
        <p>
          Modular Resume has stopped, so nothing here is being saved. Keep this tab open and
          start Modular Resume again: the tab will reconnect.
          {/* Only the launcher sets a time to stop, and only it is started by a double-click. */}
          {typeof status.data?.stops_after_seconds === "number" && " To start it, double-click Modular Resume."}
        </p>
      )}
      {state === "updated" && (
        <>
          <p>Modular Resume was updated. Once your changes are saved, reload this tab to use the new version.</p>
          <button type="button" className="btn" onClick={() => globalThis.location.reload()}>
            Reload this tab
          </button>
        </>
      )}
    </div>
  );
}
