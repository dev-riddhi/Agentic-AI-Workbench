"use client";

import { useTheme } from "next-themes";
import { Sun, Moon } from "lucide-react";

export function ThemeToggle() {
  const { setTheme, theme } = useTheme();
  return <label className="wb-icon relative" title="Color theme">
    <Sun className="dark:hidden" size={18} /><Moon className="hidden dark:block" size={18}/>
    <select className="absolute inset-0 cursor-pointer opacity-0" aria-label="Color theme"
      value={theme ?? "system"} onChange={event => setTheme(event.target.value)}>
      <option value="system">System theme</option>
      <option value="light">Light theme</option>
      <option value="dark">Dark theme</option>
    </select>
  </label>;
}
