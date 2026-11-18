import { useEffect, useState } from "react";

// "light", "dark", or "system" (follow the device). Remembered per browser; falls back to "system"
// when storage isn't available (private windows).
const KEY = "replayd_theme";
const media = () => window.matchMedia("(prefers-color-scheme: dark)");

function stored() {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

/** Put the `dark` class on <html> for the chosen theme. Called once before the app first renders, so
 * the page never flashes the wrong colors. */
export function applyTheme(choice = stored()) {
  const dark = choice === "dark" || (choice === "system" && media().matches);
  document.documentElement.classList.toggle("dark", dark);
  document.documentElement.style.colorScheme = dark ? "dark" : "light";
}

export function useTheme() {
  const [choice, setChoice] = useState(stored);

  useEffect(() => {
    applyTheme(choice);
    if (choice !== "system") return undefined;
    const query = media();
    const follow = () => applyTheme("system");
    query.addEventListener("change", follow);
    return () => query.removeEventListener("change", follow);
  }, [choice]);

  function setTheme(next) {
    try {
      if (next === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, next);
    } catch {
      // Not remembered, but still applied for this visit.
    }
    setChoice(next);
  }

  return [choice, setTheme];
}
