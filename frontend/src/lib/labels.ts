import type { ExpenseCategory, ExpenseStatus, Method, PaidStatus, Role, ServiceStatus, ServiceType, TransactionType } from "./types";

export type Tone = "neutral" | "accent" | "good" | "warn" | "bad";

export const ROLES: Record<Role, string> = { ADMIN: "Administrator", PRODUCER: "Produser", ARTIST: "San'atkor" };

export const SERVICE_TYPES: Record<ServiceType, string> = {
  WEDDING: "To'y", BIRROV: "Birrov", CONCERT: "Konsert", PRIVATE: "Xususiy tadbir", OTHER: "Boshqa",
};

export const SERVICE_STATUS: Record<ServiceStatus, { label: string; tone: Tone }> = {
  DRAFT: { label: "Qoralama", tone: "neutral" },
  CONFIRMED: { label: "Tasdiqlangan", tone: "accent" },
  IN_PROGRESS: { label: "Jarayonda", tone: "accent" },
  COMPLETED: { label: "Yakunlangan", tone: "warn" },
  SETTLEMENT_PENDING: { label: "Hisob-kitob tasdig'ida", tone: "warn" },
  SETTLED: { label: "Hisob-kitob qilingan", tone: "good" },
  CANCELLED: { label: "Bekor qilingan", tone: "bad" },
};

export const CATEGORIES: Record<ExpenseCategory, string> = {
  TRANSPORT: "Transport", FOOD: "Ovqatlanish", MUSICIANS: "Musiqachilar", EQUIPMENT: "Texnika",
  HOTEL: "Mehmonxona", ADVERTISING: "Reklama", OTHER: "Boshqa",
};

export const EXPENSE_STATUS: Record<ExpenseStatus, { label: string; tone: Tone }> = {
  PENDING: { label: "Tasdiq kutilmoqda", tone: "warn" },
  APPROVED: { label: "Tasdiqlangan", tone: "good" },
  REJECTED: { label: "Rad etilgan", tone: "bad" },
  VOIDED: { label: "Bekor qilingan", tone: "neutral" },
};

export const TRANSACTION_TYPES: Record<TransactionType, string> = {
  INCOME: "Tushum", EXPENSE: "Xarajat", ADMIN_COMMISSION: "Komissiya", ARTIST_PAYOUT: "San'atkorga to'lov",
  PRODUCER_PAYOUT: "Produserga to'lov", ADJUSTMENT: "Tuzatish", REFUND: "Mijozga qaytarish",
};

export const PAID_STATUS: Record<PaidStatus, { label: string; tone: Tone }> = {
  PENDING: { label: "Kutilmoqda", tone: "warn" },
  PARTIAL: { label: "Qisman to'langan", tone: "accent" },
  PAID: { label: "To'langan", tone: "good" },
  FAILED: { label: "Amalga oshmadi", tone: "bad" },
  CANCELLED: { label: "Bekor qilingan", tone: "neutral" },
};

export const METHODS: Record<Method, string> = { CASH: "Naqd", CARD: "Karta", TRANSFER: "Bank o'tkazmasi" };

export const options = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));
