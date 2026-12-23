import { Plus } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";
import { day, today, uzs } from "../lib/format";
import { CATEGORIES, EXPENSE_STATUS, options } from "../lib/labels";
import { useBlobUrl, useChange, useDebounced, useGet, useList } from "../lib/query";
import { openFile } from "../lib/telegram";
import type { Expense, ExpenseCategory, Page, Service } from "../lib/types";
import { AreaField, Badge, Button, Check, Confirm, DateRange, Dialog, Empty, Facts, FilterSelect, Form, Listing, MoneyField, PageHead, SearchBox, SelectField, TextField, useToast } from "../ui/kit";
import { ExpenseRow } from "./shared";

export function Expenses() {
  const me = useMe();
  const [query, setQuery] = useSearchParams();
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [chosen, setChosen] = useState<Expense | null>(null);
  const set = (values: Record<string, string>) => setQuery((now) => {
    for (const [name, value] of Object.entries(values)) value ? now.set(name, value) : now.delete(name);
    return now;
  }, { replace: true });
  const get = (name: string) => query.get(name) ?? "";
  const list = useList<Expense>("expenses", { ...Object.fromEntries(query), search: useDebounced(search) });
  const canAdd = me.role === "ADMIN" || (me.role === "PRODUCER" && me.can_submit_expenses);
  return (
    <>
      <PageHead title="Xarajatlar" note={list.data && `${list.count} ta`}
        action={canAdd && <Button kind="primary" onClick={() => setCreating(true)}><Plus size={18} aria-hidden /> Xarajat</Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Xarajat nomi" value={search} onChange={setSearch} />
        <FilterSelect label="Barcha holatlar" value={get("status")} onChange={(status) => set({ status })} items={Object.entries(EXPENSE_STATUS).map(([value, { label }]) => ({ value, label }))} />
        <FilterSelect label="Barcha kategoriyalar" value={get("category")} onChange={(category) => set({ category })} items={options(CATEGORIES)} />
        <DateRange from={get("date_from")} to={get("date_to")} onChange={(date_from, date_to) => set({ date_from, date_to })} />
      </div>
      <Listing query={list} empty={<Empty title={get("status") === "PENDING" ? "Tasdiq kutayotgan xarajat yo'q" : "Xarajat topilmadi"} />}>
        {(expense) => <ExpenseRow key={expense.id} expense={expense} onClick={() => setChosen(expense)} />}
      </Listing>
      {creating && <ExpenseEditor onClose={() => setCreating(false)} />}
      {chosen && <ExpenseDialog expense={chosen} onClose={() => setChosen(null)} />}
    </>
  );
}

/** Creates an expense, or edits one that is still waiting for approval. */
export function ExpenseEditor({ serviceId, expense, onClose }: { serviceId?: number; expense?: Expense; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const [category, setCategory] = useState<ExpenseCategory>(expense?.category ?? "TRANSPORT");
  const save = useChange<Expense>((result) => {
    toast(expense ? "Xarajat yangilandi" : result.status === "APPROVED" ? "Xarajat tasdiqlandi" : "Xarajat tasdiqqa yuborildi");
    onClose();
  });
  const choose = serviceId === undefined && !expense;
  const services = useGet<Page<Service>>("services", { status: "CONFIRMED,IN_PROGRESS,COMPLETED", page_size: 100 }, choose);

  const submit = (values: Record<string, string>, form: FormData) => {
    if (!values.title?.trim()) form.set("title", CATEGORIES[category]);
    if (expense) return save.mutate({ path: `expenses/${expense.id}`, method: "PATCH", body: Object.fromEntries(form) });
    if (serviceId !== undefined) form.set("service", String(serviceId));
    const receipt = form.get("receipt");
    if (receipt instanceof File && receipt.size === 0) form.delete("receipt");
    if (form.get("approve") === "on") form.set("approve", "true");
    save.mutate({ path: "expenses", body: form });
  };

  return (
    <Dialog title={expense ? "Xarajatni tahrirlash" : "Yangi xarajat"} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit={expense ? "Saqlash" : "Xarajatni qo'shish"} onSubmit={submit}>
        {choose && <SelectField label="Xizmat" name="service" placeholder="Tanlang" required items={(services.data?.results ?? []).map((item) => ({ value: item.id, label: `${item.title}, ${day(item.event_date)}` }))} />}
        <MoneyField label="Summa, UZS" name="amount" initial={expense?.amount} required />
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Kategoriya" name="category" value={category} onChange={(event) => setCategory(event.target.value as ExpenseCategory)} items={options(CATEGORIES)} />
          <TextField label="Sana" name="spent_on" type="date" defaultValue={expense?.spent_on ?? today()} max={today()} required />
        </div>
        <TextField label="Nomi" name="title" defaultValue={expense?.title} placeholder={CATEGORIES[category]} maxLength={200} />
        <AreaField label="Izoh (ixtiyoriy)" name="note" rows={2} defaultValue={expense?.note} />
        {!expense && <TextField label="Chek yoki rasm (ixtiyoriy)" name="receipt" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" hint="JPG, PNG, WEBP yoki PDF, 10 MB gacha" style={{ paddingBlock: 8 }} />}
        {!expense && me.role === "ADMIN" && <Check name="approve" defaultChecked label="Darhol tasdiqlash" hint="Hisob-kitobga faqat tasdiqlangan xarajat kiradi" />}
      </Form>
    </Dialog>
  );
}

export function ExpenseDialog({ expense, onClose }: { expense: Expense; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const [step, setStep] = useState<"edit" | "reject" | "void" | null>(null);
  const [failure, setFailure] = useState("");
  const change = useChange<Expense>((result) => { toast(EXPENSE_STATUS[result.status].label); onClose(); });
  const photo = useBlobUrl(expense.has_receipt ? `expenses/${expense.id}/receipt` : null);
  const admin = me.role === "ADMIN";
  const pending = expense.status === "PENDING";
  const post = (action: string, body: object = {}) => change.mutate({ path: `expenses/${expense.id}/${action}`, body });
  const openReceipt = async () => {
    try {
      openFile((await api<{ path: string }>("files/link", { method: "POST", body: { kind: "receipt", id: expense.id } })).path);
    } catch (error) {
      setFailure((error as Error).message);
    }
  };

  if (step === "edit") return <ExpenseEditor expense={expense} onClose={onClose} />;
  if (step) {
    return <Confirm danger title={step === "reject" ? "Xarajatni rad etish" : "Tasdiqlangan xarajatni bekor qilish"} reason="Sabab"
      text={step === "reject" ? "Xarajatni kiritgan foydalanuvchiga sabab yuboriladi." : "Xarajat hisobdan chiqariladi. Tarixda storno yozuvi qoladi."}
      submit={step === "reject" ? "Rad etish" : "Bekor qilish"} busy={change.isPending} error={change.error} onConfirm={(reason) => post(step, { reason })} onClose={onClose} />;
  }
  return (
    <Dialog title={expense.title} onClose={onClose}>
      <p className="money mb-1 text-2xl font-bold">{uzs(expense.amount)}</p>
      <div className="mb-4"><Badge {...EXPENSE_STATUS[expense.status]} /></div>
      <Facts items={[
        ["Xizmat", <Link key="s" to={`/services/${expense.service}`} onClick={onClose} className="text-accent">{expense.service_title}</Link>],
        ["Kategoriya", CATEGORIES[expense.category]], ["Sana", day(expense.spent_on)], ["Kiritgan", expense.submitted_by_name],
        ["Ko'rib chiqqan", expense.decided_by_name], ["Sabab", expense.decision_reason], ["Izoh", expense.note],
      ]} />
      {expense.has_receipt && (
        <div className="mt-4">
          {photo && <img src={photo} alt="Chek" className="mb-2 max-h-72 rounded-lg border border-line" onError={(event) => { event.currentTarget.hidden = true; }} />}
          <Button onClick={() => void openReceipt()}>Chekni ochish</Button>
        </div>
      )}
      {(change.error || failure) && <p role="alert" className="mt-3 text-sm text-bad">{change.error?.message ?? failure}</p>}
      <div className="mt-5 flex flex-wrap gap-2">
        {admin && pending && <Button kind="primary" busy={change.isPending} onClick={() => post("approve")}>Tasdiqlash</Button>}
        {admin && pending && <Button kind="danger" onClick={() => setStep("reject")}>Rad etish</Button>}
        {pending && (admin || expense.submitted_by === me.id) && <Button onClick={() => setStep("edit")}>Tahrirlash</Button>}
        {admin && expense.status === "APPROVED" && <Button kind="danger" onClick={() => setStep("void")}>Bekor qilish</Button>}
      </div>
    </Dialog>
  );
}
