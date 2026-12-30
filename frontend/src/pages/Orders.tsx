import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { add, day, isNegative, negate, percent, today } from "../lib/format";
import { CURRENCIES, LINE_KINDS, options } from "../lib/labels";
import { useChange, useList } from "../lib/query";
import type { Currency, Line, LineKind, Order } from "../lib/types";
import { Amounts, Button, Dialog, Empty, Facts, Form, Listing, Money, MoneyField, PageHead, SelectField, TextField, useToast } from "../ui/kit";
import { ALL_TIME, ArtistFilter, currenciesOf, OrderRow, Presets, type Range, Trail, useArtists, VoidButton } from "./shared";

export function Orders() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const artist = params.get("artist") ?? "";
  const [range, setRange] = useState<Range>(ALL_TIME);
  const [chosen, setChosen] = useState<Order | null>(null);
  const [editing, setEditing] = useState<Order | "new" | null>(null);
  const list = useList<Order>("orders", { artist, date_from: range.from, date_to: range.to });
  return (
    <>
      <PageHead title="To'ylar" note={list.data ? `${list.count} ta yozuv` : undefined}
        action={(me.role === "ADMIN" || me.role === "MANAGER") && <Button kind="primary" onClick={() => setEditing("new")}><Plus size={18} aria-hidden /> To'y qo'shish</Button>} />
      <div className="mb-4 space-y-2">
        <Presets range={range} onChange={setRange} />
        <div className="flex flex-wrap gap-2"><ArtistFilter value={artist} onChange={(value) => setParams(value ? { artist: value } : {})} /></div>
      </div>
      <Listing query={list} empty={<Empty title="To'y topilmadi" hint="Admin guruhga hisob-kitob yozganda to'y shu yerda o'zi chiqadi." />}>
        {(order) => <OrderRow key={order.id} order={order} onClick={() => setChosen(order)} />}
      </Listing>
      {chosen && !editing && <OrderDialog order={chosen} onEdit={() => setEditing(chosen)} onClose={() => setChosen(null)} />}
      {editing && <OrderEditor order={editing === "new" ? undefined : editing} onClose={() => { setEditing(null); setChosen(null); }} />}
    </>
  );
}

export function OrderDialog({ order, onEdit, onClose }: { order: Order; onEdit?: () => void; onClose: () => void }) {
  const me = useMe();
  return (
    <Dialog title={`${order.artist_name}, ${day(order.day)}`} onClose={onClose}>
      {order.title && <p className="mb-2 font-semibold">{order.title}</p>}
      <dl>
        {order.lines.map((line, index) => (
          <div key={index} className="flex justify-between gap-4 py-1.5"><dt className="first-letter:uppercase">{line.label || LINE_KINDS[line.kind]}</dt><dd><Money value={line.amount} currency={line.currency} /></dd></div>
        ))}
        <div className="flex justify-between gap-4 border-t border-line py-2 font-bold">
          <dt>Qolgan summa</dt>
          <dd className="text-right"><Amounts values={Object.fromEntries(currenciesOf(order.totals).map(([currency, totals]) => [currency, totals.net]))} /></dd>
        </div>
      </dl>
      <Facts items={[["Admin haqi", percent(order.admin_percentage)], ["Xonanda ulushi", order.artist_percentage && percent(order.artist_percentage)]]} />
      {order.message_text && <blockquote className="mt-3 rounded-lg bg-sunken p-3 text-sm whitespace-pre-wrap wrap-anywhere"><span className="mb-1 block text-muted">Guruhdagi xabar</span>{order.message_text}</blockquote>}
      <Trail record={order} />
      {me.role === "ADMIN" && !order.voided_at && (
        <div className="mt-4 flex flex-wrap gap-2">
          {onEdit && <Button onClick={onEdit}>Tuzatish</Button>}
          <VoidButton path={`orders/${order.id}/void`} what="To'y" onDone={onClose} />
        </div>
      )}
    </Dialog>
  );
}

type Draft = Omit<Line, "label"> & { id: number; label: string };
const START: LineKind[] = ["INCOME", "MUSICIANS", "CAR"];

