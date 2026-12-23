const MONTHS = [
  "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
];
const MONTHS_SHORT = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const NBSP = "\u00a0";
const MINUS = "\u2212";

/** Format a decimal string without converting it to a float: "4320000.00" becomes "4 320 000". */
export function digits(value: string): string {
  const [whole = "0", fraction = ""] = value.replace("-", "").split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  const cents = /[1-9]/.test(fraction) ? `,${fraction}` : "";
  const isZero = !/[1-9]/.test(whole + fraction);
  return (value.startsWith("-") && !isZero ? MINUS : "") + grouped + cents;
}

export const uzs = (value: string): string => `${digits(value)}${NBSP}UZS`;

/** Short amount for chart axes and labels. */
export function compact(value: number): string {
  const size = Math.abs(value);
  const units: [number, string][] = [[1e9, "mlrd"], [1e6, "mln"], [1e3, "ming"]];
  for (const [limit, name] of units) {
    if (size >= limit) {
      const short = (size / limit).toFixed(size / limit < 10 ? 1 : 0).replace(".0", "").replace(".", ",");
      return `${value < 0 ? MINUS : ""}${short}${NBSP}${name}`;
    }
  }
  return `${value < 0 ? MINUS : ""}${size}`;
}

export const percent = (value: string): string => `${Number(value).toString().replace(".", ",")}%`;

export const isPositive = (value: string): boolean => !value.startsWith("-") && /[1-9]/.test(value);
export const isNegative = (value: string): boolean => value.startsWith("-") && /[1-9]/.test(value);

/** "2026-12-25" becomes "25-dekabr", with the year only when it is not the current one. */
export function day(iso: string): string {
  const [year, month, date] = iso.split("-").map(Number) as [number, number, number];
  const text = `${date}-${MONTHS[month - 1]}`;
  return year === new Date().getFullYear() ? text : `${text} ${year}`;
}

export function moment(iso: string): string {
  const time = new Date(iso);
  const clock = `${String(time.getHours()).padStart(2, "0")}:${String(time.getMinutes()).padStart(2, "0")}`;
  return `${day(isoDate(time))}, ${clock}`;
}

export function periodLabel(iso: string, period: string): string {
  const [year, month, date] = iso.split("-").map(Number) as [number, number, number];
  if (period === "year") return String(year);
  if (period === "month") return `${MONTHS_SHORT[month - 1]} ${String(year).slice(2)}`;
  return `${date} ${MONTHS_SHORT[month - 1]}`;
}

export function isoDate(value: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
}

export const today = (): string => isoDate(new Date());

export function fileSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Digits only, for sending; grouping spaces are added again for display. */
export const onlyDigits = (text: string): string => text.replace(/\D/g, "").replace(/^0+(?=\d)/, "").slice(0, 12);
