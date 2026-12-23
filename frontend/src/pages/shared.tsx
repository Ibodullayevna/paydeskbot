import type { ReactNode } from "react";
import { isNegative, percent, today } from "../lib/format";
import { CATEGORIES, EXPENSE_STATUS, METHODS, options, PAID_STATUS, SERVICE_STATUS, SERVICE_TYPES, TRANSACTION_TYPES } from "../lib/labels";
import { day, uzs } from "../lib/format";
import { useGet } from "../lib/query";
import type { Artist, Calculation, Expense, Page, PaidStatus, Role, Service, Transaction } from "../lib/types";
import { Badge, cx, Money, MoneyField, Row, SelectField, TextField } from "../ui/kit";

export function ServiceRow({ service }: { service: Service }) {
  return (
    <Row to={`/services/${service.id}`} title={service.title} value={uzs(service.agreed_amount)}
      note={`${day(service.event_date)} · ${SERVICE_TYPES[service.service_type]} · ${service.artist_name}`}
      aside={<Badge {...SERVICE_STATUS[service.status]} />} />
  );
}

export function TransactionRow({ entry, onClick, hideService }: { entry: Transaction; onClick?: () => void; hideService?: boolean }) {
  const cash = entry.cash_delta;
  const moved = /[1-9]/.test(cash);
  const text = uzs(moved ? cash : entry.amount);
  return (
    <Row onClick={onClick} title={entry.reverses ? `${TRANSACTION_TYPES[entry.type]}: storno` : TRANSACTION_TYPES[entry.type]}
      note={[day(entry.occurred_on), !hideService && entry.service_title, entry.method && METHODS[entry.method], entry.note].filter(Boolean).join(" · ")}
      value={<span className={cx(moved && !isNegative(cash) && "text-good", entry.is_reversed && "line-through")}>{moved && !isNegative(cash) ? `+${text}` : text}</span>} />
  );
}

export const ExpenseRow = ({ expense, onClick, hideService }: { expense: Expense; onClick: () => void; hideService?: boolean }) => (
  <Row onClick={onClick} title={expense.title} value={uzs(expense.amount)}
    note={[day(expense.spent_on), expense.title !== CATEGORIES[expense.category] && CATEGORIES[expense.category], !hideService && expense.service_title].filter(Boolean).join(" · ")}
    aside={<Badge {...EXPENSE_STATUS[expense.status]} />} />
);

export const PaidBadge = ({ status }: { status: PaidStatus }) => <Badge {...PAID_STATUS[status]} />;

/**
 * The calculation as an account statement: income, less expenses, equals net profit, then who receives it.
 * Lines hidden from the signed-in role are simply absent from the data.
 */
export function Statement({ data, role }: { data: Calculation; role: Role }) {
  const shares: [Role, string, string | undefined, string | undefined][] = [
    ["ADMIN", "Administrator komissiyasi", data.admin_percentage, data.admin_commission],
    ["ARTIST", role === "ARTIST" ? "Sizning ulushingiz" : "San'atkor ulushi", data.artist_percentage, data.artist_share],
    ["PRODUCER", role === "PRODUCER" ? "Sizning ulushingiz" : "Produser ulushi", data.producer_percentage, data.producer_share],
  ];
  return (
    <div>
      <Line label="Haqiqiy tushum" value={data.gross_income} />
      <Line label="Tasdiqlangan xarajatlar" value={data.approved_expenses} sign="−" />
      <Line label="Sof foyda" value={data.net_profit} strong />
      {data.distributed ? shares.map(([party, label, rate, amount]) => amount !== undefined && rate !== undefined && !(party === "PRODUCER" && Number(rate) === 0) && (
        <div key={party}>
          <Line label={<>{label} <span className="text-muted">{percent(rate)}</span></>} value={amount} highlight={party === role && role !== "ADMIN"} />
          {party === "ADMIN" && data.distributable_profit && <Line label="Taqsimlanadigan mablag'" value={data.distributable_profit} strong />}
        </div>
      )) : <p className="pt-3 text-sm text-muted">Sof foyda bo'lmagani uchun taqsimot qilinmaydi.</p>}
    </div>
  );
}

function Line({ label, value, sign, strong, highlight }: { label: ReactNode; value: string; sign?: string; strong?: boolean; highlight?: boolean }) {
  return (
    <div className={cx("flex items-baseline justify-between gap-4 py-2", strong && "border-t border-line font-bold", highlight && "font-bold text-accent")}>
      <span>{label}</span>
      <span className="money">{sign && /[1-9]/.test(value) && `${sign} `}<Money value={value} /></span>
    </div>
  );
}

/** Amount, method and date: the same three questions for income, refunds and payouts. */
export function MoneyInputs({ dateName, initial, hint }: { dateName: string; initial?: string; hint?: string }) {
  return (
    <>
      <MoneyField label="Summa, UZS" name="amount" initial={initial} hint={hint} autoFocus required />
      <div className="grid grid-cols-2 gap-3">
        <SelectField label="Usul" name="method" items={options(METHODS)} />
        <TextField label="Sana" name={dateName} type="date" defaultValue={today()} max={today()} required />
      </div>
      <TextField label="Izoh (ixtiyoriy)" name="note" maxLength={300} />
    </>
  );
}

export function useArtists(enabled = true) {
  const { data } = useGet<Page<Artist>>("artists", { page_size: 100, active: "true" }, enabled);
  return data?.results ?? [];
}
