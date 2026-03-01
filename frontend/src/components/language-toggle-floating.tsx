"use client";

import { useEffect, useState } from "react";
import { Languages } from "lucide-react";
import { getStoredLanguage, setStoredLanguage, UiLanguage } from "@/lib/language";

export function LanguageToggleFloating() {
  const [language, setLanguage] = useState<UiLanguage>("auto");

  useEffect(() => {
    setLanguage(getStoredLanguage());
  }, []);

  function handleChange(next: UiLanguage) {
    setLanguage(next);
    setStoredLanguage(next);
    window.dispatchEvent(new Event("learnova:language-changed"));
  }

  return (
    <div className="fixed bottom-4 right-4 z-50 rounded-2xl border border-white/15 bg-black/35 backdrop-blur-xl shadow-lg">
      <div className="flex items-center gap-2 px-2 py-2">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-white/10 text-white/70">
          <Languages className="h-4 w-4" />
        </span>
        <select
          aria-label="Language"
          value={language}
          onChange={(e) => handleChange(e.target.value as UiLanguage)}
          className="rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 text-sm text-white/80 outline-none focus:border-indigo-500/50"
        >
          <option value="auto" style={{ background: "#0a0a18" }}>
            Auto
          </option>
          <option value="en" style={{ background: "#0a0a18" }}>
            English
          </option>
          <option value="fr" style={{ background: "#0a0a18" }}>
            Français
          </option>
        </select>
      </div>
    </div>
  );
}
