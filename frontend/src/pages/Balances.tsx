import { useState } from "react";
import { useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { byCurrency, day, isNegative, money, today } from "../lib/format";
import { ENTRY_KINDS, options, PARTIES } from "../lib/labels";
import { useChange, useList } from "../lib/query";
import type { Artist, Balance, Entry, Party, Withdrawal } from "../lib/types";
import { AmountFields, Badge, Button, Card, Check, cx, Dialog, Empty, Facts, Form, Listing, Money, PageHead, Row, SelectField, Tabs, TextField, useToast } from "../ui/kit";
import { ALL_TIME, ArtistFilter, Presets, type Range, Trail, useArtists, VoidButton } from "./shared";

type View = "balances" | "withdrawals" | "ledger";

export function Balances() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const artist = params.get("artist") ?? "";
  const [view, setView] = useState<View>("balances");
  const [range, setRange] = useState<Range>(ALL_TIME);
  return (
    <>
      <PageHead title={me.role === "ARTIST" ? "Balansim" : "Balanslar"} note="So'm va dollar alohida hisoblanadi" />
      <div className="mb-4 space-y-2">
        <Tabs label="Ko'rinish" value={view} onChange={setView} items={[{ value: "balances", label: "Qoldiqlar" }, { value: "withdrawals", label: "Olingan pullar" }, { value: "ledger", label: "Harakatlar" }]} />
        {view !== "balances" && <Presets range={range} onChange={setRange} />}
        <div className="flex flex-wrap gap-2"><ArtistFilter value={artist} onChange={(value) => setParams(value ? { artist: value } : {})} /></div>
      </div>
      {view === "balances" ? <Overview artist={artist} /> : view === "withdrawals" ? <Withdrawals artist={artist} range={range} /> : <Ledger artist={artist} range={range} />}
    </>
  );
}

function Overview({ artist }: { artist: string }) {
  const all = useArtists();
  const artists = artist ? all.filter((item) => String(item.id) === artist) : all;
  if (!artists.length) return <Card><Empty title="Xonanda topilmadi" /></Card>;
  return <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">{artists.map((item) => <ArtistBalances key={item.id} artist={item} title={item.full_name} />)}</div>;
}

const visibleParties = (artist: Artist): Party[] => (artist.producer ? ["ARTIST", "PRODUCER", "ADMIN"] : ["ARTIST", "ADMIN"]);
const of = (balances: Balance[], party: Party) => balances.filter((item) => item.party === party && /[1-9]/.test(item.balance)).sort((a, b) => byCurrency(a.currency, b.currency));

/** Balances of an artist, their producer and the admin fee, with the superadmin's buttons. */
export function ArtistBalances({ artist, title }: { artist: Artist; title: string }) {
  const me = useMe();
  const [action, setAction] = useState<{ party: Party; kind: "withdraw" | "correct" } | null>(null);
  const names: Record<Party, string> = { ARTIST: artist.full_name, PRODUCER: artist.producer_name ?? "", ADMIN: "To'lanmagan admin haqi" };
  return (
    <Card title={title} flush action={me.role === "ADMIN" && <Button kind="quiet" onClick={() => setAction({ party: "ARTIST", kind: "correct" })}>Tuzatish</Button>}>
      <ul className="divide-y divide-line">
        {visibleParties(artist).map((party) => {
          const values = of(artist.balances ?? [], party);
          return (
            <li key={party} className="flex items-center justify-between gap-3 px-4 py-3">
              <span className="min-w-0">
                <span className="block text-sm text-muted">{party === "ADMIN" ? names.ADMIN : `${PARTIES[party]}: ${names[party]}`}</span>
                {values.length ? values.map((item) => <Money key={item.currency} value={item.balance} currency={item.currency} className="block text-lg font-bold" />) : <Money value="0" currency="UZS" className="block text-lg font-bold" />}
              </span>
              {me.role === "ADMIN" && <Button onClick={() => setAction({ party, kind: "withdraw" })}>Pul berish</Button>}
            </li>
          );
        })}
      </ul>
      {action?.kind === "withdraw" && <Withdraw artist={artist} party={action.party} onClose={() => setAction(null)} />}
      {action?.kind === "correct" && <Correct artist={artist} onClose={() => setAction(null)} />}
    </Card>
  );
}

