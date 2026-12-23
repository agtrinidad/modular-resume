import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "./design/tokens.css";
import "./design/base.css";
import "./design/components.css";
import "./design/screens.css";
import "./design/editor.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
import { watchApp, whenAppReturns } from "./app/presence";
import { applyTheme } from "./app/theme";

applyTheme();

// Vite replaces MODE at build time, so production drops this branch and the mock with it.
if (import.meta.env.MODE === "mock") {
  const { installMockApi } = await import("./test/mock-api");
  Object.assign(globalThis, { mockServer: installMockApi() });
}

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

watchApp();
// Only screens that failed to load ask again. Reloading the rest could replace what is being typed.
whenAppReturns(() => void queryClient.refetchQueries({ predicate: (query) => query.state.status === "error" }));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
