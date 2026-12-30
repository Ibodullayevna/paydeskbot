/** Shapes of API answers. Money is always a decimal string. */
export type Role = "ADMIN" | "MANAGER" | "PRODUCER" | "ARTIST";
export type Currency = "UZS" | "USD";
export type Party = "ARTIST" | "PRODUCER" | "ADMIN";
export type LineKind = "INCOME" | "MUSICIANS" | "CAR" | "OTHER";
export type Category = "CLIP" | "SONG" | "STUDIO" | "ADVERTISING" | "CLOTHES" | "TRANSPORT" | "INSTRUMENTS" | "OTHER";
export type EntryKind = "SHARE" | "WITHDRAWAL" | "CORRECTION" | "SHORTAGE" | "SURPLUS";
export type MessageStatus = "SAVED" | "WAITING" | "UNCLEAR" | "FAILED" | "DISMISSED";
export type SendStatus = "PENDING" | "SENT" | "FAILED";
export type Target = "GROUP" | "ARTIST" | "PRODUCER";
export type Period = "day" | "week" | "month" | "year";

export interface Page<T> {
  count: number;
  next: string | null;
  results: T[];
}

export interface Me {
  id: number;
  full_name: string;
  phone: string;
  role: Role;
  telegram_id: number | null;
  username: string | null;
  is_owner: boolean;
  can_export_reports: boolean;
  telegram_notifications: boolean;
  totp_enabled: boolean;
  artist_id: number | null;
  producer_id: number | null;
}

export interface Account {
  id: number;
  full_name: string;
  phone: string;
  role: Role;
  telegram_id: number | null;
  is_active: boolean;
  is_owner: boolean;
  can_export_reports: boolean;
  artists: string[];
}

export interface PersonRef {
  id: number;
  full_name: string;
}

interface Profile {
  id: number;
  user_id: number;
  full_name: string;
  phone: string;
  telegram_id: number | null;
  is_active: boolean;
  has_photo: boolean;
  note?: string;
}

export interface Balance {
  party: Party;
  currency: Currency;
  balance: string;
}

export interface Artist extends Profile {
  producer: number | null;
  producer_name: string | null;
  artist_percentage?: string;
  producer_percentage?: string;
  group: string | null;
  admins: PersonRef[];
  balances?: Balance[];
}

export interface Producer extends Profile {
  default_percentage: string;
  artists: PersonRef[];
}

interface Recorded {
  id: number;
  day: string;
  artist: number;
  artist_name: string;
  created_by: string | null;
  created_at: string;
  voided_at: string | null;
  voided_by: string | null;
  void_reason: string;
}

export interface Line {
  kind: LineKind;
  label: string;
  amount: string;
  currency: Currency;
}

export interface Order extends Recorded {
  title: string;
  lines: Line[];
  totals: Partial<Record<Currency, { income: string; spent: string; net: string }>>;
  admin_percentage: string;
  artist_percentage?: string;
  message_text: string | null;
}

export interface Cost extends Recorded {
  category: Category;
  amount: string;
  currency: Currency;
  note: string;
}

export interface Withdrawal extends Recorded {
  party: Party;
  amount: string;
  currency: Currency;
  note: string;
  is_debt: boolean;
}

export interface Receipt extends Recorded {
  currency: Currency;
  expected: string;
  actual: string;
  difference: string;
  note: string;
  handed_by: string | null;
}

export interface Entry {
  id: number;
  day: string;
  kind: EntryKind;
  artist: number;
  artist_name: string;
  party: Party | null;
  currency: Currency;
  amount: string;
  note: string;
  created_by: string | null;
  created_at: string;
}

export interface Delivery {
  id: number;
  version: number | null;
  artist_name: string | null;
  target: Target;
  name: string;
  status: SendStatus;
  attempts: number;
  can_retry: boolean;
  error: string;
  sent_at: string | null;
  created_at: string;
}

export interface DayArtist {
  id: number;
  name: string;
  orders: number;
  admins: PersonRef[];
  due: { currency: Currency; amount: string }[];
}

export interface DayData {
  date: string;
  status: "OPEN" | "CLOSED";
  version: number;
  closed_at: string | null;
  closed_by: string | null;
  unresolved: number;
  artists: DayArtist[];
  receipts: Receipt[];
  deliveries?: Delivery[];
}

/** Figures of a report. Names missing from the data are hidden from the signed-in role. */
export type Figures = Record<string, string> & { orders: number };
export type ByCurrency<T> = Partial<Record<Currency, T>>;

export interface DayReport {
  version: number;
  artist: number;
  artist_name: string;
  data: ByCurrency<Figures>;
  created_at: string;
}

export interface SeriesRow {
  period: string;
  income: string;
  spent: string;
  net: string;
}

export interface Report {
  date_from: string;
  date_to: string;
  period: Period;
  orders: number;
  totals: ByCurrency<Figures>;
  artists: { id: number; name: string; producer: string | null; orders: number; currencies: ByCurrency<Figures> }[];
  series: ByCurrency<SeriesRow[]>;
}

interface DashboardPeriod {
  orders: number;
  totals: ByCurrency<Figures>;
}

export interface Dashboard {
  date: string;
  artists: number;
  producers: number;
  today: DashboardPeriod;
  week: DashboardPeriod;
  month: DashboardPeriod;
  outstanding: ByCurrency<{ amount: string; days: string[] }>;
  balances?: ByCurrency<Record<Party, string>>;
  unresolved?: number;
  series: ByCurrency<SeriesRow[]>;
}

export interface Group {
  id: number;
  title: string;
  chat_id: number;
  artist: number | null;
  artist_name: string | null;
  is_member: boolean;
  is_admin: boolean;
}

export interface GroupMessage {
  id: number;
  day: string;
  sent_at: string;
  artist: number;
  artist_name: string | null;
  sender_name: string | null;
  group_title: string;
  text: string;
  status: MessageStatus;
  problem: string;
  has_error: boolean;
}

export interface Notice {
  id: number;
  kind: string;
  text: string;
  created_at: string;
  read_at: string | null;
}

export interface AuditEntry {
  id: number;
  user_name: string | null;
  source: string;
  action: string;
  object_label: string;
  old_values: Record<string, unknown>;
  new_values: Record<string, unknown>;
  ip: string | null;
  created_at: string;
}
