import { Plus } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { moment } from "../lib/format";
import { ROLES } from "../lib/labels";
import { useChange, useDebounced, useGet, useList } from "../lib/query";
import type { Account, AuditEntry } from "../lib/types";
import { Badge, Button, Card, Check, Dialog, Empty, FilterSelect, Form, Listing, PageHead, Ready, Row, SearchBox, SelectField, Tabs, TextField, useToast } from "../ui/kit";
import { InviteButton } from "./invite";

type View = "finance" | "users" | "audit";

export function Settings() {
  const [params, setParams] = useSearchParams();
  const view = (params.get("tab") as View | null) ?? "finance";
  const setView = (tab: View) => setParams({ tab }, { replace: true });
  return (
    <>
      <PageHead title="Sozlamalar" />
      <div className="mb-4 max-w-md"><Tabs label="Bo'lim" value={view} onChange={setView} items={[{ value: "finance", label: "Hisoblash" }, { value: "users", label: "Foydalanuvchilar" }, { value: "audit", label: "Audit" }]} /></div>
      {view === "finance" ? <Commission /> : view === "users" ? <Users /> : <Audit />}
    </>
  );
}

function Commission() {
  const toast = useToast();
  const query = useGet<{ admin_percentage: string; day_start_hour: number }>("settings/finance");
  const save = useChange(() => toast("Saqlandi"));
  return (
    <div className="max-w-md">
      <Ready query={query} rows={1}>
        {(data) => (
          <Card title="Hisoblash qoidalari">
            <Form error={save.error} busy={save.isPending} submit="Saqlash" onSubmit={(values) => save.mutate({ path: "settings/finance", method: "PATCH", body: { ...values, admin_percentage: values.admin_percentage?.replace(",", ".") } })}>
              <TextField label="Admin haqi, %" name="admin_percentage" inputMode="decimal" defaultValue={String(Number(data.admin_percentage))} required
                hint="Sof summadan olinadi. Faqat yangi to'ylarga qo'llanadi, saqlanganlari o'zgarmaydi." />
              <TextField label="Yangi kun boshlanadigan soat" name="day_start_hour" type="number" min={0} max={12} defaultValue={data.day_start_hour} required
                hint="Masalan 5: tungi soat 5 gacha yozilgan hisob-kitob oldingi kunga yoziladi." />
            </Form>
          </Card>
        )}
      </Ready>
    </div>
  );
}

function Users() {
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [chosen, setChosen] = useState<Account | "new" | null>(null);
  const list = useList<Account>("users", { search: useDebounced(search), role });
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Ism bo'yicha qidirish" value={search} onChange={setSearch} />
        <FilterSelect label="Barcha rollar" value={role} onChange={setRole} items={Object.entries(ROLES).map(([value, label]) => ({ value, label }))} />
        <Button kind="primary" onClick={() => setChosen("new")}><Plus size={18} aria-hidden /> Admin</Button>
      </div>
      <Listing query={list} empty={<Empty title="Foydalanuvchi topilmadi" />}>
        {(user) => <Row key={user.id} onClick={() => setChosen(user)} title={user.full_name} note={[ROLES[user.role], user.is_owner && "tizim egasi", user.artists.join(", ")].filter(Boolean).join(" · ")}
          aside={<Badge tone={!user.is_active ? "neutral" : user.telegram_id ? "good" : "warn"} label={!user.is_active ? "Nofaol" : user.telegram_id ? "Telegram ulangan" : "Telegram ulanmagan"} />} />}
      </Listing>
      {chosen && <UserDialog user={chosen === "new" ? undefined : chosen} onClose={() => setChosen(null)} />}
    </>
  );
}

