import { Download, Send } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { TimeChart } from "../charts/charts";
import { useMe } from "../lib/auth";
import { periodLabel } from "../lib/format";
import { CURRENCIES, TARGETS } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import { openFile } from "../lib/telegram";
import type { Delivery, Period, Report } from "../lib/types";
import { Amounts, Button, Card, Check, DateRange, Dialog, Empty, Form, PageHead, Ready, Row, Rows, SelectField, Stat, Tabs, useToast } from "../ui/kit";
import { Deliveries } from "./Day";
import { ArtistFilter, currenciesOf, pick, Presets, type Range, Statement, thisMonth, useArtists } from "./shared";

type Query = Record<string, string | null>;

export function Reports() {
  const me = useMe();
  const admin = me.role === "ADMIN";
  const [params, setParams] = useSearchParams();
  const artist = params.get("artist") ?? "";
  const [range, setRange] = useState<Range>(thisMonth);
  const [period, setPeriod] = useState<Period>("day");
  const [sending, setSending] = useState(false);
  const filters: Query = { date_from: range.from, date_to: range.to, period, artist };
  const query = useGet<Report>("reports", filters);
  const failed = useGet<Delivery[]>("deliveries", {}, admin);
  const body = Object.fromEntries(Object.entries(filters).filter(([, value]) => value));
  return (
    <>
      <PageHead title="Hisobotlar" action={(
        <div className="flex flex-wrap gap-2">
          {(admin || me.can_export_reports) && <Export body={body} />}
          {admin && <Button onClick={() => setSending(true)}><Send size={17} aria-hidden /> Telegramga</Button>}
        </div>
      )} />
      <div className="mb-4 space-y-2">
        <Presets range={range} onChange={setRange} />
        <div className="flex flex-wrap gap-2">
          <DateRange from={range.from} to={range.to} onChange={(from, to) => setRange({ from, to })} />
          <ArtistFilter value={artist} onChange={(value) => setParams(value ? { artist: value } : {})} />
        </div>
        <Tabs label="Guruhlash" value={period} onChange={setPeriod} items={[{ value: "day", label: "Kunlik" }, { value: "week", label: "Haftalik" }, { value: "month", label: "Oylik" }, { value: "year", label: "Yillik" }]} />
      </div>
      {query.error && query.data && <p role="alert" className="mb-3 text-sm text-bad">{query.error.message}</p>}
      <div className="space-y-4">
        <Ready query={query}>{(report) => <Body report={report} />}</Ready>
        {Boolean(failed.data?.length) && <Card title="Yetib bormagan hisobotlar" flush><Deliveries items={failed.data ?? []} /></Card>}
      </div>
      {sending && <SendDialog body={body} artist={artist} onClose={() => setSending(false)} />}
    </>
  );
}

function Export({ body }: { body: object }) {
  const toast = useToast();
  const run = useChange<{ path: string; name: string }>((result) => openFile(result.path, result.name));
  const go = (format: string) => run.mutate({ path: "reports/export", body: { ...body, format } }, { onError: (error) => toast(error.message) });
  return (
    <>
      <Button disabled={run.isPending} onClick={() => go("pdf")}><Download size={17} aria-hidden /> PDF</Button>
      <Button disabled={run.isPending} onClick={() => go("xlsx")}><Download size={17} aria-hidden /> Excel</Button>
    </>
  );
}

function SendDialog({ body, artist, onClose }: { body: object; artist: string; onClose: () => void }) {
  const toast = useToast();
  const artists = useArtists();
  const run = useChange<{ queued: number }>(() => { toast("Hisobot navbatga qo'yildi"); onClose(); });
  return (
    <Dialog title="Hisobotni Telegramga yuborish" onClose={onClose}>
      <Form error={run.error} busy={run.isPending} submit="Yuborish" onSubmit={(values) => run.mutate({ path: "reports/send", body: { ...body, artist: values.artist, targets: Object.keys(TARGETS).filter((name) => values[name] === "on") } })}>
        <p className="text-sm text-muted">Tanlangan davr hisoboti yuboriladi. Har bir xonandaning hisoboti faqat o'z guruhiga boradi.</p>
        <SelectField key={artists.length} label="Xonanda" name="artist" defaultValue={artist} items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />
        <fieldset><legend className="text-sm font-medium">Kimga</legend>
          <Check name="GROUP" label="Xonandaning guruhiga" defaultChecked />
          <Check name="ARTIST" label="Xonandaning shaxsiy chatiga" />
          <Check name="PRODUCER" label="Produserga" />
        </fieldset>
      </Form>
    </Dialog>
  );
}

function Body({ report }: { report: Report }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!report.artists.length) return <Card><Empty title="Bu davrda operatsiya yo'q" hint="Boshqa sana oralig'ini tanlang." /></Card>;
  const chosen = report.artists.find((item) => item.id === open);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="To'ylar" text={`${report.orders} ta`} />
        <Stat label="Jami kirim" values={pick(report.totals, "income")} />
        <Stat label="To'y xarajatlari" values={pick(report.totals, "spent")} />
        <Stat label="Sof summa" values={pick(report.totals, "net")} />
      </div>
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        <Card title={report.artists.length > 1 ? "Jami hisobot" : report.artists[0]?.name}><Statement data={report.totals} /></Card>
        <div className="space-y-4">
          <SeriesCharts series={report.series} period={report.period} />
          {report.artists.length > 1 && (
            <Card title="Xonandalar" flush>
              <Rows>{report.artists.map((item) => <Row key={item.id} onClick={() => setOpen(item.id)} title={item.name} note={`${item.orders} ta to'y`} value={<Amounts values={pick(item.currencies, "net")} />} aside={<span className="text-xs text-muted">sof summa</span>} />)}</Rows>
            </Card>
          )}
        </div>
      </div>
      {chosen && <Dialog title={chosen.name} onClose={() => setOpen(null)}><Statement data={chosen.currencies} /></Dialog>}
    </>
  );
}

/** One chart per currency: amounts in different currencies never share an axis. */
export function SeriesCharts({ series, period }: { series: Report["series"]; period: Period }) {
  return (
    <>
      {currenciesOf(series).filter(([, rows]) => rows.some((row) => /[1-9]/.test(row.income + row.spent))).map(([currency, rows]) => (
        <Card key={currency} title={`Kirim va to'y xarajatlari, ${CURRENCIES[currency].toLowerCase()}`}>
          <TimeChart kind="columns" currency={currency} title={`Kirim va xarajat, ${CURRENCIES[currency]}`} labels={rows.map((row) => periodLabel(row.period, period))} series={[
            { label: "Kirim", color: "var(--series-1)", values: rows.map((row) => row.income) },
            { label: "To'y xarajatlari", color: "var(--series-2)", values: rows.map((row) => row.spent) },
          ]} />
        </Card>
      ))}
    </>
  );
}