function Withdraw({ artist, party, onClose }: { artist: Artist; party: Party; onClose: () => void }) {
  const toast = useToast();
  const save = useChange(() => { toast("Pul olish qayd etildi"); onClose(); });
  const available = of(artist.balances ?? [], party);
  const short = save.error?.code === "insufficient_balance";
  return (
    <Dialog title={`${artist.full_name}: ${PARTIES[party].toLowerCase()} pul oladi`} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Pul berildi" onSubmit={(values) => save.mutate({ path: "withdrawals", body: { ...values, artist: artist.id, party, allow_debt: values.allow_debt === "on" } })}>
        <p className="text-sm text-muted">Balansda: {available.map((item) => money(item.balance, item.currency)).join(", ") || "0 so'm"}. Boshqa tomonning balansi o'zgarmaydi.</p>
        <AmountFields currency={available[0]?.currency} autoFocus />
        <TextField label="Sana" name="day" type="date" defaultValue={today()} max={today()} required />
        <TextField label="Izoh" name="note" maxLength={300} />
        {short && <Check name="allow_debt" label="Qarz sifatida berishni tasdiqlayman" hint="Balans minusga tushadi va keyingi ulushdan yopiladi" />}
      </Form>
    </Dialog>
  );
}

function Correct({ artist, onClose }: { artist: Artist; onClose: () => void }) {
  const toast = useToast();
  const save = useChange(() => { toast("Balans tuzatildi"); onClose(); });
  const parties = options(PARTIES).filter((item) => visibleParties(artist).includes(item.value as Party));
  return (
    <Dialog title={`${artist.full_name}: balansni tuzatish`} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Tuzatish" onSubmit={({ direction, amount, ...values }) => save.mutate({ path: "corrections", body: { ...values, artist: artist.id, amount: direction === "minus" ? `-${amount}` : amount } })}>
        <p className="text-sm text-muted">Masalan, platformadan oldingi qoldiqni kiritish uchun. Tuzatish tarixda alohida qoladi.</p>
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Kimning balansi" name="party" items={parties} />
          <SelectField label="Amal" name="direction" items={[{ value: "plus", label: "Qo'shish" }, { value: "minus", label: "Ayirish" }]} />
        </div>
        <AmountFields />
        <TextField label="Sana" name="day" type="date" defaultValue={today()} max={today()} required />
        <TextField label="Sabab" name="note" required minLength={3} maxLength={300} />
      </Form>
    </Dialog>
  );
}

export const WithdrawalRow = ({ item, onClick }: { item: Withdrawal; onClick?: () => void }) => (
  <Row onClick={onClick} title={`${PARTIES[item.party]}: ${item.artist_name}`} note={[day(item.day), item.note].filter(Boolean).join(" · ")}
    value={<span className={cx(item.voided_at && "line-through")}>{money(item.amount, item.currency)}</span>}
    aside={item.voided_at ? <Badge tone="neutral" label="Bekor qilingan" /> : item.is_debt && <Badge tone="warn" label="Qarz" />} />
);

function Withdrawals({ artist, range }: { artist: string; range: Range }) {
  const me = useMe();
  const [chosen, setChosen] = useState<Withdrawal | null>(null);
  const list = useList<Withdrawal>("withdrawals", { artist, date_from: range.from, date_to: range.to });
  return (
    <>
      <Listing query={list} empty={<Empty title="Pul olinmagan" />}>
        {(item) => <WithdrawalRow key={item.id} item={item} onClick={() => setChosen(item)} />}
      </Listing>
      {chosen && (
        <Dialog title="Pul olish" onClose={() => setChosen(null)}>
          <Money value={chosen.amount} currency={chosen.currency} className="text-2xl font-bold" />
          <div className="mt-3"><Facts items={[["Kim oldi", PARTIES[chosen.party]], ["Xonanda", chosen.artist_name], ["Sana", day(chosen.day)], ["Izoh", chosen.note]]} /></div>
          <Trail record={chosen} />
          {me.role === "ADMIN" && !chosen.voided_at && <div className="mt-4"><VoidButton path={`withdrawals/${chosen.id}/void`} what="Pul olish" onDone={() => setChosen(null)} /></div>}
        </Dialog>
      )}
    </>
  );
}

function Ledger({ artist, range }: { artist: string; range: Range }) {
  const list = useList<Entry>("ledger", { artist, date_from: range.from, date_to: range.to });
  return (
    <Listing query={list} empty={<Empty title="Harakat yo'q" />}>
      {(entry) => (
        <Row key={entry.id} title={[ENTRY_KINDS[entry.kind], entry.party && PARTIES[entry.party].toLowerCase()].filter(Boolean).join(", ")} note={[day(entry.day), entry.artist_name, entry.note].filter(Boolean).join(" · ")}
          value={<span className={isNegative(entry.amount) ? "text-bad" : "text-good"}>{!isNegative(entry.amount) && "+"}{money(entry.amount, entry.currency)}</span>} />
      )}
    </Listing>
  );
}
