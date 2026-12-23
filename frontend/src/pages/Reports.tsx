import { Download, Send } from "lucide-react";
import { useState } from "react";
import { RankChart, TimeChart } from "../charts/charts";
import { useMe } from "../lib/auth";
import { isoDate, periodLabel, today, uzs } from "../lib/format";
import { CATEGORIES, SERVICE_STATUS, SERVICE_TYPES } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import { openFile } from "../lib/telegram";
import type { Page, Producer, Report } from "../lib/types";
import { Button, Card, cx, DateRange, Empty, FilterSelect, PageHead, Ready, Row, Rows, Stat, Tabs, useToast } from "../ui/kit";
import { useArtists } from "./shared";

type Period = "day" | "week" | "month" | "year";

function presets(): { label: string; from: string; to: string; period: Period }[] {
  const now = new Date();
  const [year, month] = [now.getFullYear(), now.getMonth()];
  const monday = new Date(year, month, now.getDate() - ((now.getDay() + 6) % 7));
  return [
    { label: "Bugun", from: today(), to: today(), period: "day" },
    { label: "Bu hafta", from: isoDate(monday), to: today(), period: "day" },
    { label: "Bu oy", from: isoDate(new Date(year, month, 1)), to: today(), period: "day" },
    { label: "O'tgan oy", from: isoDate(new Date(year, month - 1, 1)), to: isoDate(new Date(year, month, 0)), period: "day" },
    { label: "Bu yil", from: `${year}-01-01`, to: today(), period: "month" },
  ];
}

