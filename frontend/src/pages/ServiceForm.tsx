import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import { percent, today } from "../lib/format";
import { options, SERVICE_TYPES } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import type { ServiceDetail, ServiceType } from "../lib/types";
import { AreaField, Card, Check, Empty, Form, MoneyField, PageHead, Ready, SelectField, TextField, useToast } from "../ui/kit";
import { useArtists } from "./shared";

/** Four questions create a service. Everything else is optional and folded away. */
export function ServiceForm() {
  const { id } = useParams();
  const query = useGet<ServiceDetail>(`services/${id}`, {}, id !== undefined);
  return (
    <div className="mx-auto max-w-xl">
      <PageHead title={id ? "Xizmatni tahrirlash" : "Yangi xizmat"} />
      {id ? <Ready query={query}>{(service) => <Editor service={service} />}</Ready> : <Editor />}
    </div>
  );
}

function Editor({ service }: { service?: ServiceDetail }) {
  const navigate = useNavigate();
  const toast = useToast();
  const artists = useArtists();
  const finance = useGet<{ admin_percentage: string }>("settings/finance");
  const [artistId, setArtistId] = useState(service ? String(service.artist) : "");
  const [type, setType] = useState<ServiceType>(service?.service_type ?? "WEDDING");
  const artist = artists.find((item) => String(item.id) === artistId);
  const save = useChange<ServiceDetail>((result) => {
    toast(service ? "O'zgarishlar saqlandi" : "Xizmat qo'shildi");
    navigate(`/services/${result.id}`, { replace: true });
  });
  const hasProducer = artist ? artist.producer !== null : service?.producer !== null;

  const submit = (values: Record<string, string>) => {
    const { draft, admin_percentage, artist_percentage, event_time, ...rest } = values;
    const body: Record<string, unknown> = { ...rest, event_time: event_time || null };
    if (!rest.title?.trim()) body.title = `${SERVICE_TYPES[type]}: ${artist?.full_name ?? service?.artist_name ?? ""}`;
    // Empty percentages are left out so that the server applies the agreed defaults.
    if (admin_percentage) body.admin_percentage = admin_percentage.replace(",", ".");
    if (artist_percentage) body.artist_percentage = artist_percentage.replace(",", ".");
    if (!service) body.confirm = draft !== "on";
    save.mutate(service ? { path: `services/${service.id}`, method: "PATCH", body } : { path: "services", body });
  };

  if (!service && artists.length === 0) return <Card><Empty title="Avval san'atkor qo'shing" hint="Xizmat san'atkorga biriktiriladi." /></Card>;
  return (
    <Card>
      <Form error={save.error} busy={save.isPending} submit={service ? "Saqlash" : "Xizmatni qo'shish"} onSubmit={submit}>
        <SelectField label="San'atkor" name="artist" value={artistId} onChange={(event) => setArtistId(event.target.value)} placeholder="Tanlang"
          items={[...(service && !artist ? [{ value: service.artist, label: service.artist_name }] : []), ...artists.map((item) => ({ value: item.id, label: item.full_name }))]} required />
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Xizmat turi" name="service_type" value={type} onChange={(event) => setType(event.target.value as ServiceType)} items={options(SERVICE_TYPES)} />
          <TextField label="Sana" name="event_date" type="date" defaultValue={service?.event_date ?? today()} required />
        </div>
        <MoneyField label="Kelishilgan summa, UZS" name="agreed_amount" initial={service?.agreed_amount} required />
        <details open={Boolean(service || save.error?.fields.client_phone || save.error?.fields.artist_percentage || save.error?.fields.admin_percentage)}>
          <summary className="cursor-pointer py-2 text-sm font-semibold text-accent">Mijoz, manzil va foizlar</summary>
          <div className="mt-2 space-y-4">
            <TextField label="Xizmat nomi" name="title" defaultValue={service?.title} maxLength={200} placeholder={`${SERVICE_TYPES[type]}: ${artist?.full_name ?? "san'atkor"}`} />
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Buyurtmachi" name="client_name" defaultValue={service?.client_name} maxLength={150} />
              <TextField label="Telefon raqami" name="client_phone" type="tel" defaultValue={service?.client_phone} placeholder="+998901234567" />
            </div>
            <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
              <TextField label="Tadbir manzili" name="address" defaultValue={service?.address} maxLength={300} />
              <TextField label="Vaqti" name="event_time" type="time" defaultValue={service?.event_time ?? ""} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <TextField label="Komissiya, %" name="admin_percentage" inputMode="decimal" defaultValue={service?.admin_percentage}
                placeholder={finance.data ? percent(finance.data.admin_percentage).replace("%", "") : ""} />
              {hasProducer && <TextField key={artistId} label="San'atkor ulushi, %" name="artist_percentage" inputMode="decimal"
                defaultValue={service && String(service.artist) === artistId ? service.artist_percentage : ""}
                placeholder={artist?.artist_percentage && percent(artist.artist_percentage).replace("%", "")} hint="Qolgani produserga" />}
            </div>
            <AreaField label="Izoh" name="notes" defaultValue={service?.notes} />
          </div>
        </details>
        {!service && <Check name="draft" label="Qoralama sifatida saqlash" hint="San'atkor va produser hozircha ko'rmaydi" />}
      </Form>
    </Card>
  );
}