function UserDialog({ user, onClose }: { user?: Account; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const save = useChange(() => { toast("Saqlandi"); onClose(); });
  const editable = !user || user.role !== "ADMIN" || me.is_owner || user.id === me.id;
  const submit = (values: Record<string, string>) => {
    const body: Record<string, unknown> = { full_name: values.full_name, phone: values.phone, telegram_id: values.telegram_id?.trim() || null };
    if (user && user.id !== me.id && !user.is_owner) body.is_active = values.is_active === "on";
    if (!user) body.role = values.role ?? "MANAGER";
    if (user && user.role !== "ADMIN") body.can_export_reports = values.can_export_reports === "on";
    save.mutate(user ? { path: `users/${user.id}`, method: "PATCH", body } : { path: "users", body });
  };
  return (
    <Dialog title={user?.full_name ?? "Yangi admin"} onClose={onClose}>
      {!editable ? <p>Boshqa superadminlarni faqat tizim egasi boshqaradi.</p> : (
        <>
          <Form error={save.error} busy={save.isPending} submit={user ? "Saqlash" : "Qo'shish"} onSubmit={submit}>
            <TextField label="Ism familiya" name="full_name" defaultValue={user?.full_name} maxLength={150} required />
            {!user && me.is_owner && <SelectField label="Rol" name="role" items={[{ value: "MANAGER", label: "Admin: faqat biriktirilgan xonandalar" }, { value: "ADMIN", label: "Superadmin: hammasi" }]} />}
            <TextField label="Telefon raqami" name="phone" type="tel" defaultValue={user?.phone} placeholder="+998901234567" />
            <TextField label="Telegram ID" name="telegram_id" inputMode="numeric" defaultValue={user?.telegram_id ?? ""} hint="Bo'sh qoldirib, taklif havolasini yuborish mumkin." />
            {user && user.id !== me.id && !user.is_owner && <Check name="is_active" defaultChecked={user.is_active} label="Faol" hint="O'chirilsa barcha sessiyalari yopiladi" />}
            {user && user.role !== "ADMIN" && <Check name="can_export_reports" defaultChecked={user.can_export_reports} label="Hisobotlarni yuklab olish ruxsati" />}
          </Form>
          {user?.is_active && <div className="mt-4 border-t border-line pt-4"><InviteButton userId={user.id} linked={user.telegram_id !== null} /></div>}
        </>
      )}
    </Dialog>
  );
}

const ACTIONS: Record<string, string> = {
  "auth.login": "Tizimga kirdi", "auth.password_set": "Parol o'rnatdi", "auth.totp_enabled": "Ikki bosqichli tasdiqlashni yoqdi", "auth.totp_disabled": "Ikki bosqichli tasdiqlashni o'chirdi",
  "user.created": "Foydalanuvchi qo'shdi", "user.updated": "Foydalanuvchini o'zgartirdi", "user.invited": "Taklif havolasi yaratdi", "user.telegram_linked": "Telegram akkauntini uladi",
  "artist.created": "Xonanda qo'shdi", "artist.updated": "Xonanda kelishuvini o'zgartirdi", "artist.photo_changed": "Xonanda rasmini almashtirdi", "artist.admin_added": "Xonandaga admin biriktirdi", "artist.admin_removed": "Adminni xonandadan ajratdi",
  "producer.created": "Produser qo'shdi", "producer.updated": "Produserni o'zgartirdi", "producer.photo_changed": "Produser rasmini almashtirdi",
  "order.created": "To'y kiritdi", "order.updated": "To'yni tuzatdi", "order.voided": "To'yni bekor qildi",
  "cost.created": "Xarajat kiritdi", "cost.updated": "Xarajatni tuzatdi", "cost.voided": "Xarajatni bekor qildi",
  "withdrawal.created": "Pul berdi", "withdrawal.voided": "Pul olishni bekor qildi", "balance.corrected": "Balansni tuzatdi",
  "cash.received": "Pulni sanab oldi", "cash.voided": "Pul qabul qilishni bekor qildi",
  "day.closed": "Kunni yakunladi", "day.reopened": "Kunni qayta ochdi",
  "group.linked": "Guruh xonandasini o'zgartirdi", "group.migrated": "Guruh ID si yangilandi", "message.dismissed": "Xabarni hisobdan chiqardi",
  "finance.config_updated": "Hisoblash qoidalarini o'zgartirdi", "report.exported": "Hisobotni yuklab oldi", "report.sent": "Hisobotni Telegramga yubordi",
};
const GROUPS = [["order.", "To'ylar"], ["cost.", "Xarajatlar"], ["withdrawal.", "Pul olish"], ["balance.", "Balans tuzatish"], ["cash.", "Pul qabul qilish"], ["day.", "Kun yakuni"], ["group.", "Guruhlar"], ["artist.", "Xonandalar"], ["user.", "Foydalanuvchilar"], ["finance.", "Hisoblash qoidalari"], ["auth.", "Kirishlar"]] as const;

function Audit() {
  const [action, setAction] = useState("");
  const [chosen, setChosen] = useState<AuditEntry | null>(null);
  const list = useList<AuditEntry>("audit", { action });
  return (
    <>
      <div className="mb-4 flex"><FilterSelect label="Barcha amallar" value={action} onChange={setAction} items={GROUPS.map(([value, label]) => ({ value, label }))} /></div>
      <Listing query={list} empty={<Empty title="Yozuv topilmadi" />}>
        {(entry) => <Row key={entry.id} onClick={() => setChosen(entry)} title={`${entry.user_name ?? "Tizim"}: ${ACTIONS[entry.action] ?? entry.action}`} note={`${moment(entry.created_at)} · ${entry.object_label}`} />}
      </Listing>
      {chosen && (
        <Dialog title={ACTIONS[chosen.action] ?? chosen.action} onClose={() => setChosen(null)}>
          <p className="wrap-anywhere">{chosen.object_label}</p>
          <p className="mt-1 text-sm text-muted">{chosen.user_name ?? "Tizim"} · {moment(chosen.created_at)} · {chosen.source === "BOT" ? "Bot" : chosen.source === "WEB" ? "Ilova" : "Tizim"}{chosen.ip && ` · IP ${chosen.ip}`}</p>
          <Values title="Oldingi qiymatlar" values={chosen.old_values} />
          <Values title="Yangi qiymatlar" values={chosen.new_values} />
        </Dialog>
      )}
    </>
  );
}

function Values({ title, values }: { title: string; values: Record<string, unknown> }) {
  const rows = Object.entries(values).filter(([, value]) => value !== "" && value !== null);
  if (!rows.length) return null;
  return (
    <div className="mt-4">
      <h3 className="mb-1 text-sm font-semibold">{title}</h3>
      <dl className="rounded-lg bg-sunken px-3 py-1 text-sm">
        {rows.map(([name, value]) => <div key={name} className="flex justify-between gap-4 py-1.5"><dt className="text-muted">{name}</dt><dd className="text-right wrap-anywhere">{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd></div>)}
      </dl>
    </div>
  );
}
