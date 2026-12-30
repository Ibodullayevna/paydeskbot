import { Camera, Plus } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { useMe } from "../lib/auth";
import { percent } from "../lib/format";
import { useChange, useDebounced, useGet, useList } from "../lib/query";
import type { Account, Artist, Cost, Order, Page, Producer, Report, Withdrawal } from "../lib/types";
import { AreaField, Avatar, Badge, Button, Card, Check, Dialog, Empty, Facts, FilterSelect, Form, Listing, PageHead, Ready, Row, Rows, SearchBox, SelectField, TextField, useToast } from "../ui/kit";
import { InviteButton } from "./invite";
import { ArtistBalances, WithdrawalRow } from "./Balances";
import { CostRow } from "./Costs";
import { OrderDialog } from "./Orders";
import { OrderRow, Presets, type Range, Statement, thisMonth } from "./shared";

type Kind = "artists" | "producers";
type Person = Artist | Producer;
const isArtist = (person: Person): person is Artist => "producer" in person;
const photoPath = (kind: Kind, person: Person) => (person.has_photo ? `${kind}/${person.id}/photo` : null);

export const Artists = () => <PeopleList kind="artists" />;
export const Producers = () => <PeopleList kind="producers" />;
export const ArtistPage = () => <PersonPage kind="artists" />;
export const ProducerPage = () => <PersonPage kind="producers" />;

