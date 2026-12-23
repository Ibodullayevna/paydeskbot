/** The part of the Telegram Web App SDK this app uses. It is absent in an ordinary browser. */
interface TelegramWebApp {
  initData: string;
  colorScheme: "light" | "dark";
  ready(): void;
  expand(): void;
  isVersionAtLeast(version: string): boolean;
  onEvent(event: "themeChanged", handler: () => void): void;
  setHeaderColor?(color: string): void;
  setBackgroundColor?(color: string): void;
  openLink(url: string): void;
  downloadFile?(params: { url: string; file_name: string }): void;
  BackButton: { show(): void; hide(): void; onClick(fn: () => void): void; offClick(fn: () => void): void };
  HapticFeedback?: { notificationOccurred(type: "success" | "error"): void };
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

/** Defined only when the page was really opened from Telegram. */
export const telegram: TelegramWebApp | undefined = window.Telegram?.WebApp?.initData
  ? window.Telegram.WebApp
  : undefined;

export function startTelegram(): void {
  const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
  const applyTheme = () => {
    const theme = telegram?.colorScheme ?? (systemDark.matches ? "dark" : "light");
    document.documentElement.dataset.theme = theme;
    const canvas = getComputedStyle(document.documentElement).getPropertyValue("--canvas").trim();
    if (telegram?.isVersionAtLeast("6.1") && canvas) {
      telegram.setHeaderColor?.(canvas);
      telegram.setBackgroundColor?.(canvas);
    }
  };
  applyTheme();
  telegram?.onEvent("themeChanged", applyTheme);
  systemDark.addEventListener("change", applyTheme);
  telegram?.ready();
  telegram?.expand();
}

export function haptic(type: "success" | "error"): void {
  if (telegram?.isVersionAtLeast("6.1")) telegram.HapticFeedback?.notificationOccurred(type);
}

/** Open a signed file link in a way that works inside Telegram and in a browser. */
export function openFile(path: string, name?: string): void {
  const url = new URL(path, window.location.origin).href;
  if (telegram && name && telegram.isVersionAtLeast("8.0") && telegram.downloadFile) {
    telegram.downloadFile({ url, file_name: name });
  } else if (telegram) {
    telegram.openLink(url);
  } else {
    const link = document.createElement("a");
    link.href = url;
    if (name) link.download = name;
    else link.target = "_blank";
    link.rel = "noopener";
    link.click();
  }
}
