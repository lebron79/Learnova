const LANGUAGE_STORAGE_KEY = "learnova_language";

export type UiLanguage = "auto" | "en" | "fr";

const SUPPORTED_LANGUAGES: ReadonlySet<UiLanguage> = new Set(["auto", "en", "fr"]);

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

export function normalizeLanguage(value: string | null | undefined): UiLanguage {
  if (!value) return "auto";
  const raw = value.trim().toLowerCase();
  if (SUPPORTED_LANGUAGES.has(raw as UiLanguage)) return raw as UiLanguage;
  if (raw.startsWith("fr")) return "fr";
  if (raw.startsWith("en")) return "en";
  return "auto";
}

export function getStoredLanguage(): UiLanguage {
  if (!isBrowser()) return "auto";
  return normalizeLanguage(window.localStorage.getItem(LANGUAGE_STORAGE_KEY));
}

export function setStoredLanguage(language: UiLanguage): void {
  if (!isBrowser()) return;
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
}

export function getTranslationParams(): { language?: string } | undefined {
  const language = getStoredLanguage();
  if (language === "auto") return undefined;
  return { language };
}
