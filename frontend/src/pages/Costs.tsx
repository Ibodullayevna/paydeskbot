import { Plus } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { day, money, today } from "../lib/format";
import { CATEGORIES, options } from "../lib/labels";
import { useChange, useList } from "../lib/query";
import type { Cost } from "../lib/types";
import { AmountFields, Badge, Button, cx, Dialog, Empty, Facts, FilterSelect, Form, Listing, Money, PageHead, Row, SelectField, TextField, useToast } from "../ui/kit";
import { ALL_TIME, ArtistFilter, Presets, type Range, Trail, useArtists, VoidButton } from "./shared";

export function Costs() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const artist = params.get("artist") ?? "";
  const [range, setRange] = useState<Range>(ALL_TIME);
  const [category, setCategory] = useState("");
  const [chosen, setChosen] = useState<Cost | null>(null);
  const [editing, setEditing] = useState<Cost | "new" | null>(null);
  const list = useList<Cost>("costs", { artist, category, date_from: range.from, date_to: range.to });
  return (
    <>
      <PageHead title="Qo'shimcha xarajatlar" note="Admin haqidan keyin, xonanda va produser pulidan ayriladi"
        action={me.role === "ADMIN" && <Button kind="primary" onClick={() => setEditing("new")}><Plus size={18} aria-hidden /> Xarajat</Button>} />
      <div className="mb-4 space-y-2">
        <Presets range={range} onChange={setRange} />
        <div className="flex flex-wrap gap-2">
          <ArtistFilter value={artist} onChange={(value) => setParams(value ? { artist: value } : {})} />
          <FilterSelect label="Barcha turlar" value={category} onChange={setCategory} items={options(CATEGORIES)} />
        </div>
      </div>
      <Listing query={list} empty={<Empty title="Xarajat topilmadi" hint="Klip, studiya, reklama kabi xarajatlar shu yerda turadi." />}>
        {(cost) => <CostRow key={cost.id} cost={cost} onClick={() => setChosen(cost)} />}
      </Listing>
      {chosen && !editing && (
        <Dialog title={CATEGORIES[chosen.category]} onClose={() => setChosen(null)}>
          <Money value={chosen.amount} currency={chosen.currency} className="text-2xl font-bold" />
          <div className="mt-3"><Facts items={[["Xonanda", chosen.artist_name], ["Sana", day(chosen.day)], ["Izoh", chosen.note]]} /></div>
          <Trail record={chosen} />
          {me.role === "ADMIN" && !chosen.voided_at && (
            <div className="mt-4 flex flex-wrap gap-2">
              <Button onClick={() => setEditing(chosen)}>Tuzatish</Button>
              <VoidButton path={`costs/${chosen.id}/void`} what="Xarajat" onDone={() => setChosen(null)} />
            </div>
          )}
        </Dialog>
      )}
      {editing && <CostEditor cost={editing === "new" ? undefined : editing} artist={artist} onClose={() => { setEditing(null); setChosen(null); }} />}
    </>
  );
}

export const CostRow = ({ cost, onClick }: { cost: Cost; onClick?: () => void }) => (
  <Row onClick={onClick} title={CATEGORIES[cost.category]} note={[day(cost.day), cost.artist_name, cost.note].filter(Boolean).join(" · ")}
    value={<span className={cx(cost.voided_at && "line-through")}>{money(cost.amount, cost.currency)}</span>}
    aside={cost.voided_at && <Badge tone="neutral" label="Bekor qilingan" />} />
);

function CostEditor({ cost, artist, onClose }: { cost?: Cost; artist: string; onClose: () => void }) {
  const toast = useToast();
  const artists = useArtists(!cost);
  const save = useChange(() => { toast("Saqlandi, balanslar yangilandi"); onClose(); });
  return (
    <Dialog title={cost ? "Xarajatni tuzatish" : "Yangi xarajat"} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Saqlash" onSubmit={(values) => save.mutate(cost ? { path: `costs/${cost.id}`, method: "PATCH", body: values } : { path: "costs", body: values })}>
        {!cost && (
          <div className="grid grid-cols-2 gap-3">
            <SelectField label="Xonanda" name="artist" key={artists.length} defaultValue={artist} required items={artists.map((item) => ({ value: item.id, label: item.full_name }))} />
            <TextField label="Sana" name="day" type="date" defaultValue={today()} max={today()} required />
          </div>
        )}
        <SelectField label="Turi" name="category" defaultValue={cost?.category} items={options(CATEGORIES)} />
        <AmountFields initial={cost?.amount} currency={cost?.currency} />
        <TextField label="Izoh" name="note" defaultValue={cost?.note} maxLength={300} />
        {cost && <TextField label="Tuzatish sababi" name="reason" required minLength={3} maxLength={300} />}
      </Form>
    </Dialog>
  );
}
