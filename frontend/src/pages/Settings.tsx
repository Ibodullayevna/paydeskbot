import { Plus } from "lucide-react";
import { useState } from "react";
import { useMe } from "../lib/auth";
import { moment } from "../lib/format";
import { ROLES } from "../lib/labels";
import { useChange, useDebounced, useGet, useList } from "../lib/query";
import type { Account, AuditEntry } from "../lib/types";
import { Badge, Button, Card, Check, Dialog, Empty, FilterSelect, Form, Listing, PageHead, Ready, Row, SearchBox, Tabs, TextField, useToast } from "../ui/kit";
import { InviteButton } from "./invite";

type View = "finance" | "users" | "audit";

export function Settings() {
  const [view, setView] = useState<View>("finance");
  return (
    <>
      <PageHead title="Sozlamalar" />
      <div className="mb-4 max-w-md"><Tabs label="Bo'lim" value={view} onChange={setView} items={[{ value: "finance", label: "Komissiya" }, { value: "users", label: "Foydalanuvchilar" }, { value: "audit", label: "Audit" }]} /></div>
      {view === "finance" ? <Commission /> : view === "users" ? <Users /> : <Audit />}
    </>
  );
}

function Commission() {
  const toast = useToast();
  const query = useGet<{ admin_percentage: string }>("settings/finance");
  const save = useChange(() => toast("Komissiya saqlandi"));
  return (
    <div className="max-w-md">
      <Ready query={query} rows={1}>
        {(data) => (
          <Card title="Administrator komissiyasi">
            <Form error={save.error} busy={save.isPending} submit="Saqlash" onSubmit={(values) => save.mutate({ path: "settings/finance", method: "PATCH", body: { admin_percentage: values.admin_percentage?.replace(",", ".") } })}>
              <TextField label="Foiz, %" name="admin_percentage" inputMode="decimal" defaultValue={String(Number(data.admin_percentage))} required
                hint="Sof foydadan olinadi. Faqat yangi xizmatlarga qo'llanadi, mavjud kelishuvlar o'zgarmaydi." />
            </Form>
          </Card>
        )}
      </Ready>
    </div>
  );
}

function Users() {
  const me = useMe();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [chosen, setChosen] = useState<Account | "new" | null>(null);
  const list = useList<Account>("users", { search: useDebounced(search), role });
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Ism bo'yicha qidirish" value={search} onChange={setSearch} />
        <FilterSelect label="Barcha rollar" value={role} onChange={setRole} items={Object.entries(ROLES).map(([value, label]) => ({ value, label }))} />
        {me.is_owner && <Button kind="primary" onClick={() => setChosen("new")}><Plus size={18} aria-hidden /> Administrator</Button>}
      </div>
      <Listing query={list} empty={<Empty title="Foydalanuvchi topilmadi" />}>
        {(user) => <Row key={user.id} onClick={() => setChosen(user)} title={user.full_name} note={`${ROLES[user.role]}${user.is_owner ? ", tizim egasi" : ""}`}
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
    if (user?.role === "PRODUCER") body.can_submit_expenses = values.can_submit_expenses === "on";
    if (user && user.role !== "ADMIN") body.can_export_reports = values.can_export_reports === "on";
    save.mutate(user ? { path: `users/${user.id}`, method: "PATCH", body } : { path: "users", body });
  };
  return (
    <Dialog title={user?.full_name ?? "Yangi administrator"} onClose={onClose}>
      {!editable ? <p>Boshqa administratorlarni faqat tizim egasi boshqaradi.</p> : (
        <>
          <Form error={save.error} busy={save.isPending} submit={user ? "Saqlash" : "Qo'shish"} onSubmit={submit}>
            <TextField label="Ism familiya" name="full_name" defaultValue={user?.full_name} maxLength={150} required />
            <TextField label="Telefon raqami" name="phone" type="tel" defaultValue={user?.phone} placeholder="+998901234567" />
            <TextField label="Telegram ID" name="telegram_id" inputMode="numeric" defaultValue={user?.telegram_id ?? ""} hint="Bo'sh qoldirib, taklif havolasini yuborish mumkin." />
            {user && user.id !== me.id && !user.is_owner && <Check name="is_active" defaultChecked={user.is_active} label="Faol" hint="O'chirilsa barcha sessiyalari yopiladi" />}
            {user?.role === "PRODUCER" && <Check name="can_submit_expenses" defaultChecked={user.can_submit_expenses} label="Xarajat kiritish ruxsati" />}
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
  "artist.created": "San'atkor qo'shdi", "artist.updated": "San'atkor kelishuvini o'zgartirdi", "artist.photo_changed": "San'atkor rasmini almashtirdi",
  "producer.created": "Produser qo'shdi", "producer.updated": "Produserni o'zgartirdi", "producer.photo_changed": "Produser rasmini almashtirdi",
  "service.created": "Xizmat yaratdi", "service.updated": "Xizmatni o'zgartirdi", "service.confirmed": "Xizmatni tasdiqladi", "service.in_progress": "Xizmatni boshladi", "service.completed": "Xizmatni yakunladi",
  "service.cancelled": "Xizmatni bekor qildi", "service.file_added": "Fayl yukladi", "service.file_removed": "Faylni o'chirdi",
  "income.recorded": "Tushum kiritdi", "refund.recorded": "Mijozga pul qaytardi", "transaction.voided": "Tranzaksiyani storno qildi",
  "expense.created": "Xarajat kiritdi", "expense.updated": "Xarajatni o'zgartirdi", "expense.approved": "Xarajatni tasdiqladi", "expense.rejected": "Xarajatni rad etdi", "expense.voided": "Xarajatni bekor qildi",
  "settlement.submitted": "Hisob-kitobga yubordi", "settlement.sent_back": "Hisob-kitobni qaytardi", "settlement.approved": "Hisob-kitobni tasdiqladi", "settlement.reversed": "Hisob-kitobni storno qildi", "settlement.adjusted": "Ulushni tuzatdi",
  "payment.created": "To'lov qayd etdi", "payment.paid": "To'lovni tasdiqladi", "payment.failed": "To'lovni amalga oshmagan deb belgiladi", "payment.cancelled": "To'lovni bekor qildi",
  "finance.config_updated": "Komissiya foizini o'zgartirdi", "report.exported": "Hisobotni yuklab oldi", "report.sent": "Hisobotni botga yubordi",
};
const GROUPS = [["service.", "Xizmatlar"], ["income.", "Tushumlar"], ["expense.", "Xarajatlar"], ["settlement.", "Hisob-kitoblar"], ["payment.", "To'lovlar"], ["finance.", "Komissiya"], ["user.", "Foydalanuvchilar"], ["auth.", "Kirishlar"]] as const;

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
