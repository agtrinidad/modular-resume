import { AlertIcon } from "../ui/Icons";
import { useAppState } from "./presence";

/** Says that the app behind this tab has stopped, or came back newer than the page. */
export function AppStopped() {
  const state = useAppState();
  if (state === "running") return null;
  return (
    <div role="alert" className="notice app-stopped">
      <AlertIcon />
      {state === "quit" && <p>Modular Resume has stopped. You can close this tab. If you start it again, this tab reconnects.</p>}
      {state === "stopped" && (
        <p>
          Modular Resume has stopped, so nothing here is being saved. What you typed is still on this page. Keep this tab open and
          start Modular Resume again: the tab then reconnects.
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
