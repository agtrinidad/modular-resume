import { useEffect, useRef } from "react";
import { ApplicationScreen } from "../applications/ApplicationScreen";
import { ApplicationsScreen } from "../applications/ApplicationsScreen";
import { CompareScreen } from "../compare/CompareScreen";
import { EditorScreen } from "../editor/EditorScreen";
import { ImportScreen } from "../importing/ImportScreen";
import { LibraryScreen } from "../library/LibraryScreen";
import { SettingsScreen } from "../settings/SettingsScreen";
import { StartScreen } from "../start/StartScreen";
import { ConfirmProvider } from "../ui/Confirm";
import { useKeepFocus } from "../ui/keepFocus";
import { AppAway } from "../ui/States";
import { AppStopped } from "./AppStopped";
import { useAppState } from "./presence";
import { usePath } from "./router";

const NAV = [
  ["/", "Documents"],
  ["/applications", "Applications"],
  ["/library", "Library"],
  ["/settings", "Settings"],
] as const;

function Screen({ path }: { path: string }) {
  const [area, id, other] = path.split("/").filter(Boolean);
  if (!area) return <StartScreen />;
  if (area === "documents" && id) return <EditorScreen key={id} documentId={id} />;
  if (area === "import" && id) return <ImportScreen key={id} importId={id} />;
  if (area === "applications") return id ? <ApplicationScreen key={id} id={id} /> : <ApplicationsScreen />;
  if (area === "compare") return <CompareScreen left={id} right={other} />;
  if (area === "library") return <LibraryScreen />;
  if (area === "settings") return <SettingsScreen />;
  return (
    <div className="page">
      <h1>Page not found</h1>
      <p>
        That address does not match anything here. <a href="#/">Go to your documents</a>
      </p>
    </div>
  );
}

export function App() {
  const path = usePath();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  const app = useAppState();
  useKeepFocus(main);
  // Choosing what to compare changes the address, but it is still the same screen.
  const screen = path.startsWith("/compare") ? "/compare" : path;
  useEffect(() => {
    // After a route change, keyboard and screen reader users start at the new screen.
    if (!first.current) {
      main.current?.focus({ preventScroll: true });
      globalThis.scrollTo(0, 0);
    }
    first.current = false;
  }, [screen]);
  return (
    <ConfirmProvider>
      <header className="app-header">
        <a className="brand" href="#/">
          Modular Resume
        </a>
        <nav aria-label="Main">
          {NAV.map(([to, name]) => (
            <a key={to} href={`#${to}`} aria-current={path === to ? "page" : to !== "/" && path.startsWith(to) ? "true" : undefined}>
              {name}
            </a>
          ))}
        </nav>
      </header>
      <AppStopped />
      <main ref={main} tabIndex={-1}>
        <AppAway value={app === "stopped" || app === "quit"}>
          <Screen path={path} />
        </AppAway>
      </main>
    </ConfirmProvider>
  );
}
