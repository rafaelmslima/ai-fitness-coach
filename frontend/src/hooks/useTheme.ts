import { useCallback, useState } from "react";

export type Theme = "dark" | "light";
export const THEME_STORAGE_KEY = "ai-fitness-coach:theme";

/** Escuro é o padrão; só o claro escolhido explicitamente fica salvo. */
export function readStoredTheme(): Theme {
  try {
    return localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export function applyTheme(theme: Theme) {
  if (theme === "light") document.documentElement.dataset.theme = "light";
  else delete document.documentElement.dataset.theme;
}

export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(readStoredTheme);

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next);
    applyTheme(next);
    try {
      if (next === "light") localStorage.setItem(THEME_STORAGE_KEY, next);
      else localStorage.removeItem(THEME_STORAGE_KEY);
    } catch {
      // Sem armazenamento, o tema vale só para esta visita.
    }
  }, []);

  return { theme, setTheme };
}
