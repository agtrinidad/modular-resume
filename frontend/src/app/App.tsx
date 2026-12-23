import { useEffect, useRef } from "react";
import { EditorScreen } from "../editor/EditorScreen";
import { ImportScreen } from "../importing/ImportScreen";
import { LibraryScreen } from "../library/LibraryScreen";
import { SettingsScreen } from "../settings/SettingsScreen";
import { StartScreen } from "../start/StartScreen";
import { ConfirmProvider } from "../ui/Confirm";
import { usePath } from "./router";

const NAV = [
  ["/", "Documents"],
  ["/library", "Library"],
  ["/settings", "Settings"],
] as const;

function Screen({ path }: { path: string }) {
  const [area, id] = path.split("/").filter(Boolean);
  if (!area) return <StartScreen />;
  if (area === "documents" && id) return <EditorScreen key={id} documentId={id} />;
  if (area === "import" && id) return <ImportScreen key={id} importId={id} />;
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
  useEffect(() => {
    // After a route change, keyboard and screen reader users start at the new screen.
    if (!first.current) {
      main.current?.focus({ preventScroll: true });
      globalThis.scrollTo(0, 0);
    }
    first.current = false;
  }, [path]);
  return (
    <ConfirmProvider>
      <header className="app-header">
        <a className="brand" href="#/">
          Modular Resume
        </a>
        <nav aria-label="Main">
          {NAV.map(([to, name]) => (
            <a key={to} href={`#${to}`} aria-current={path === to ? "page" : undefined}>
              {name}
            </a>
          ))}
        </nav>
      </header>
      <main ref={main} tabIndex={-1}>
        <Screen path={path} />
      </main>
    </ConfirmProvider>
  );
}
