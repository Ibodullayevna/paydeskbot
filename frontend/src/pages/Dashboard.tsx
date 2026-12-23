import { Plus } from "lucide-react";
import { Link } from "react-router";
import { RankChart, TimeChart } from "../charts/charts";
import { useMe } from "../lib/auth";
import { isPositive, periodLabel, uzs } from "../lib/format";
import { SERVICE_TYPES } from "../lib/labels";
import { useGet } from "../lib/query";
import type { Dashboard as Data } from "../lib/types";
import { buttonClass, Card, Empty, Money, PageHead, Ready, Row, Rows, Stat } from "../ui/kit";
import { ServiceRow, TransactionRow } from "./shared";

export function Dashboard() {
  const me = useMe();
  const query = useGet<Data>("dashboard");
  return (
    <>
      <PageHead title={me.role === "ADMIN" ? "Umumiy holat" : `Salom, ${me.full_name.split(" ")[0]}`}
        action={me.role === "ADMIN" && <Link to="/services/new" className={buttonClass("primary")}><Plus size={18} aria-hidden /> Yangi xizmat</Link>} />
      <Ready query={query}>
        {(data) => (
          <div className="space-y-4">
            {me.role === "ADMIN" ? <AdminNumbers data={data} /> : <OwnNumbers data={data} />}
            <Charts data={data} />
            <div className="grid gap-4 lg:grid-cols-2">
              <Card title="So'nggi xizmatlar" flush action={<More to="/services" />}>
                {data.recent_services.length ? <Rows>{data.recent_services.map((item) => <ServiceRow key={item.id} service={item} />)}</Rows>
                  : <Empty title="Hozircha xizmat yo'q" />}
              </Card>
              <Card title="So'nggi tranzaksiyalar" flush action={<More to="/transactions" />}>
                {data.recent_transactions.length ? <Rows>{data.recent_transactions.map((item) => <TransactionRow key={item.id} entry={item} />)}</Rows>
                  : <Empty title="Hozircha pul harakati yo'q" />}
              </Card>
            </div>
          </div>
        )}
      </Ready>
    </>
  );
}

const More = ({ to }: { to: string }) => <Link to={to} className="py-2 text-sm font-semibold text-accent">Barchasi</Link>;

function AdminNumbers({ data }: { data: Data }) {
  const { totals } = data;
  return (
    <>
      <section className="rounded-xl border border-line bg-surface p-4 lg:p-5">
        <div className="lg:flex lg:items-end lg:justify-between">
          <div>
            <p className="text-sm text-muted">Sof foyda</p>
            <Money value={totals.net_profit} className="block text-3xl font-bold lg:text-4xl" />
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 lg:mt-0 lg:grid-cols-3 lg:gap-x-10">
            {([["Umumiy tushum", totals.income], ["Umumiy xarajat", totals.expenses], ["Komissiya", totals.commission ?? "0"]] as const).map(([label, value]) => (
              <div key={label}><dt className="text-sm text-muted">{label}</dt><dd className="font-bold"><Money value={value} /></dd></div>
            ))}
          </dl>
        </div>
      </section>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Bugungi tushum" value={data.today_income} />
        <Stat label="Oylik tushum" value={data.month_income} />
        <Stat label="San'atkorlarga to'lanmagan" value={data.artists_due?.remaining ?? "0"} to="/finance" />
        <Stat label="Produserlarga to'lanmagan" value={data.producers_due?.remaining ?? "0"} to="/finance" />
      </div>
      {Boolean(data.pending_expenses || data.pending_settlements) && (
        <Card title="Sizni kutayotgan ishlar" flush>
          <Rows>
            {Boolean(data.pending_expenses) && <Row to="/expenses?status=PENDING" title="Xarajatlarni tasdiqlash" value={`${data.pending_expenses} ta`} />}
            {Boolean(data.pending_settlements) && <Row to="/services?status=SETTLEMENT_PENDING" title="Hisob-kitoblarni tasdiqlash" value={`${data.pending_settlements} ta`} />}
          </Rows>
        </Card>
      )}
    </>
  );
}

function OwnNumbers({ data }: { data: Data }) {
  const { totals } = data;
  return (
    <>
      <section className="rounded-xl border border-line bg-surface p-4 lg:p-5">
        <p className="text-sm text-muted">Olishim kerak</p>
        <Money value={totals.remaining} className="block text-3xl font-bold lg:text-4xl" />
        <p className="mt-2 text-sm text-muted">Jami ulushim <span className="money font-semibold text-ink">{uzs(totals.due)}</span>, shundan to'langani <span className="money font-semibold text-ink">{uzs(totals.paid)}</span></p>
        {isPositive(totals.overpaid) && <p className="mt-1 text-sm text-warn">Ortiqcha to'langan: {uzs(totals.overpaid)}</p>}
      </section>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Oylik tushum" value={data.month_income} />
        <Stat label="Umumiy tushum" value={totals.income} />
        <Stat label="Xarajatlar" value={totals.expenses} />
        <Stat label="Sof foyda" value={totals.net_profit} />
      </div>
    </>
  );
}

function Charts({ data }: { data: Data }) {
  if (!data.monthly.some((row) => /[1-9]/.test(row.income + row.expenses))) return null;
  const labels = data.monthly.map((row) => periodLabel(row.period, "month"));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Oylik daromad va xarajat">
        <TimeChart kind="columns" title="Oylik daromad va xarajat" labels={labels} series={[
          { label: "Daromad", color: "var(--series-1)", values: data.monthly.map((row) => row.income) },
          { label: "Xarajat", color: "var(--series-2)", values: data.monthly.map((row) => row.expenses) },
        ]} />
      </Card>
      <Card title="Sof foyda dinamikasi">
        <TimeChart kind="line" title="Sof foyda dinamikasi" labels={labels} series={[
          { label: "Sof foyda", color: "var(--series-3)", values: data.monthly.map((row) => row.net_profit) },
        ]} />
      </Card>
      {Boolean(data.by_artist?.length) && (
        <Card title="San'atkorlar bo'yicha daromad">
          <RankChart title="San'atkorlar bo'yicha daromad" rows={(data.by_artist ?? []).map((row) => ({ label: row.name, value: row.income }))} />
        </Card>
      )}
      <Card title="Xizmat turlari bo'yicha daromad">
        <RankChart title="Xizmat turlari bo'yicha daromad" rows={data.by_type.map((row) => ({ label: SERVICE_TYPES[row.service_type], value: row.income }))} />
      </Card>
    </div>
  );
}