function PeopleList({ kind }: { kind: Kind }) {
  const me = useMe();
  const [search, setSearch] = useState("");
  const [active, setActive] = useState("true");
  const [adding, setAdding] = useState(false);
  const list = useList<Person>(kind, { search: useDebounced(search), active });
  const one = kind === "artists" ? "Xonanda" : "Produser";
  return (
    <>
      <PageHead title={`${one}lar`} note={list.data && `${list.count} ta`}
        action={me.role === "ADMIN" && <Button kind="primary" onClick={() => setAdding(true)}><Plus size={18} aria-hidden /> {one}</Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Ism bo'yicha qidirish" value={search} onChange={setSearch} />
        <FilterSelect label="Barchasi" value={active} onChange={setActive} items={[{ value: "true", label: "Faol" }, { value: "false", label: "Nofaol" }]} />
      </div>
      <Listing query={list} empty={<Empty title={search ? "Hech kim topilmadi" : `Hozircha ${one.toLowerCase()} yo'q`} />}>
        {(person) => (
          <Row key={person.id} to={`/${kind}/${person.id}`} lead={<Avatar name={person.full_name} path={photoPath(kind, person)} />} title={person.full_name}
            note={isArtist(person) ? (person.producer_name ? `Produser: ${person.producer_name}` : "Produsersiz") : `${person.artists.length} ta xonanda`}
            aside={!person.is_active && <Badge tone="neutral" label="Nofaol" />} />
        )}
      </Listing>
      {adding && <PersonEditor kind={kind} onClose={() => setAdding(false)} />}
    </>
  );
}

function PersonPage({ kind }: { kind: Kind }) {
  const { id } = useParams();
  const me = useMe();
  const query = useGet<Person>(`${kind}/${id}`);
  const [editing, setEditing] = useState(false);
  const admin = me.role === "ADMIN";
  return (
    <Ready query={query}>
      {(person) => (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <Photo kind={kind} person={person} admin={admin} />
            <div className="min-w-0 flex-1">
              <h1 className="text-xl font-bold lg:text-2xl">{person.full_name}</h1>
              <p className="text-sm text-muted">{isArtist(person) ? "Xonanda" : "Produser"}{!person.is_active && ", nofaol"}</p>
            </div>
            {admin && <Button onClick={() => setEditing(true)}>Tahrirlash</Button>}
          </div>
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <div className="space-y-4">
              {isArtist(person) && person.balances && <ArtistBalances artist={person} title="Balans" />}
              <Card title="Ma'lumotlar">
                <Facts items={[
                  ["Telefon", person.phone && <a key="p" href={`tel:${person.phone}`} className="text-accent">{person.phone}</a>],
                  ["Shaxsiy Telegram", person.telegram_id ? `ID ${person.telegram_id}` : "Ulanmagan"],
                  ...(isArtist(person) ? [
                    ["Telegram guruh", person.group ?? "Biriktirilmagan"],
                    ["Produser", person.producer_name ?? "Biriktirilmagan"],
                    ["Xonanda ulushi", person.artist_percentage && percent(person.artist_percentage)],
                    ["Produser ulushi", person.producer !== null && person.producer_percentage ? percent(person.producer_percentage) : ""],
                  ] as [string, string][] : [["Standart ulush", percent(person.default_percentage)]] as [string, string][]),
                  ["Izoh", person.note],
                ]} />
                {admin && person.is_active && <div className="mt-4"><InviteButton userId={person.user_id} linked={person.telegram_id !== null} /></div>}
              </Card>
              {isArtist(person) && <Admins artist={person} editable={admin} />}
            </div>
            {isArtist(person) ? <ArtistBooks artist={person} /> : (
              <Card title="Biriktirilgan xonandalar" flush>
                {person.artists.length ? <Rows>{person.artists.map((item) => <Row key={item.id} to={`/artists/${item.id}`} title={item.full_name} />)}</Rows> : <Empty title="Xonanda biriktirilmagan" />}
              </Card>
            )}
          </div>
          {editing && <PersonEditor kind={kind} person={person} onClose={() => setEditing(false)} />}
        </>
      )}
    </Ready>
  );
}

/** People who may write this artist's calculations in the group. */
function Admins({ artist, editable }: { artist: Artist; editable: boolean }) {
  const toast = useToast();
  const managers = useGet<Page<Account>>("users", { role: "MANAGER", page_size: 100 }, editable);
  const change = useChange(() => toast("Saqlandi"));
  const free = (managers.data?.results ?? []).filter((user) => user.is_active && !artist.admins.some((item) => item.id === user.id));
  return (
    <Card title="Adminlar" flush>
      {artist.admins.length ? (
        <Rows>
          {artist.admins.map((item) => (
            <Row key={item.id} title={item.full_name} aside={editable && <Button kind="danger" disabled={change.isPending} onClick={() => change.mutate({ path: `artists/${artist.id}/admins/${item.id}`, method: "DELETE" })}>Ajratish</Button>} />
          ))}
        </Rows>
      ) : <p className="px-4 pb-4 text-sm text-muted">Admin biriktirilmagan. Guruhda faqat superadmin yoza oladi.</p>}
      {editable && (
        <div className="border-t border-line p-4">
          {free.length ? (
            <Form error={change.error} busy={change.isPending} submit="Biriktirish" onSubmit={(values) => change.mutate({ path: `artists/${artist.id}/admins`, body: values })}>
              <SelectField label="Admin qo'shish" name="user" items={free.map((user) => ({ value: user.id, label: user.full_name }))} />
            </Form>
          ) : <p className="text-sm text-muted">Yangi admin kerak bo'lsa, uni avval <Link to="/settings?tab=users" className="font-semibold text-accent">Sozlamalar</Link> bo'limida qo'shing.</p>}
        </div>
      )}
    </Card>
  );
}

/** The artist's books: a statement for any period, then the latest records. */
function ArtistBooks({ artist }: { artist: Artist }) {
  const me = useMe();
  const [range, setRange] = useState<Range>(thisMonth);
  const [order, setOrder] = useState<Order | null>(null);
  const money = me.role !== "MANAGER";
  const report = useGet<Report>("reports", { artist: artist.id, date_from: range.from, date_to: range.to, period: "year" });
  const orders = useGet<Page<Order>>("orders", { artist: artist.id, page_size: 5 });
  const costs = useGet<Page<Cost>>("costs", { artist: artist.id, page_size: 5 }, money);
  const withdrawals = useGet<Page<Withdrawal>>("withdrawals", { artist: artist.id, page_size: 5 }, money);
  const more = (path: string) => <Link to={`/${path}?artist=${artist.id}`} className="py-2 text-sm font-semibold text-accent">Barchasi</Link>;
  return (
    <div className="space-y-4">
      <Card title="Hisobot" action={more("reports")}>
        <Presets range={range} onChange={setRange} />
        <div className="mt-2"><Ready query={report} rows={2}>{(data) => <Statement data={data.artists[0]?.currencies ?? {}} />}</Ready></div>
      </Card>
      <Card title="To'ylar" flush action={more("orders")}>
        <Ready query={orders} rows={1}>{(data) => (data.results.length ? <Rows>{data.results.map((item) => <OrderRow key={item.id} order={item} onClick={() => setOrder(item)} />)}</Rows> : <Empty title="Hozircha to'y yo'q" />)}</Ready>
      </Card>
      {money && Boolean(costs.data?.results.length) && <Card title="Qo'shimcha xarajatlar" flush action={more("costs")}><Rows>{costs.data?.results.map((item) => <CostRow key={item.id} cost={item} />)}</Rows></Card>}
      {money && Boolean(withdrawals.data?.results.length) && (
        <Card title="Olingan pullar" flush action={more("balances")}>
          <Rows>{withdrawals.data?.results.map((item) => <WithdrawalRow key={item.id} item={item} />)}</Rows>
        </Card>
      )}
      {order && <OrderDialog order={order} onClose={() => setOrder(null)} />}
    </div>
  );
}

function Photo({ kind, person, admin }: { kind: Kind; person: Person; admin: boolean }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const upload = useChange(() => toast("Rasm yangilandi"));
  const avatar = <Avatar name={person.full_name} path={photoPath(kind, person)} />;
  if (!admin) return avatar;
  return (
    <div>
      <input ref={input} type="file" hidden accept="image/jpeg,image/png,image/webp" onChange={(event) => {
        const file = event.target.files?.[0];
        if (!file) return;
        const body = new FormData();
        body.set("file", file);
        upload.mutate({ path: `${kind}/${person.id}/photo`, body });
        event.target.value = "";
      }} />
      <button type="button" aria-label="Rasmni almashtirish" aria-busy={upload.isPending} onClick={() => input.current?.click()} className="relative block rounded-full">
        {avatar}
        <span className="absolute -right-1 -bottom-1 grid size-6 place-items-center rounded-full border border-line bg-surface text-muted"><Camera size={13} aria-hidden /></span>
      </button>
      {upload.error && <p role="alert" className="mt-1 max-w-40 text-sm text-bad">{upload.error.message}</p>}
    </div>
  );
}

function PersonEditor({ kind, person, onClose }: { kind: Kind; person?: Person; onClose: () => void }) {
  const toast = useToast();
  const artist = kind === "artists";
  const producers = useGet<Page<Producer>>("producers", { page_size: 100, active: "true" }, artist);
  const [producer, setProducer] = useState(person && isArtist(person) && person.producer ? String(person.producer) : "");
  const chosen = producers.data?.results.find((item) => String(item.id) === producer);
  const save = useChange(() => { toast(person ? "O'zgarishlar saqlandi" : "Qo'shildi"); onClose(); });
  const submit = ({ share, telegram_id, producer: _, active, ...values }: Record<string, string>) => {
    const body: Record<string, unknown> = { ...values, telegram_id: telegram_id?.trim() || null };
    if (artist) body.producer = producer || null;
    if (share) body[artist ? "artist_percentage" : "default_percentage"] = share.replace(",", ".");
    if (person) body.is_active = active === "on";
    save.mutate(person ? { path: `${kind}/${person.id}`, method: "PATCH", body } : { path: kind, body });
  };
  const share = person && (isArtist(person) ? person.artist_percentage : person.default_percentage);
  return (
    <Dialog title={person ? "Tahrirlash" : artist ? "Yangi xonanda" : "Yangi produser"} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit={person ? "Saqlash" : "Qo'shish"} onSubmit={submit}>
        <TextField label="Ism familiya" name="full_name" defaultValue={person?.full_name} maxLength={150} required />
        <TextField label="Telefon raqami" name="phone" type="tel" defaultValue={person?.phone} placeholder="+998901234567" />
        {artist && <SelectField label="Produser" name="producer" value={producer} onChange={(event) => setProducer(event.target.value)} placeholder="Produsersiz" items={(producers.data?.results ?? []).map((item) => ({ value: item.id, label: item.full_name }))} />}
        {(!artist || producer) && <TextField label={artist ? "Xonanda ulushi, %" : "Standart ulush, %"} name={"share"} inputMode="decimal" defaultValue={share}
          placeholder={artist && chosen ? String(100 - Number(chosen.default_percentage)) : "40"} hint={artist ? "Qolgani produserga. Faqat yangi to'ylarga ta'sir qiladi." : "Yangi xonanda biriktirilganda taklif qilinadi."} />}
        <TextField label="Telegram ID (ixtiyoriy)" name="telegram_id" inputMode="numeric" defaultValue={person?.telegram_id ?? ""} hint="Bilmasangiz bo'sh qoldiring, keyin taklif havolasini yuborasiz." />
        <AreaField label="Izoh" name="note" rows={2} defaultValue={person?.note} />
        {person && <Check name="active" defaultChecked={person.is_active} label="Faol" hint="Nofaol foydalanuvchi tizimga kira olmaydi" />}
      </Form>
    </Dialog>
  );
}
