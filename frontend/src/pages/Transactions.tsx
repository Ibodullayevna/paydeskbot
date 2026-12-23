import { useState } from "react";
import { Link } from "react-router";
import { useMe } from "../lib/auth";
import { day, moment, uzs } from "../lib/format";
import { METHODS, options, TRANSACTION_TYPES } from "../lib/labels";
import { useChange, useDebounced, useList } from "../lib/query";
import type { Role, Transaction, TransactionType } from "../lib/types";
import { Button, Confirm, DateRange, Dialog, Empty, Facts, FilterSelect, Listing, PageHead, SearchBox, useToast } from "../ui/kit";
import { TransactionRow } from "./shared";

const HIDDEN: Record<Role, TransactionType[]> = {
  ADMIN: [], PRODUCER: ["ADMIN_COMMISSION", "ARTIST_PAYOUT"], ARTIST: ["ADMIN_COMMISSION", "PRODUCER_PAYOUT"],
};

export function Transactions() {
  const me = useMe();
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const [chosen, setChosen] = useState<Transaction | null>(null);
  const list = useList<Transaction>("transactions", { type, ...range, search: useDebounced(search) });
  return (
    <>
      <PageHead title="Tranzaksiyalar" note={list.data && `${list.count} ta`} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Xizmat nomi" value={search} onChange={setSearch} />
        <FilterSelect label="Barcha turlar" value={type} onChange={setType} items={options(TRANSACTION_TYPES).filter((item) => !HIDDEN[me.role].includes(item.value as TransactionType))} />
        <DateRange from={range.date_from} to={range.date_to} onChange={(date_from, date_to) => setRange({ date_from, date_to })} />
      </div>
      <Listing query={list} empty={<Empty title="Tranzaksiya topilmadi" />}>
        {(entry) => <TransactionRow key={entry.id} entry={entry} onClick={() => setChosen(entry)} />}
      </Listing>
      {chosen && <TransactionDialog entry={chosen} onClose={() => setChosen(null)} />}
    </>
  );
}

export function TransactionDialog({ entry, onClose }: { entry: Transaction; onClose: () => void }) {
  const me = useMe();
  const toast = useToast();
  const [voiding, setVoiding] = useState(false);
  const change = useChange(() => { toast("Storno yozuvi qo'shildi"); onClose(); });
  const canVoid = me.role === "ADMIN" && !entry.reverses && !entry.is_reversed && (entry.type === "INCOME" || entry.type === "REFUND");
  if (voiding) {
    return <Confirm danger title="Yozuvni storno qilish" reason="Sabab" text="Asl yozuv tarixda qoladi, unga teskari yozuv qo'shiladi." submit="Storno qilish"
      busy={change.isPending} error={change.error} onConfirm={(reason) => change.mutate({ path: `transactions/${entry.id}/void`, body: { reason } })} onClose={onClose} />;
  }
  return (
    <Dialog title={TRANSACTION_TYPES[entry.type]} onClose={onClose}>
      <p className="money mb-4 text-2xl font-bold">{uzs(entry.amount)}</p>
      <Facts items={[
        ["Xizmat", <Link key="s" to={`/services/${entry.service}`} onClick={onClose} className="text-accent">{entry.service_title}</Link>],
        ["San'atkor", entry.artist_name], ["Sana", day(entry.occurred_on)], ["Usul", entry.method && METHODS[entry.method]], ["Izoh", entry.note],
        ["Kiritgan", entry.created_by_name], ["Yozilgan vaqti", moment(entry.created_at)],
        ["Holat", entry.reverses ? `#${entry.reverses} yozuvning stornosi` : entry.is_reversed ? "Storno qilingan" : ""],
      ]} />
      {canVoid && <Button kind="danger" className="mt-5" onClick={() => setVoiding(true)}>Storno qilish</Button>}
    </Dialog>
  );
}
