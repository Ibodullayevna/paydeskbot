import { CheckCircle2, ChevronLeft, ChevronRight, Lock, Send } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { add, day as dayLabel, isNegative, isoDate, moment, money, negate, today } from "../lib/format";
import { SEND_STATUS, TARGETS } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import type { Currency, DayArtist, DayData, DayReport, Delivery, Receipt } from "../lib/types";
import { Badge, Button, buttonClass, Card, Check, Confirm, cx, Dialog, Empty, Facts, Form, Money, MoneyField, PageHead, Ready, Row, Rows, SelectField, TextField, useToast } from "../ui/kit";
import { Statement, Trail, VoidButton } from "./shared";

interface Due {
  artist: DayArtist;
  currency: Currency;
  amount: string;
}

const shift = (iso: string, days: number) => {
  const [year, month, date] = iso.split("-").map(Number) as [number, number, number];
  return isoDate(new Date(year, month - 1, date + days));
};

export function Day() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const date = params.get("date") ?? today();
  const go = (value: string) => value && value <= today() && setParams({ date: value }, { replace: true });
  const query = useGet<DayData>(`days/${date}`);
  return (
    <>
      <PageHead title="Kun yakuni" note="Adminlar topshirgan pul va kunlik yakuniy hisobot" />
      <div className="mb-4 flex items-center gap-2">
        <Button aria-label="Oldingi kun" onClick={() => go(shift(date, -1))}><ChevronLeft size={18} /></Button>
        <input type="date" aria-label="Kun" value={date} max={today()} onChange={(event) => go(event.target.value)} className="min-h-11 min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 text-base sm:max-w-48" />
        <Button aria-label="Keyingi kun" disabled={date >= today()} onClick={() => go(shift(date, 1))}><ChevronRight size={18} /></Button>
      </div>
      <Ready query={query}>{(data) => <Body key={data.date} data={data} admin={me.role === "ADMIN"} />}</Ready>
    </>
  );
}

function Body({ data, admin }: { data: DayData; admin: boolean }) {
  const [receiving, setReceiving] = useState<Due | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const closed = data.status === "CLOSED";
  const dues = data.artists.flatMap((artist) => artist.due.map((due) => ({ artist, ...due })));
  const active = data.receipts.filter((item) => !item.voided_at);
  return (
    <div className="space-y-4">
      <State data={data} admin={admin} waiting={dues.length} />
      {data.unresolved > 0 && (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p><b>{data.unresolved} ta xabar</b> hisobga olinmagan. Ular aniqlashtirilishi kerak.</p>
            <Link to="/groups?tab=messages" className={buttonClass()}>Ko'rib chiqish</Link>
          </div>
        </Card>
      )}
      <Card title="Topshirilishi kerak" flush>
        {dues.length ? (
          <Rows>
            {dues.map((due) => (
              <Row key={`${due.artist.id}-${due.currency}`} title={due.artist.name} value={money(due.amount, due.currency)}
                note={`${due.artist.orders} ta to'y · ${due.artist.admins.map((item) => item.full_name).join(", ") || "admin biriktirilmagan"}`}
                aside={admin && !closed && <Button kind="primary" onClick={() => setReceiving(due)}>Sanab oldim</Button>} />
            ))}
          </Rows>
        ) : <Empty title={active.length ? "Hamma pul qabul qilingan" : "Bu kunda to'y yozilmagan"} />}
      </Card>
      {data.receipts.length > 0 && (
        <Card title="Qabul qilingan" flush>
          <Rows>
            {data.receipts.map((item) => (
              <Row key={item.id} onClick={() => setReceipt(item)} title={item.artist_name}
                note={[item.handed_by && `Topshirdi: ${item.handed_by}`, item.note].filter(Boolean).join(" · ")}
                value={<span className={cx(item.voided_at && "line-through")}>{money(item.actual, item.currency)}</span>}
                aside={item.voided_at ? <Badge tone="neutral" label="Bekor qilingan" /> : <Difference value={item.difference} currency={item.currency} />} />
            ))}
          </Rows>
        </Card>
      )}
      {data.version > 0 && <FinalReports date={data.date} version={data.version} />}
      {data.deliveries && data.deliveries.length > 0 && <Card title="Telegramga yuborish" flush><Deliveries items={data.deliveries} /></Card>}
      {receiving && <Receive date={data.date} due={receiving} onClose={() => setReceiving(null)} />}
      {receipt && (
        <Dialog title={`${receipt.artist_name}: pul qabul qilish`} onClose={() => setReceipt(null)}>
          <Facts items={[["Kutilgan", money(receipt.expected, receipt.currency)], ["Sanab olingan", money(receipt.actual, receipt.currency)], ["Farq", <Difference key="d" value={receipt.difference} currency={receipt.currency} />], ["Topshirdi", receipt.handed_by], ["Izoh", receipt.note]]} />
          <Trail record={receipt} />
          {admin && !closed && !receipt.voided_at && <div className="mt-4"><VoidButton path={`cash/${receipt.id}/void`} what="Pul qabul qilish" onDone={() => setReceipt(null)} /></div>}
        </Dialog>
      )}
    </div>
  );
}

