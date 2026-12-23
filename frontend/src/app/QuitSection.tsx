import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { expectQuit, useAppState } from "./presence";

function whatClosingDoes(seconds: number | null): string {
  if (seconds === null) return "Closing this tab leaves Modular Resume running. Quit stops it.";
  const minutes = Math.max(1, Math.round(seconds / 60));
  return `Closing this tab is enough: Modular Resume stops by itself ${minutes === 1 ? "a minute" : `${minutes} minutes`} after its last tab closes. Quit stops it now.`;
}

export function QuitSection() {
  const status = useQuery({ queryKey: ["status"], queryFn: () => unwrap(api.GET("/api/status")) });
  const { busy, error, run } = useAction();
  const app = useAppState();
  const stopped = app === "stopped" || app === "quit";
  return (
    <section className="stack-small" aria-labelledby="quit-heading">
      <h2 id="quit-heading">When you are done</h2>
      {stopped ? <p>Modular Resume is not running now.</p> : status.data && <p>{whatClosingDoes(status.data.stops_after_seconds)}</p>}
      <button
        type="button"
        className="btn"
        disabled={busy || stopped}
        onClick={async () => {
          if (await run(() => unwrap(api.POST("/api/quit")))) expectQuit();
        }}
      >
        Quit Modular Resume
      </button>
      {error && !stopped && <ErrorNote error={error} />}
    </section>
  );
}
