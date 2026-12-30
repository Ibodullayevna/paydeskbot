import type { Category, Currency, EntryKind, LineKind, MessageStatus, Party, Role, SendStatus, Target } from "./types";

export type Tone = "neutral" | "accent" | "good" | "warn" | "bad";

export const ROLES: Record<Role, string> = { ADMIN: "Superadmin", MANAGER: "Admin", PRODUCER: "Produser", ARTIST: "Xonanda" };
export const PARTIES: Record<Party, string> = { ARTIST: "Xonanda", PRODUCER: "Produser", ADMIN: "Admin haqi" };
export const CURRENCIES: Record<Currency, string> = { UZS: "So'm", USD: "Dollar" };

export const LINE_KINDS: Record<LineKind, string> = {
  INCOME: "To'y puli", MUSICIANS: "Muzikantlar", CAR: "Mashina", OTHER: "Boshqa xarajat",
};

export const CATEGORIES: Record<Category, string> = {
  CLIP: "Klip", SONG: "Qo'shiq yozish", STUDIO: "Studiya", ADVERTISING: "Reklama", CLOTHES: "Kiyim",
  TRANSPORT: "Transport", INSTRUMENTS: "Musiqa asboblari", OTHER: "Boshqa",
};

export const ENTRY_KINDS: Record<EntryKind, string> = {
  SHARE: "Ulush", WITHDRAWAL: "Pul olish", CORRECTION: "Balans tuzatish", SHORTAGE: "Kamomad", SURPLUS: "Ortiqcha pul",
};

export const MESSAGE_STATUS: Record<MessageStatus, { label: string; tone: Tone }> = {
  SAVED: { label: "Saqlandi", tone: "good" },
  WAITING: { label: "Tasdiq kutilmoqda", tone: "warn" },
  UNCLEAR: { label: "Tushunarsiz", tone: "warn" },
  FAILED: { label: "Saqlanmadi", tone: "bad" },
  DISMISSED: { label: "Hisobga olinmadi", tone: "neutral" },
};

export const SEND_STATUS: Record<SendStatus, { label: string; tone: Tone }> = {
  PENDING: { label: "Navbatda", tone: "accent" },
  SENT: { label: "Yuborildi", tone: "good" },
  FAILED: { label: "Yuborilmadi", tone: "bad" },
};

export const TARGETS: Record<Target, string> = { GROUP: "Guruh", ARTIST: "Xonanda", PRODUCER: "Produser" };

/** A report, line by line, in the order people read it. `always` keeps a line visible when it is zero. */
export const STATEMENT: { name: string; label: string; always?: boolean; strong?: boolean; gap?: boolean }[] = [
  { name: "income", label: "Jami kirim", always: true, strong: true },
  { name: "musicians", label: "Muzikantlar" },
  { name: "car", label: "Mashina" },
  { name: "other", label: "Boshqa to'y xarajatlari" },
  { name: "net", label: "Sof summa", always: true, strong: true },
  { name: "admin_fee", label: "Admin haqi", always: true },
  { name: "pool", label: "Xonanda va produser uchun", always: true },
  { name: "costs", label: "Qo'shimcha xarajatlar" },
  { name: "artist_share", label: "Xonanda ulushi", always: true, strong: true, gap: true },
  { name: "producer_share", label: "Produser ulushi", always: true, strong: true },
  { name: "artist_opening", label: "Xonanda oldingi qoldig'i", gap: true },
  { name: "artist_withdrawn", label: "Xonanda olgan pul" },
  { name: "artist_corrected", label: "Xonanda balansi tuzatildi" },
  { name: "artist_balance", label: "Xonanda balansi", always: true, strong: true },
  { name: "producer_opening", label: "Produser oldingi qoldig'i", gap: true },
  { name: "producer_withdrawn", label: "Produser olgan pul" },
  { name: "producer_corrected", label: "Produser balansi tuzatildi" },
  { name: "producer_balance", label: "Produser balansi", always: true, strong: true },
  { name: "received", label: "Qabul qilingan pul", always: true, gap: true },
  { name: "shortage", label: "Kamomad" },
  { name: "surplus", label: "Ortiqcha pul" },
];

export const options = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));
