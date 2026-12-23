import { FileText, Paperclip, Pencil, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";
import { day, fileSize, moment, percent, uzs } from "../lib/format";
import { options, PAID_STATUS, ROLES, SERVICE_STATUS, SERVICE_TYPES } from "../lib/labels";
import { useChange, useGet } from "../lib/query";
import { openFile } from "../lib/telegram";
import type { Expense, Page, Payable, Role, ServiceDetail, ServiceStatus, Settlement, Transaction, Calculation } from "../lib/types";
import { Badge, Button, buttonClass, Card, Confirm, Dialog, Empty, Facts, Form, MoneyField, PageHead, Ready, Row, Rows, SelectField, TextField, useToast } from "../ui/kit";
import { ExpenseDialog, ExpenseEditor } from "./Expenses";
import { ExpenseRow, MoneyInputs, PaidBadge, Statement, TransactionRow } from "./shared";
import { TransactionDialog } from "./Transactions";

const OPEN: ServiceStatus[] = ["CONFIRMED", "IN_PROGRESS", "COMPLETED"];
type Modal = "income" | "refund" | "expense" | "cancel" | "complete" | "submit" | "approve" | "send-back" | "reverse" | "adjust" | null;

export function ServicePage() {
  const { id } = useParams();
  const query = useGet<ServiceDetail>(`services/${id}`);
  return <Ready query={query} rows={4}>{(service) => <Detail key={service.id} service={service} />}</Ready>;
}

function Detail({ service }: { service: ServiceDetail }) {
  const me = useMe();
  const admin = me.role === "ADMIN";
  const [modal, setModal] = useState<Modal>(null);
  const [expense, setExpense] = useState<Expense | null>(null);
  const [entry, setEntry] = useState<Transaction | null>(null);
  const settlement = useGet<{ preview: Calculation; history: Settlement[] }>(`services/${service.id}/settlement`);
  const expenses = useGet<Page<Expense>>("expenses", { service: service.id, page_size: 100 });
  const income = useGet<Page<Transaction>>("transactions", { service: service.id, type: "INCOME,REFUND", page_size: 100 });
  const payables = useGet<Page<Payable>>("payables", { service: service.id });
  const open = OPEN.includes(service.status);
  const canSpend = open && (admin || (me.role === "PRODUCER" && me.can_submit_expenses));
  const approved = settlement.data?.history.find((item) => item.status === "APPROVED");
  const close = () => setModal(null);

  return (
    <>
      <PageHead title={service.title}
        note={<span className="flex flex-wrap items-center gap-2"><Badge {...SERVICE_STATUS[service.status]} /> {day(service.event_date)}{service.event_time && `, ${service.event_time}`} · {SERVICE_TYPES[service.service_type]}</span>}
        action={admin && service.status !== "SETTLED" && service.status !== "SETTLEMENT_PENDING" && service.status !== "CANCELLED" && (
          <Link to={`/services/${service.id}/edit`} className={buttonClass()}><Pencil size={16} aria-hidden /> Tahrirlash</Link>
        )} />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-4">
          {admin && <Steps service={service} onOpen={setModal} />}
          <Card title={approved ? "Yakuniy hisob-kitob" : "Hozirgi hisob"}>
            <Ready query={settlement} rows={2}>{(data) => <Statement data={approved ?? data.preview} role={me.role} />}</Ready>
            {approved?.approved_at && <p className="mt-2 border-t border-line pt-3 text-sm text-muted">Tasdiqlangan: {moment(approved.approved_at)}{approved.approved_by_name && `, ${approved.approved_by_name}`}</p>}
            {approved?.adjustments?.map((item) => (
              <p key={item.id} className="mt-2 text-sm">Tuzatish: {ROLES[item.from_party]} → {ROLES[item.to_party]}, <span className="money">{uzs(item.amount)}</span>. {item.reason}</p>
            ))}
            {admin && approved && (
              <div className="mt-4 flex flex-wrap gap-2">
                <Button onClick={() => setModal("adjust")}>Ulushni tuzatish</Button>
                <Button kind="danger" onClick={() => setModal("reverse")}>Storno qilish</Button>
              </div>
            )}
          </Card>
          {Boolean(payables.data?.results.length) && (
            <Card title={admin ? "Ulushlar to'lovi" : "Mening ulushim"} flush>
              <Rows>
                {payables.data?.results.map((item) => (
                  <Row key={item.id} to={`/finance?payable=${item.id}`} title={item.beneficiary} value={uzs(item.remaining)}
                    note={`Ulush ${uzs(item.amount)}, to'langan ${uzs(item.paid_amount)}`} aside={<PaidBadge status={item.status} />} />
                ))}
              </Rows>
            </Card>
          )}
          <Card title="Xarajatlar" flush action={canSpend && <Button kind="quiet" onClick={() => setModal("expense")}>Qo'shish</Button>}>
            <Ready query={expenses} rows={1}>{(data) => data.results.length ? (
              <Rows>{data.results.map((item) => <ExpenseRow key={item.id} expense={item} hideService onClick={() => setExpense(item)} />)}</Rows>
            ) : <Empty title="Xarajat kiritilmagan" />}</Ready>
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Mijoz to'lovi" flush action={admin && open && <Button kind="quiet" onClick={() => setModal("income")}>Tushum</Button>}>
            <div className="px-4 pb-3">
              <p><b className="money text-lg">{uzs(service.received)}</b> <span className="text-muted">/ {uzs(service.agreed_amount)}</span></p>
              <div className="mt-2 flex items-center justify-between">
                <Badge {...PAID_STATUS[service.client_payment_status]} />
                {admin && open && Number(service.received) > 0 && <button type="button" onClick={() => setModal("refund")} className="py-2 text-sm font-semibold text-accent">Mijozga qaytarish</button>}
              </div>
            </div>
            {Boolean(income.data?.results.length) && (
              <div className="border-t border-line"><Rows>{income.data?.results.map((item) => <TransactionRow key={item.id} entry={item} hideService onClick={() => setEntry(item)} />)}</Rows></div>
            )}
          </Card>
          <Card title="Ma'lumotlar">
            <Facts items={[
              ["San'atkor", <Link key="a" to={`/artists/${service.artist}`} className="text-accent">{service.artist_name}</Link>],
              ["Produser", service.producer_name],
              ["Buyurtmachi", service.client_name],
              ["Telefon", service.client_phone && <a key="p" href={`tel:${service.client_phone}`} className="text-accent">{service.client_phone}</a>],
              ["Manzil", service.address],
              ["Komissiya", service.admin_percentage && percent(service.admin_percentage)],
              ["Ulushlar", admin && service.artist_percentage && service.producer_percentage ? `${percent(service.artist_percentage)} / ${percent(service.producer_percentage)}` : ""],
              ["Izoh", service.notes],
              ["Bekor qilish sababi", service.cancel_reason],
            ]} />
          </Card>
          <Files service={service} admin={admin} />
          {settlement.data?.history.some((item) => item.status === "REVERSED") && (
            <Card title="Storno qilingan hisob-kitoblar" flush>
              <Rows>
                {settlement.data.history.filter((item) => item.status === "REVERSED").map((item) => (
                  <Row key={item.id} title={item.reversal_reason} note={item.reversed_at && moment(item.reversed_at)} value={uzs(item.net_profit)} />
                ))}
              </Rows>
            </Card>
          )}
        </div>
      </div>
      {modal === "expense" ? <ExpenseEditor serviceId={service.id} onClose={close} /> : modal && <Action modal={modal} service={service} onClose={close} />}
      {expense && <ExpenseDialog expense={expense} onClose={() => setExpense(null)} />}
      {entry && <TransactionDialog entry={entry} onClose={() => setEntry(null)} />}
    </>
  );
}

/** One clear next step for the current status, with the remaining moves beside it. */
function Steps({ service, onOpen }: { service: ServiceDetail; onOpen: (modal: Modal) => void }) {
  const toast = useToast();
  const move = useChange(() => toast("Holat yangilandi"));
  const go = (status: ServiceStatus) => move.mutate({ path: `services/${service.id}/status`, body: { status } });
  const can = (status: ServiceStatus) => service.transitions.includes(status);
  const hints: Record<ServiceStatus, string> = {
    DRAFT: "Qoralama. Tasdiqlangach san'atkor va produserga xabar boradi.",
    CONFIRMED: "Xizmat tasdiqlangan. Tushum va xarajatlarni kiritishingiz mumkin.",
    IN_PROGRESS: "Tadbir davom etmoqda. Tugagach yakunlang.",
    COMPLETED: "Tushum va xarajatlarni tekshirib, hisob-kitobga yuboring.",
    SETTLEMENT_PENDING: "Summalar muzlatilgan. Hisobni tekshirib tasdiqlang yoki qaytaring.",
    SETTLED: "",
    CANCELLED: "",
  };
  if (!hints[service.status]) return null;
  return (
    <Card>
      <p>{hints[service.status]}</p>
      {move.error && <p role="alert" className="mt-2 text-sm text-bad">{move.error.message}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {can("CONFIRMED") && <Button kind="primary" busy={move.isPending} onClick={() => go("CONFIRMED")}>Tasdiqlash</Button>}
        {can("COMPLETED") && <Button kind="primary" onClick={() => onOpen("complete")}>Yakunlash</Button>}
        {can("IN_PROGRESS") && <Button busy={move.isPending} onClick={() => go("IN_PROGRESS")}>Boshlash</Button>}
        {service.status === "COMPLETED" && <Button kind="primary" onClick={() => onOpen("submit")}>Hisob-kitobga yuborish</Button>}
        {service.status === "SETTLEMENT_PENDING" && (
          <>
            <Button kind="primary" onClick={() => onOpen("approve")}>Hisob-kitobni tasdiqlash</Button>
            <Button onClick={() => onOpen("send-back")}>Qaytarish</Button>
          </>
        )}
        {can("CANCELLED") && <Button kind="danger" onClick={() => onOpen("cancel")}>Bekor qilish</Button>}
      </div>
    </Card>
  );
}

function Action({ modal, service, onClose }: { modal: Exclude<Modal, null | "expense">; service: ServiceDetail; onClose: () => void }) {
  const toast = useToast();
  const change = useChange(() => { toast("Saqlandi"); onClose(); });
  const path = `services/${service.id}`;
  const post = (step: string, body: object = {}) => change.mutate({ path: `${path}/${step}`, body });
  const shared = { busy: change.isPending, error: change.error, onClose };
  const left = Math.max(Number(service.agreed_amount) - Number(service.received), 0);

  switch (modal) {
    case "income":
    case "refund":
      return (
        <Dialog title={modal === "income" ? "Tushum kiritish" : "Mijozga qaytarish"} onClose={onClose}>
          <Form error={change.error} busy={change.isPending} submit={modal === "income" ? "Tushumni saqlash" : "Qaytarishni saqlash"} onSubmit={(values) => post(modal, values)}>
            <MoneyInputs dateName="occurred_on" initial={modal === "income" && left > 0 ? String(left) : ""}
              hint={modal === "income" ? "Mijozdan haqiqatda olingan summa" : `Ko'pi bilan ${uzs(service.received)}`} />
          </Form>
        </Dialog>
      );
    case "complete":
      return <Confirm {...shared} title="Xizmatni yakunlash" text="Tadbir o'tdimi? Yakunlangach ham tushum va xarajat kiritish mumkin." submit="Ha, yakunlash" onConfirm={() => post("status", { status: "COMPLETED" })} />;
    case "cancel":
      return <Confirm {...shared} danger title="Xizmatni bekor qilish" reason="Sabab" text="Bekor qilingan xizmatni qayta tiklab bo'lmaydi. San'atkor va produserga xabar boradi." submit="Xizmatni bekor qilish" onConfirm={(reason) => post("status", { status: "CANCELLED", reason })} />;
    case "submit": {
      const unpaid = change.error?.code === "client_unpaid";
      return (
        <Confirm {...shared} title="Hisob-kitobga yuborish" submit={unpaid ? "Baribir yuborish" : "Yuborish"}
          text={unpaid ? "Hisob faqat haqiqatda tushgan summadan qilinadi. Davom etasizmi?" : "Tasdiqlash tugaguncha tushum, xarajat va foizlarni o'zgartirib bo'lmaydi."}
          onConfirm={() => post("settlement/submit", { accept_unpaid: unpaid })} />
      );
    }
    case "approve":
      return <Confirm {...shared} title="Hisob-kitobni tasdiqlash" text="Tasdiqlangan hisob-kitobni tahrirlab bo'lmaydi, faqat storno qilish yoki ulushni tuzatish mumkin. San'atkor va produserga ulushi haqida xabar boradi." submit="Tasdiqlash" onConfirm={() => post("settlement/approve")} />;
    case "send-back":
      return <Confirm {...shared} title="Hisob-kitobni qaytarish" text="Xizmat “Yakunlangan” holatiga qaytadi va summalarni o'zgartirish mumkin bo'ladi." submit="Qaytarish" onConfirm={() => post("settlement/send-back")} />;
    case "reverse":
      return <Confirm {...shared} danger title="Hisob-kitobni storno qilish" reason="Sabab" text="Ulushlar nolga qaytadi. Avval to'langan pullar tarixda qoladi va keyingi hisob-kitobda inobatga olinadi." submit="Storno qilish" onConfirm={(reason) => post("settlement/reverse", { reason })} />;
    case "adjust": {
      const parties = (Object.keys(ROLES) as Role[]).filter((role) => role !== "PRODUCER" || service.producer);
      const items = options(ROLES).filter((item) => parties.includes(item.value as Role));
      return (
        <Dialog title="Ulushni tuzatish" onClose={onClose}>
          <Form error={change.error} busy={change.isPending} submit="Tuzatishni saqlash" onSubmit={(values) => post("settlement/adjust", values)}>
            <p className="text-sm text-muted">Bir tomon ulushidan boshqasiga o'tkaziladi. Umumiy summa o'zgarmaydi.</p>
            <div className="grid grid-cols-2 gap-3">
              <SelectField label="Kimdan" name="from_party" items={items} defaultValue="ADMIN" />
              <SelectField label="Kimga" name="to_party" items={items} defaultValue="ARTIST" />
            </div>
            <MoneyField label="Summa, UZS" name="amount" required />
            <TextField label="Sabab" name="reason" required maxLength={300} />
          </Form>
        </Dialog>
      );
    }
  }
}

function Files({ service, admin }: { service: ServiceDetail; admin: boolean }) {
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const upload = useChange(() => toast("Fayl yuklandi"));
  const [removing, setRemoving] = useState<{ id: number; name: string } | null>(null);
  const remove = useChange(() => { toast("Fayl o'chirildi"); setRemoving(null); });
  const [failure, setFailure] = useState("");
  if (!admin && service.attachments.length === 0) return null;
  const show = async (id: number) => {
    setFailure("");
    try {
      openFile((await api<{ path: string }>("files/link", { method: "POST", body: { kind: "attachment", id } })).path);
    } catch (error) {
      setFailure((error as Error).message);
    }
  };
  const problem = failure || upload.error?.message;
  return (
    <Card title="Hujjatlar va rasmlar" flush action={admin && (
      <>
        <input ref={input} type="file" hidden accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(event) => {
          const file = event.target.files?.[0];
          if (!file) return;
          const body = new FormData();
          body.set("file", file);
          upload.mutate({ path: `services/${service.id}/attachments`, body });
          event.target.value = "";
        }} />
        <Button kind="quiet" busy={upload.isPending} onClick={() => input.current?.click()}><Paperclip size={16} aria-hidden /> Yuklash</Button>
      </>
    )}>
      {problem && <p role="alert" className="px-4 pb-2 text-sm text-bad">{problem}</p>}
      {service.attachments.length ? (
        <ul className="divide-y divide-line">
          {service.attachments.map((file) => (
            <li key={file.id} className="flex items-center gap-2 pr-2">
              <button type="button" onClick={() => void show(file.id)} className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 text-left hover:bg-sunken">
                <FileText size={18} className="shrink-0 text-muted" aria-hidden />
                <span className="min-w-0 wrap-anywhere">{file.name} <span className="text-sm text-muted">{fileSize(file.size)}</span></span>
              </button>
              {admin && <button type="button" aria-label={`${file.name} faylini o'chirish`} onClick={() => setRemoving(file)} className="grid size-11 place-items-center rounded-lg text-muted hover:bg-bad-soft hover:text-bad"><Trash2 size={17} /></button>}
            </li>
          ))}
        </ul>
      ) : <p className="px-4 pb-4 text-sm text-muted">Shartnoma yoki rasm yuklang: JPG, PNG, WEBP, PDF, 10 MB gacha.</p>}
      {removing && <Confirm danger title="Faylni o'chirish" text={`${removing.name} butunlay o'chiriladi.`} submit="O'chirish" busy={remove.isPending} error={remove.error}
        onConfirm={() => remove.mutate({ path: `services/${service.id}/attachments/${removing.id}`, method: "DELETE" })} onClose={() => setRemoving(null)} />}
    </Card>
  );
}