function OrderEditor({ order, onClose }: { order?: Order; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const artists = useArtists(!order);
  const save = useChange(() => { toast("Saqlandi, balanslar yangilandi"); onClose(); });
  const [lines, setLines] = useState<Draft[]>(() =>
    order ? order.lines.map((line, id) => ({ ...line, id })) : START.map((kind, id) => ({ id, kind, label: "", amount: "", currency: "UZS" })));
  const change = (id: number, changes: Partial<Draft>) => setLines((all) => all.map((line) => (line.id === id ? { ...line, ...changes } : line)));
  const filled = lines.filter((line) => /[1-9]/.test(line.amount));
  const net = Object.fromEntries((Object.keys(CURRENCIES) as Currency[]).filter((currency) => filled.some((line) => line.currency === currency))
    .map((currency) => [currency, add(...filled.filter((line) => line.currency === currency).map((line) => (line.kind === "INCOME" ? line.amount : negate(line.amount))))]));
  const submit = (values: Record<string, string>) => {
    const body: Record<string, unknown> = { title: values.title, lines: filled.map(({ id: _, ...line }) => ({ ...line, amount: line.amount.replace(/\.$/, "") })) };
    if (values.share) body.artist_percentage = values.share.replace(",", ".");
    if (order) save.mutate({ path: `orders/${order.id}`, method: "PATCH", body: { ...body, reason: values.reason } });
    else save.mutate({ path: "orders", body: { ...body, artist: values.artist, day: values.day } });
  };
  return (
    <Dialog title={order ? "To'yni tuzatish" : "To'y qo'shish"} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Saqlash" disabled={!filled.length || Object.values(net).some(isNegative)} onSubmit={submit}>
        {!order && (
          <div className="grid grid-cols-2 gap-3">
            <SelectField label="Xonanda" name="artist" required items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />
            <TextField label="Sana" name="day" type="date" defaultValue={today()} max={today()} required />
          </div>
        )}
        <TextField label="Nomi (ixtiyoriy)" name="title" defaultValue={order?.title} maxLength={200} placeholder="Masalan: Chilonzor, kechki to'y" />
        <fieldset className="space-y-3">
          <legend className="sr-only">Summalar</legend>
          {lines.map((line) => (
            <div key={line.id} className="grid grid-cols-[minmax(0,1fr)_6.5rem_2.75rem] items-end gap-2">
              <MoneyField label={line.kind === "OTHER" && line.label ? line.label : LINE_KINDS[line.kind]} name={`line-${line.id}`} currency={line.currency} initial={line.amount} onAmount={(amount) => change(line.id, { amount })} />
              <SelectField label="Valyuta" name={`currency-${line.id}`} value={line.currency} onChange={(event) => change(line.id, { currency: event.target.value as Currency })} items={options(CURRENCIES)} />
              <button type="button" aria-label="Qatorni olib tashlash" onClick={() => setLines((all) => all.filter((item) => item.id !== line.id))} className="grid size-11 place-items-center rounded-lg text-muted hover:bg-sunken"><Trash2 size={18} /></button>
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            {(Object.keys(LINE_KINDS) as LineKind[]).map((kind) => (
              <button key={kind} type="button" onClick={() => setLines((all) => [...all, { id: Math.max(0, ...all.map((line) => line.id)) + 1, kind, label: "", amount: "", currency: "UZS" }])}
                className="min-h-10 rounded-lg border border-line px-3 text-sm font-medium text-accent hover:bg-sunken">+ {LINE_KINDS[kind]}</button>
            ))}
          </div>
        </fieldset>
        <div className="flex justify-between gap-4 rounded-lg bg-sunken px-3 py-2 font-bold"><span>Qolgan summa</span><span className="text-right"><Amounts values={net} /></span></div>
        {me.role === "ADMIN" && <TextField label="Xonanda ulushi, %" name="share" inputMode="decimal" defaultValue={order?.artist_percentage && String(Number(order.artist_percentage))} hint={order ? "Faqat shu to'yga ta'sir qiladi." : "Bo'sh qoldirsangiz, xonandaning standart foizi olinadi."} />}
        {order && <TextField label="Tuzatish sababi" name="reason" required minLength={3} maxLength={300} />}
      </Form>
    </Dialog>
  );
}