function Difference({ value, currency }: { value: string; currency: Currency }) {
  if (!/[1-9]/.test(value)) return <Badge tone="good" label="To'liq" />;
  return isNegative(value) ? <Badge tone="bad" label={`Kamomad ${money(negate(value), currency)}`} /> : <Badge tone="warn" label={`Ortiqcha ${money(value, currency)}`} />;
}

function State({ data, admin, waiting }: { data: DayData; admin: boolean; waiting: number }) {
  const toast = useToast();
  const [dialog, setDialog] = useState<"close" | "reopen" | null>(null);
  const run = useChange<DayData>((result) => {
    setDialog(null);
    toast(result.status === "CLOSED" ? "Kun yakunlandi, hisobotlar yuborilmoqda" : "Kun qayta ochildi");
  });
  const open = (name: "close" | "reopen") => { run.reset(); setDialog(name); };
  const closed = data.status === "CLOSED";
  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface p-4">
      <div>
        <p className="flex items-center gap-2 font-semibold">{closed ? <Lock size={18} aria-hidden /> : <CheckCircle2 size={18} className="text-muted" aria-hidden />}{dayLabel(data.date)}: {closed ? "yakunlangan" : "ochiq"}</p>
        <p className="mt-0.5 text-sm text-muted">
          {closed ? `${data.closed_by ?? ""}, ${data.closed_at ? moment(data.closed_at) : ""}. ${data.version}-versiya.`
            : waiting ? "Kunni yakunlash uchun avval hamma pul qabul qilinishi kerak." : data.artists.length ? "Hamma pul qabul qilingan, kunni yakunlash mumkin." : "Hozircha to'y yo'q."}
        </p>
      </div>
      {admin && (closed ? <Button onClick={() => open("reopen")}>Kunni qayta ochish</Button>
        : <Button kind="primary" className="text-left" disabled={waiting > 0} onClick={() => open("close")}><Send size={17} aria-hidden /> Kunni yakunlash va hisobot yuborish</Button>)}
      {dialog === "close" && (
        <Dialog title="Kunni yakunlash" onClose={() => setDialog(null)}>
          <Form error={run.error} busy={run.isPending} submit="Yakunlash va yuborish" onSubmit={(values) => run.mutate({ path: `days/${data.date}/close`, body: { accept_unresolved: values.accept === "on" } })}>
            <p>{dayLabel(data.date)} kuni yopiladi. Har bir xonandaning hisoboti o'z guruhiga va shaxsiy chatiga, produserga esa hamma hisobotlar va umumiy hisobot yuboriladi.</p>
            {data.unresolved > 0 && <Check name="accept" label={`${data.unresolved} ta xabar hisobga olinmasin`} hint="Belgilamasangiz, kun yakunlanmaydi" />}
          </Form>
        </Dialog>
      )}
      {dialog === "reopen" && (
        <Confirm title="Kunni qayta ochish" text="Yuborilgan hisobot tarixda qoladi. Tuzatishdan keyin kunni qayta yakunlasangiz, yangi versiya yuboriladi." submit="Qayta ochish" reason="Sabab"
          busy={run.isPending} error={run.error} onConfirm={(reason) => run.mutate({ path: `days/${data.date}/reopen`, body: { reason } })} onClose={() => setDialog(null)} />
      )}
    </section>
  );
}

