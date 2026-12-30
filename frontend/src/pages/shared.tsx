import { type ReactNode, useState } from "react";
import { useMe } from "../lib/auth";
import { byCurrency, isoDate, moment, money, today } from "../lib/format";
import { CURRENCIES, LINE_KINDS, STATEMENT } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import type { Artist, ByCurrency, Currency, Figures, Order, Page } from "../lib/types";
import { Amounts, Badge, Button, Confirm, cx, FilterSelect, Money, Row, useToast } from "../ui/kit";
import { day } from "../lib/format";

export const currenciesOf = <T,>(values: ByCurrency<T>) => (Object.entries(values) as [Currency, T][]).sort(([a], [b]) => byCurrency(a, b));

/** One figure of a report in every currency. */
export const pick = (totals: ByCurrency<Figures>, name: string): ByCurrency<string> =>
  Object.fromEntries(currenciesOf(totals).map(([currency, figures]) => [currency, figures[name] ?? "0"]));

export function useArtists(enabled = true) {
  const { data } = useGet<Page<Artist>>("artists", { page_size: 100, active: "true" }, enabled);
  return data?.results ?? [];
}

/** Artist filter; pointless for a singer, who sees only themselves. */
export function ArtistFilter({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const me = useMe();
  const artists = useArtists(me.role !== "ARTIST");
  if (me.role === "ARTIST" || artists.length < 2) return null;
  return <FilterSelect label="Barcha xonandalar" value={value} onChange={onChange} items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />;
}

export interface Range {
  from: string;
  to: string;
}

export const ALL_TIME: Range = { from: "", to: "" };

export function presets(): ({ label: string } & Range)[] {
  const now = new Date();
  const [year, month] = [now.getFullYear(), now.getMonth()];
  const monday = new Date(year, month, now.getDate() - ((now.getDay() + 6) % 7));
  return [
    { label: "Barcha vaqt", ...ALL_TIME },
    { label: "Bugun", from: today(), to: today() },
    { label: "Bu hafta", from: isoDate(monday), to: today() },
    { label: "Bu oy", from: isoDate(new Date(year, month, 1)), to: today() },
    { label: "O'tgan oy", from: isoDate(new Date(year, month - 1, 1)), to: isoDate(new Date(year, month, 0)) },
  ];
}

export const thisMonth = (): Range => {
  const { from, to } = presets()[3] as Range;
  return { from, to };
};

export function Presets({ range, onChange }: { range: Range; onChange: (range: Range) => void }) {
  return (
    <div className="flex gap-2 overflow-x-auto pb-1">
      {presets().map((item) => {
        const current = range.from === item.from && range.to === item.to;
        return (
          <button key={item.label} type="button" aria-pressed={current} onClick={() => onChange({ from: item.from, to: item.to })}
            className={cx("min-h-10 shrink-0 rounded-lg border px-3 text-sm font-medium", current ? "border-accent bg-accent-soft text-accent" : "border-line bg-surface hover:bg-sunken")}>
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

/** A report as an account statement, with one column for each currency. */
export function Statement({ data }: { data: ByCurrency<Figures> }) {
  const columns = currenciesOf(data);
  if (!columns.length) return <p className="py-4 text-center text-sm text-muted">Bu davrda operatsiya yo'q.</p>;
  const rows = STATEMENT.filter(({ name, always }) =>
    columns.every(([, figures]) => figures[name] !== undefined) && (always || columns.some(([, figures]) => /[1-9]/.test(figures[name] ?? ""))));
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        {columns.length > 1 && (
          <thead><tr><td />{columns.map(([currency]) => <th key={currency} scope="col" className="pb-1 pl-4 text-right text-sm font-medium text-muted">{CURRENCIES[currency]}</th>)}</tr></thead>
        )}
        <tbody>
          {rows.map(({ name, label, strong, gap }, index) => (
            <tr key={name} className={cx(strong && "font-bold", gap && index > 0 && "border-t border-line")}>
              <th scope="row" className={cx("py-1.5 text-left", strong ? "font-bold" : "font-normal")}>{label}</th>
              {columns.map(([currency, figures]) => <td key={currency} className="py-1.5 pl-4 text-right"><Money value={figures[name] ?? "0"} currency={currency} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function OrderRow({ order, onClick }: { order: Order; onClick: () => void }) {
  const spent = order.lines.filter((line) => line.kind !== "INCOME").map((line) => `${line.label || LINE_KINDS[line.kind]} ${money(line.amount, line.currency)}`);
  const net = Object.fromEntries(currenciesOf(order.totals).map(([currency, totals]) => [currency, totals.net]));
  return (
    <Row onClick={onClick} title={order.title ? `${order.artist_name}: ${order.title}` : order.artist_name}
      note={[day(order.day), ...spent].join(" · ")}
      value={<span className={cx("block text-right", order.voided_at && "line-through")}><Amounts values={net} /></span>}
      aside={order.voided_at ? <Badge tone="neutral" label="Bekor qilingan" /> : <span className="text-xs text-muted">qolgan summa</span>} />
  );
}

/** Who recorded something, when, and why it was cancelled. */
export function Trail({ record, children }: { record: { created_by: string | null; created_at: string; voided_at: string | null; voided_by: string | null; void_reason: string }; children?: ReactNode }) {
  return (
    <div className="mt-3 text-sm text-muted">
      <p>Kiritdi: {record.created_by ?? "Tizim"}, {moment(record.created_at)}</p>
      {record.voided_at && <p className="text-bad">Bekor qildi: {record.voided_by}, {moment(record.voided_at)}. Sabab: {record.void_reason}</p>}
      {children}
    </div>
  );
}

/** Cancels a record with a reason. Nothing is deleted. */
export function VoidButton({ path, what, onDone }: { path: string; what: string; onDone: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const run = useChange(() => { toast("Bekor qilindi"); onDone(); });
  return (
    <>
      <Button kind="danger" onClick={() => setAsking(true)}>Bekor qilish</Button>
      {asking && (
        <Confirm title={`${what}: bekor qilish`} text="Yozuv o'chirilmaydi, tarixda “bekor qilingan” deb qoladi. Balanslar qayta hisoblanadi." submit="Bekor qilish" danger reason="Sabab"
          busy={run.isPending} error={run.error} onConfirm={(reason) => run.mutate({ path, body: { reason } })} onClose={() => setAsking(false)} />
      )}
    </>
  );
}