export function Reports() {
  const me = useMe();
  const admin = me.role === "ADMIN";
  const [range, setRange] = useState(() => presets()[4] as { from: string; to: string });
  const [period, setPeriod] = useState<Period>("month");
  const [artist, setArtist] = useState("");
  const [producer, setProducer] = useState("");
  const artists = useArtists(me.role !== "ARTIST");
  const producers = useGet<Page<Producer>>("producers", { page_size: 100 }, admin);
  const params = { date_from: range.from, date_to: range.to, period, artist, producer };
  const query = useGet<Report>("reports", params, Boolean(range.from && range.to));
  return (
    <>
      <PageHead title="Hisobotlar" action={(admin || me.can_export_reports) && <Export params={params} linked={me.telegram_id !== null} />} />
      <div className="mb-4 space-y-2">
        <div className="flex gap-2 overflow-x-auto pb-1">
          {presets().map((item) => (
            <button key={item.label} type="button" aria-pressed={range.from === item.from && range.to === item.to} onClick={() => { setRange(item); setPeriod(item.period); }}
              className={cx("min-h-10 shrink-0 rounded-lg border px-3 text-sm font-medium", range.from === item.from && range.to === item.to ? "border-accent bg-accent-soft text-accent" : "border-line bg-surface hover:bg-sunken")}>
              {item.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <DateRange from={range.from} to={range.to} onChange={(from, to) => setRange({ from, to })} />
          {me.role !== "ARTIST" && <FilterSelect label="Barcha san'atkorlar" value={artist} onChange={setArtist} items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />}
          {admin && <FilterSelect label="Barcha produserlar" value={producer} onChange={setProducer} items={(producers.data?.results ?? []).map((item) => ({ value: item.id, label: item.full_name }))} />}
        </div>
        <Tabs label="Guruhlash" value={period} onChange={setPeriod} items={[{ value: "day", label: "Kunlik" }, { value: "week", label: "Haftalik" }, { value: "month", label: "Oylik" }, { value: "year", label: "Yillik" }]} />
      </div>
      {query.error && query.data && <p role="alert" className="mb-3 text-sm text-bad">{query.error.message}</p>}
      <Ready query={query}>{(report) => <Body report={report} admin={admin} />}</Ready>
    </>
  );
}

function Export({ params, linked }: { params: Record<string, string>; linked: boolean }) {
  const toast = useToast();
  const [format, setFormat] = useState<"pdf" | "xlsx">("pdf");
  const run = useChange<{ path?: string; name?: string }>((result) => (result.path ? openFile(result.path, result.name) : toast("Hisobot botga yuborildi")));
  const go = (deliver: "link" | "telegram") => run.mutate({ path: "reports/export", body: { ...params, artist: params.artist || null, producer: params.producer || null, format, deliver } });
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        <Tabs label="Fayl turi" value={format} onChange={setFormat} items={[{ value: "pdf", label: "PDF" }, { value: "xlsx", label: "Excel" }]} />
        <Button busy={run.isPending} onClick={() => go("link")}><Download size={17} aria-hidden /> Yuklab olish</Button>
        {linked && <Button disabled={run.isPending} onClick={() => go("telegram")}><Send size={17} aria-hidden /> Botga yuborish</Button>}
      </div>
      {run.error && <p role="alert" className="mt-2 text-sm text-bad">{run.error.message}</p>}
    </div>
  );
}

function Body({ report, admin }: { report: Report; admin: boolean }) {
  const { totals, debts } = report;
  const quiet = !/[1-9]/.test(totals.income + totals.expenses);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat label="Tushum" value={totals.income} />
        <Stat label="Xarajat" value={totals.expenses} />
        <Stat label="Sof foyda" value={totals.net_profit} />
        {totals.commission !== undefined && <Stat label="Komissiya" value={totals.commission} />}
        <Stat label="To'lanmagan ulushlar (hozir)" value={debts.remaining} to="/finance" />
        <div className="rounded-xl border border-line bg-surface px-4 py-3"><span className="block text-sm text-muted">Xizmatlar soni</span><b className="mt-0.5 block text-lg">{report.services.count}</b></div>
      </div>
      {quiet ? <Card><Empty title="Bu davrda pul harakati yo'q" hint="Boshqa sana oralig'ini tanlang." /></Card> : (
        <>
          <Card title="Tushum va xarajat">
            <TimeChart kind="columns" title="Tushum va xarajat" labels={report.series.map((row) => periodLabel(row.period, report.period))} series={[
              { label: "Tushum", color: "var(--series-1)", values: report.series.map((row) => row.income) },
              { label: "Xarajat", color: "var(--series-2)", values: report.series.map((row) => row.expenses) },
            ]} />
          </Card>
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <Ranking title="San'atkorlar bo'yicha tushum" rows={report.by_artist.map((row) => ({ label: row.name, value: row.income }))} />
            {admin && <Ranking title="Produserlar bo'yicha tushum" rows={(report.by_producer ?? []).map((row) => ({ label: row.name, value: row.income }))} />}
            <Ranking title="Xizmat turlari bo'yicha tushum" rows={report.by_type.map((row) => ({ label: SERVICE_TYPES[row.service_type], value: row.income }))} />
            <Ranking title="Xarajat kategoriyalari" color="var(--series-2)" rows={report.by_category.map((row) => ({ label: CATEGORIES[row.category], value: row.expenses }))} />
          </div>
        </>
      )}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {report.services.by_status.length > 0 && (
          <Card title="Xizmatlar statistikasi" flush>
            <Rows>{report.services.by_status.map((row) => <Row key={row.status} title={SERVICE_STATUS[row.status].label} note={`${row.count} ta`} value={uzs(row.agreed)} />)}</Rows>
          </Card>
        )}
        {report.unpaid.length > 0 && (
          <Card title="To'lanmagan ulushlar" flush>
            <Rows>{report.unpaid.map((row) => <Row key={`${row.service_id}-${row.party}`} to={`/services/${row.service_id}`} title={row.name} note={row.service} value={uzs(row.remaining)} />)}</Rows>
          </Card>
        )}
        {Boolean(report.client_debts?.length) && (
          <Card title="Mijozlar qarzi" flush>
            <Rows>{report.client_debts?.map((row) => <Row key={row.service_id} to={`/services/${row.service_id}`} title={row.service} note={row.client} value={uzs(row.remaining)} />)}</Rows>
          </Card>
        )}
      </div>
    </div>
  );
}

const Ranking = ({ title, rows, color }: { title: string; rows: { label: string; value: string }[]; color?: string }) =>
  rows.length ? <Card title={title}><RankChart title={title} rows={rows} color={color} /></Card> : null;