function Receive({ date, due, onClose }: { date: string; due: Due; onClose: () => void }) {
  const toast = useToast();
  const [actual, setActual] = useState(due.amount);
  const save = useChange(() => { toast("Pul qabul qilindi"); onClose(); });
  const difference = add(actual || "0", negate(due.amount));
  const differs = /[1-9]/.test(difference);
  return (
    <Dialog title="Sanab oldim" onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Qabul qilish" onSubmit={(values) => save.mutate({
        path: "cash", body: { artist: due.artist.id, day: date, currency: due.currency, expected: due.amount, actual: values.actual || "0", handed_by: values.handed_by || null, note: values.note },
      })}>
        <Facts items={[["Xonanda", due.artist.name], ["Topshirilishi kerak", <Money key="m" value={due.amount} currency={due.currency} className="font-bold" />]]} />
        <SelectField label="Kim topshirdi" name="handed_by" placeholder="Ko'rsatilmagan" defaultValue={due.artist.admins.length === 1 ? due.artist.admins[0]?.id : ""} items={due.artist.admins.map((item) => ({ value: item.id, label: item.full_name }))} />
        <MoneyField label="Sanab olingan summa" name="actual" currency={due.currency} initial={due.amount} onAmount={setActual} autoFocus />
        {differs && <p className="flex items-center gap-2">Farq: <Difference value={difference} currency={due.currency} /></p>}
        <TextField label={differs ? "Farq sababi" : "Izoh (ixtiyoriy)"} name="note" maxLength={300} required={differs} hint={differs ? "Farq alohida yoziladi, to'y daromadi o'zgarmaydi." : undefined} />
      </Form>
    </Dialog>
  );
}

function FinalReports({ date, version }: { date: string; version: number }) {
  const me = useMe();
  const query = useGet<DayReport[]>(`days/${date}/reports`, { v: version }, me.role !== "MANAGER");
  const [chosen, setChosen] = useState<DayReport | null>(null);
  if (!query.data?.length) return null;
  return (
    <Card title="Yakuniy hisobotlar" flush>
      <Rows>{query.data.map((item) => <Row key={`${item.version}-${item.artist}`} onClick={() => setChosen(item)} title={item.artist_name} note={`${item.version}-versiya, ${moment(item.created_at)}`} aside={item.version < version && <Badge tone="neutral" label="Eski versiya" />} />)}</Rows>
      {chosen && <Dialog title={`${chosen.artist_name}, ${dayLabel(date)}`} onClose={() => setChosen(null)}><Statement data={chosen.data} /></Dialog>}
    </Card>
  );
}

export function Deliveries({ items }: { items: Delivery[] }) {
  const toast = useToast();
  const retry = useChange(() => toast("Qayta yuborilmoqda"));
  return (
    <>
      <Rows>
        {items.map((item) => (
          <Row key={item.id} title={`${TARGETS[item.target]}: ${item.name}`} note={[item.artist_name ?? "Umumiy hisobot", item.version && item.version > 1 && `${item.version}-versiya`, item.status !== "SENT" && item.error].filter(Boolean).join(" · ")}
            aside={<><Badge {...SEND_STATUS[item.status]} />{item.can_retry && <Button disabled={retry.isPending} onClick={() => retry.mutate({ path: `deliveries/${item.id}/retry` })}>Qayta yuborish</Button>}</>} />
        ))}
      </Rows>
      {retry.error && <p role="alert" className="px-4 py-2 text-sm text-bad">{retry.error.message}</p>}
    </>
  );
}
