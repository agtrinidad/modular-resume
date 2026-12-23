import { useState } from "react";

export type Theme = "dark" | "light";
const KEY = "modular-resume-theme";

function stored(): Theme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark"; // Storage can be blocked; the default still works.
  }
}

export function applyTheme(theme: Theme = stored()) {
  document.documentElement.dataset.theme = theme;
}

export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState(stored);
  return [
    theme,
    (next) => {
      setTheme(next);
      applyTheme(next);
      try {
        localStorage.setItem(KEY, next);
      } catch {
        // The choice then lasts until the page is reloaded.
      }
    },
  ];
}
