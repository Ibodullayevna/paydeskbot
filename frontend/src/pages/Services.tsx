import { Plus } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { options, SERVICE_STATUS, SERVICE_TYPES } from "../lib/labels";
import { useDebounced, useList } from "../lib/query";
import type { Service } from "../lib/types";
import { buttonClass, DateRange, Empty, FilterSelect, Listing, PageHead, SearchBox } from "../ui/kit";
import { ServiceRow, useArtists } from "./shared";

export function Services() {
  const me = useMe();
  const [query, setQuery] = useSearchParams();
  const [search, setSearch] = useState("");
  const set = (values: Record<string, string>) => setQuery((now) => {
    for (const [name, value] of Object.entries(values)) value ? now.set(name, value) : now.delete(name);
    return now;
  }, { replace: true });
  const get = (name: string) => query.get(name) ?? "";
  const artists = useArtists(me.role !== "ARTIST");
  const list = useList<Service>("services", { ...Object.fromEntries(query), search: useDebounced(search) });
  const filtered = query.size > 0 || search !== "";
  return (
    <>
      <PageHead title="Xizmatlar" note={list.data && `${list.count} ta`}
        action={me.role === "ADMIN" && <Link to="/services/new" className={buttonClass("primary")}><Plus size={18} aria-hidden /> Yangi xizmat</Link>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Xizmat, mijoz yoki san'atkor" value={search} onChange={setSearch} />
        <FilterSelect label="Barcha holatlar" value={get("status")} onChange={(status) => set({ status })}
          items={Object.entries(SERVICE_STATUS).filter(([value]) => me.role === "ADMIN" || value !== "DRAFT").map(([value, { label }]) => ({ value, label }))} />
        <FilterSelect label="Barcha turlar" value={get("service_type")} onChange={(service_type) => set({ service_type })} items={options(SERVICE_TYPES)} />
        {me.role !== "ARTIST" && <FilterSelect label="Barcha san'atkorlar" value={get("artist")} onChange={(artist) => set({ artist })} items={artists.map((a) => ({ value: a.id, label: a.full_name }))} />}
        <DateRange from={get("date_from")} to={get("date_to")} onChange={(date_from, date_to) => set({ date_from, date_to })} />
      </div>
      <Listing query={list} empty={filtered ? <Empty title="Mos xizmat topilmadi" hint="Qidiruv yoki filterlarni o'zgartiring." />
        : <Empty title="Hozircha xizmat yo'q" hint={me.role === "ADMIN" ? "Birinchi xizmatni qo'shing: san'atkor, sana va summa yetarli." : "Yangi xizmat tasdiqlanganda shu yerda ko'rinadi."} />}>
        {(service) => <ServiceRow key={service.id} service={service} />}
      </Listing>
    </>
  );
}
