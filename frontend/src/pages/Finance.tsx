import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { day, isPositive, uzs } from "../lib/format";
import { METHODS, ROLES } from "../lib/labels";
import { useChange, useGet, useList } from "../lib/query";
import type { Dashboard, Payable, Payment } from "../lib/types";
import { Button, Check, Confirm, Dialog, Empty, Facts, FilterSelect, Form, Listing, Money, PageHead, Ready, Row, Tabs, useToast } from "../ui/kit";
import { MoneyInputs, PaidBadge, useArtists } from "./shared";

type View = "debts" | "all" | "payments";

/** Shares to pay and payouts made. Artists and producers see only their own. */
export function Finance() {
  const me = useMe();
  const admin = me.role === "ADMIN";
  const [query, setQuery] = useSearchParams();
  const [view, setView] = useState<View>("debts");
  const [artist, setArtist] = useState("");
  const [payable, setPayable] = useState<Payable | null>(null);
  const [payment, setPayment] = useState<Payment | null>(null);
  const artists = useArtists(admin);
  const dashboard = useGet<Dashboard>("dashboard");
  const payables = useList<Payable>("payables", { status: view === "all" ? "" : "PENDING,PARTIAL", artist });
  const payments = useList<Payment>("payments", { artist });
  const linked = payables.items.find((item) => String(item.id) === query.get("payable"));
  const shown = payable ?? linked;

  return (
    <>
      <PageHead title={admin ? "To'lovlar" : me.role === "ARTIST" ? "Mening balansim" : "Mening ulushim"} />
      <Ready query={dashboard} rows={1}>
        {({ totals }) => (
          <section className="mb-4 rounded-xl border border-line bg-surface p-4">
            <p className="text-sm text-muted">{admin ? "To'lanmagan ulushlar" : "Olishim kerak"}</p>
            <Money value={totals.remaining} className="block text-3xl font-bold" />
            <p className="mt-2 text-sm text-muted">Jami ulush <span className="money font-semibold text-ink">{uzs(totals.due)}</span>, to'langan <span className="money font-semibold text-ink">{uzs(totals.paid)}</span></p>
            {isPositive(totals.overpaid) && <p className="mt-1 text-sm text-warn">Ortiqcha to'langan: {uzs(totals.overpaid)}</p>}
          </section>
        )}
      </Ready>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Tabs label="Ko'rinish" value={view} onChange={setView} items={[{ value: "debts", label: "Qarzdorlik" }, { value: "all", label: "Barcha ulushlar" }, { value: "payments", label: "To'lovlar tarixi" }]} />
        {admin && <FilterSelect label="Barcha san'atkorlar" value={artist} onChange={setArtist} items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />}
      </div>
      {view === "payments" ? (
        <Listing query={payments} empty={<Empty title="Hozircha to'lov yo'q" />}>
          {(item) => <Row key={item.id} onClick={() => setPayment(item)} title={admin ? item.payable.beneficiary : item.payable.service_title} value={uzs(item.amount)}
            note={[day(item.paid_on), METHODS[item.method], admin && item.payable.service_title].filter(Boolean).join(" · ")} aside={<PaidBadge status={item.status} />} />}
        </Listing>
      ) : (
        <Listing query={payables} empty={<Empty title={view === "debts" ? "Qarzdorlik yo'q" : "Hozircha ulush hisoblanmagan"} hint="Ulushlar hisob-kitob tasdiqlangach paydo bo'ladi." />}>
          {(item) => <Row key={item.id} onClick={() => setPayable(item)} title={admin ? item.beneficiary : item.service_title} value={uzs(view === "all" ? item.amount : item.remaining)}
            note={[day(item.event_date), admin && `${ROLES[item.party]} · ${item.service_title}`].filter(Boolean).join(" · ")} aside={<PaidBadge status={item.status} />} />}
        </Listing>
      )}
      {shown && <PayableDialog payable={shown} admin={admin} onClose={() => { setPayable(null); setQuery({}, { replace: true }); }} />}
      {payment && <PaymentDialog payment={payment} admin={admin} onClose={() => setPayment(null)} />}
    </>
  );
}

function PayableDialog({ payable, admin, onClose }: { payable: Payable; admin: boolean; onClose: () => void }) {
  const toast = useToast();
  const pay = useChange(() => { toast("To'lov qayd etildi"); onClose(); });
  const canPay = admin && isPositive(payable.remaining);
  return (
    <Dialog title={payable.beneficiary} onClose={onClose}>
      <Facts items={[
        ["Xizmat", <Link key="s" to={`/services/${payable.service}`} onClick={onClose} className="text-accent">{payable.service_title}</Link>],
        ["Ulush", uzs(payable.amount)], ["To'langan", uzs(payable.paid_amount)], ["Qoldiq", <b key="r">{uzs(payable.remaining)}</b>],
      ]} />
      {canPay && (
        <div className="mt-5 border-t border-line pt-4">
          <h3 className="mb-3 font-semibold">To'lov qayd etish</h3>
          <Form error={pay.error} busy={pay.isPending} submit="To'lovni saqlash"
            onSubmit={({ in_transit, ...values }) => pay.mutate({ path: "payments", body: { ...values, payable: payable.id, completed: in_transit !== "on" } })}>
            <MoneyInputs dateName="paid_on" initial={payable.remaining} hint="Qisman to'lash uchun summani kamaytiring" />
            <Check name="in_transit" label="Pul hali yo'lda" hint="Keyin tasdiqlaysiz yoki bekor qilasiz" />
          </Form>
        </div>
      )}
    </Dialog>
  );
}

function PaymentDialog({ payment, admin, onClose }: { payment: Payment; admin: boolean; onClose: () => void }) {
  const toast = useToast();
  const [step, setStep] = useState<"fail" | "cancel" | null>(null);
  const change = useChange(() => { toast("Saqlandi"); onClose(); });
  const post = (action: string, body: object = {}) => change.mutate({ path: `payments/${payment.id}/${action}`, body });
  if (step) {
    return <Confirm danger title={step === "fail" ? "To'lov amalga oshmadi" : "To'lovni bekor qilish"} reason="Sabab"
      text={payment.status === "PAID" ? "Yozuv storno qilinadi va qarz qayta tiklanadi. Oluvchiga xabar boradi." : "Bu summa qayta to'lash uchun ochiladi."}
      submit="Tasdiqlash" busy={change.isPending} error={change.error} onConfirm={(reason) => post(step, { reason })} onClose={onClose} />;
  }
  return (
    <Dialog title="To'lov" onClose={onClose}>
      <p className="money mb-1 text-2xl font-bold">{uzs(payment.amount)}</p>
      <div className="mb-4"><PaidBadge status={payment.status} /></div>
      <Facts items={[
        ["Oluvchi", payment.payable.beneficiary],
        ["Xizmat", <Link key="s" to={`/services/${payment.payable.service}`} onClick={onClose} className="text-accent">{payment.payable.service_title}</Link>],
        ["Sana", day(payment.paid_on)], ["Usul", METHODS[payment.method]], ["Izoh", payment.note], ["Sabab", payment.status_reason],
      ]} />
      {change.error && <p role="alert" className="mt-3 text-sm text-bad">{change.error.message}</p>}
      {admin && (
        <div className="mt-5 flex flex-wrap gap-2">
          {payment.status === "PENDING" && <Button kind="primary" busy={change.isPending} onClick={() => post("confirm")}>Pul yetib bordi</Button>}
          {payment.status === "PENDING" && <Button onClick={() => setStep("fail")}>Amalga oshmadi</Button>}
          {(payment.status === "PENDING" || payment.status === "PAID") && <Button kind="danger" onClick={() => setStep("cancel")}>Bekor qilish</Button>}
        </div>
      )}
    </Dialog>
  );
}
