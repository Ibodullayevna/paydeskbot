export type Role = "ADMIN" | "PRODUCER" | "ARTIST";
export type ServiceType = "WEDDING" | "BIRROV" | "CONCERT" | "PRIVATE" | "OTHER";
export type ServiceStatus =
  | "DRAFT" | "CONFIRMED" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED" | "SETTLEMENT_PENDING" | "SETTLED";
export type ExpenseCategory =
  | "TRANSPORT" | "FOOD" | "MUSICIANS" | "EQUIPMENT" | "HOTEL" | "ADVERTISING" | "OTHER";
export type ExpenseStatus = "PENDING" | "APPROVED" | "REJECTED" | "VOIDED";
export type TransactionType =
  | "INCOME" | "EXPENSE" | "ADMIN_COMMISSION" | "ARTIST_PAYOUT" | "PRODUCER_PAYOUT" | "ADJUSTMENT" | "REFUND";
export type PaidStatus = "PENDING" | "PARTIAL" | "PAID" | "FAILED" | "CANCELLED";
export type Method = "CASH" | "CARD" | "TRANSFER";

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
  can_submit_expenses: boolean;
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
  can_submit_expenses: boolean;
  can_export_reports: boolean;
}

export interface Flow {
  income: string;
  expenses: string;
  net_profit: string;
}

export interface Debt {
  due: string;
  paid: string;
  remaining: string;
  overpaid: string;
}

export type MoneySummary = Flow & Debt & { commission?: string };

interface Profile {
  id: number;
  user_id: number;
  full_name: string;
  phone: string;
  telegram_id: number | null;
  is_active: boolean;
  has_photo: boolean;
  note?: string;
  money: MoneySummary;
}

export interface Artist extends Profile {
  producer: number | null;
  producer_name: string | null;
  artist_percentage?: string;
  producer_percentage?: string;
}

export interface Producer extends Profile {
  default_percentage: string;
  artists: { id: number; full_name: string }[];
}

export interface Service {
  id: number;
  title: string;
  service_type: ServiceType;
  artist: number;
  artist_name: string;
  producer: number | null;
  producer_name: string | null;
  client_name: string;
  client_phone: string;
  address: string;
  event_date: string;
  event_time: string | null;
  agreed_amount: string;
  received: string;
  expense_total: string;
  pending_expenses: string;
  client_payment_status: PaidStatus;
  admin_percentage?: string;
  artist_percentage?: string;
  producer_percentage?: string;
  status: ServiceStatus;
}

export interface ServiceDetail extends Service {
  cancel_reason: string;
  notes?: string;
  attachments: { id: number; name: string; size: number }[];
  transitions: ServiceStatus[];
}

export interface Calculation {
  gross_income: string;
  approved_expenses: string;
  net_profit: string;
  admin_percentage?: string;
  admin_commission?: string;
  distributable_profit?: string;
  artist_percentage?: string;
  artist_share?: string;
  producer_percentage?: string;
  producer_share?: string;
  distributed: boolean;
}

export interface Settlement extends Calculation {
  id: number;
  status: "PENDING" | "APPROVED" | "DISCARDED" | "REVERSED";
  approved_by_name: string | null;
  approved_at: string | null;
  reversed_at: string | null;
  reversal_reason: string;
  created_at: string;
  effective_shares?: Record<Role, string>;
  adjustments?: { id: number; from_party: Role; to_party: Role; amount: string; reason: string; created_at: string }[];
}

export interface Expense {
  id: number;
  service: number;
  service_title: string;
  artist_name: string;
  title: string;
  category: ExpenseCategory;
  amount: string;
  spent_on: string;
  note: string;
  status: ExpenseStatus;
  has_receipt: boolean;
  submitted_by: number;
  submitted_by_name: string;
  decided_by_name: string | null;
  decision_reason: string;
}

export interface Transaction {
  id: number;
  type: TransactionType;
  amount: string;
  cash_delta: string;
  party: Role | "";
  service: number;
  service_title: string;
  artist_name: string;
  reverses: number | null;
  is_reversed: boolean;
  method: Method | "";
  note: string;
  occurred_on: string;
  created_by_name: string;
  created_at: string;
}

export interface Payable {
  id: number;
  party: "ARTIST" | "PRODUCER";
  service: number;
  service_title: string;
  event_date: string;
  beneficiary: string;
  amount: string;
  paid_amount: string;
  remaining: string;
  status: PaidStatus;
}

export interface Payment {
  id: number;
  payable: Payable;
  amount: string;
  method: Method;
  status: PaidStatus;
  status_reason: string;
  paid_on: string;
  note: string;
}

export interface Dashboard {
  totals: MoneySummary;
  today_income: string;
  month_income: string;
  monthly: (Flow & { period: string })[];
  by_type: (Flow & { service_type: ServiceType })[];
  by_artist?: (Flow & { id: number; name: string })[];
  recent_services: Service[];
  recent_transactions: Transaction[];
  artists_due?: Debt;
  producers_due?: Debt;
  pending_expenses?: number;
  pending_settlements?: number;
}

export interface Report {
  date_from: string;
  date_to: string;
  period: string;
  totals: Flow & { commission?: string };
  series: (Flow & { period: string })[];
  by_category: { category: ExpenseCategory; expenses: string }[];
  by_type: (Flow & { service_type: ServiceType })[];
  by_artist: (Flow & { id: number; name: string })[];
  by_producer?: (Flow & { id: number; name: string })[];
  debts: Debt;
  unpaid: { service_id: number; service: string; party: Role; name: string; remaining: string }[];
  client_debts?: { service_id: number; service: string; client: string; remaining: string }[];
  services: { count: number; by_status: { status: ServiceStatus; count: number; agreed: string }[] };
}

export interface Notice {
  id: number;
  kind: string;
  text: string;
  service: number | null;
  created_at: string;
  read_at: string | null;
}

export interface AuditEntry {
  id: number;
  user_name: string | null;
  source: string;
  action: string;
  object_type: string;
  object_label: string;
  old_values: Record<string, unknown>;
  new_values: Record<string, unknown>;
  ip: string | null;
  created_at: string;
}
