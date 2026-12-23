import { Camera, Plus } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { useMe } from "../lib/auth";
import { percent, uzs } from "../lib/format";
import { useChange, useDebounced, useGet, useList } from "../lib/query";
import type { Artist, MoneySummary, Page, Producer, Service } from "../lib/types";
import { AreaField, Avatar, Badge, Button, Card, Check, Dialog, Empty, Facts, FilterSelect, Form, Listing, PageHead, Ready, Row, Rows, SearchBox, SelectField, Stat, TextField, useToast } from "../ui/kit";
import { InviteButton } from "./invite";
import { ServiceRow } from "./shared";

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
  const one = kind === "artists" ? "San'atkor" : "Produser";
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
            note={isArtist(person) ? (person.producer_name ? `Produser: ${person.producer_name}` : "Produsersiz") : `${person.artists.length} ta san'atkor`}
            value={uzs(person.money.income)} aside={!person.is_active && <Badge tone="neutral" label="Nofaol" />} />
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
  const services = useGet<Page<Service>>("services", { [kind === "artists" ? "artist" : "producer"]: id, page_size: 10 });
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
              <p className="text-sm text-muted">{isArtist(person) ? "San'atkor" : "Produser"}{!person.is_active && ", nofaol"}</p>
            </div>
            {admin && <Button onClick={() => setEditing(true)}>Tahrirlash</Button>}
          </div>
          <div className="space-y-4">
            <Totals money={person.money} own={!admin && (person.user_id === me.id)} admin={admin} />
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
              <Card title="Ma'lumotlar">
                <Facts items={[
                  ["Telefon", person.phone && <a key="p" href={`tel:${person.phone}`} className="text-accent">{person.phone}</a>],
                  ["Telegram", person.telegram_id ? `ID ${person.telegram_id}` : "Ulanmagan"],
                  ...(isArtist(person) ? [
                    ["Produser", person.producer_name ?? "Biriktirilmagan"],
                    ["San'atkor ulushi", person.artist_percentage && percent(person.artist_percentage)],
                    ["Produser ulushi", person.producer !== null && person.producer_percentage ? percent(person.producer_percentage) : ""],
                  ] as [string, string][] : [["Standart ulush", percent(person.default_percentage)]] as [string, string][]),
                  ["Izoh", person.note],
                ]} />
                {admin && person.is_active && <div className="mt-4"><InviteButton userId={person.user_id} linked={person.telegram_id !== null} /></div>}
              </Card>
              <div className="space-y-4">
                {!isArtist(person) && (
                  <Card title="Biriktirilgan san'atkorlar" flush>
                    {person.artists.length ? <Rows>{person.artists.map((item) => <Row key={item.id} to={`/artists/${item.id}`} title={item.full_name} />)}</Rows> : <Empty title="San'atkor biriktirilmagan" />}
                  </Card>
                )}
                <Card title="Xizmatlar" flush action={<Link to={`/services?${kind === "artists" ? "artist" : "producer"}=${person.id}`} className="py-2 text-sm font-semibold text-accent">Barchasi</Link>}>
                  <Ready query={services} rows={2}>{(data) => data.results.length ? <Rows>{data.results.map((item) => <ServiceRow key={item.id} service={item} />)}</Rows> : <Empty title="Hozircha xizmat yo'q" />}</Ready>
                </Card>
              </div>
            </div>
          </div>
          {editing && <PersonEditor kind={kind} person={person} onClose={() => setEditing(false)} />}
        </>
      )}
    </Ready>
  );
}

function Totals({ money, own, admin }: { money: MoneySummary; own: boolean; admin: boolean }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
      <Stat label="Umumiy tushum" value={money.income} />
      <Stat label="Umumiy xarajat" value={money.expenses} />
      <Stat label="Sof foyda" value={money.net_profit} />
      <Stat label={own || !admin ? "Mening ulushim" : "Hisoblangan ulushlar"} value={money.due} />
      <Stat label="To'langan" value={money.paid} />
      <Stat label="Kutilayotgan to'lov" value={money.remaining} to="/finance" />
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
    <Dialog title={person ? "Tahrirlash" : artist ? "Yangi san'atkor" : "Yangi produser"} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit={person ? "Saqlash" : "Qo'shish"} onSubmit={submit}>
        <TextField label="Ism familiya" name="full_name" defaultValue={person?.full_name} maxLength={150} required />
        <TextField label="Telefon raqami" name="phone" type="tel" defaultValue={person?.phone} placeholder="+998901234567" />
        {artist && <SelectField label="Produser" name="producer" value={producer} onChange={(event) => setProducer(event.target.value)} placeholder="Produsersiz" items={(producers.data?.results ?? []).map((item) => ({ value: item.id, label: item.full_name }))} />}
        {(!artist || producer) && <TextField label={artist ? "San'atkor ulushi, %" : "Standart ulush, %"} name={"share"} inputMode="decimal" defaultValue={share}
          placeholder={artist && chosen ? String(100 - Number(chosen.default_percentage)) : "40"} hint={artist ? "Qolgani produserga. Faqat yangi xizmatlarga ta'sir qiladi." : "Yangi san'atkor biriktirilganda taklif qilinadi."} />}
        <TextField label="Telegram ID (ixtiyoriy)" name="telegram_id" inputMode="numeric" defaultValue={person?.telegram_id ?? ""} hint="Bilmasangiz bo'sh qoldiring, keyin taklif havolasini yuborasiz." />
        <AreaField label="Izoh" name="note" rows={2} defaultValue={person?.note} />
        {person && <Check name="active" defaultChecked={person.is_active} label="Faol" hint="Nofaol foydalanuvchi tizimga kira olmaydi" />}
      </Form>
    </Dialog>
  );
}
