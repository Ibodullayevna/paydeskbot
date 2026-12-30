import { useState } from "react";
import { Link } from "react-router";
import { useMe } from "../lib/auth";
import { day } from "../lib/format";
import { useGet, useList } from "../lib/query";
import type { ByCurrency, Dashboard as Data, Order, Party } from "../lib/types";
import { Amounts, buttonClass, Card, Empty, PageHead, Ready, Rows, Stat, Tabs } from "../ui/kit";
import { OrderDialog } from "./Orders";
import { SeriesCharts } from "./Reports";
import { currenciesOf, OrderRow, pick } from "./shared";

export function Dashboard() {
  const me = useMe();
  const query = useGet<Data>("dashboard");
  return (
    <>
      <PageHead title={me.role === "ADMIN" ? "Umumiy holat" : `Salom, ${me.full_name.split(" ")[0]}`} note={query.data && `Bugun, ${day(query.data.date)}`} />
      <Ready query={query}>{(data) => <Body data={data} />}</Ready>
    </>
  );
}

type Span = "today" | "week" | "month";

function Body({ data }: { data: Data }) {
  const me = useMe();
  const [span, setSpan] = useState<Span>("today");
  const { orders, totals } = data[span];
  const due = currenciesOf(data.outstanding);
  const oldest = due.flatMap(([, item]) => item.days).sort()[0];
  const balance = (party: Party): ByCurrency<string> => Object.fromEntries(currenciesOf(data.balances ?? {}).map(([currency, row]) => [currency, row[party]]));
  const own: Party | null = me.role === "ARTIST" ? "ARTIST" : me.role === "PRODUCER" ? "PRODUCER" : null;
  return (
    <div className="space-y-4">
      {own && (
        <section className="rounded-xl border border-line bg-surface p-4 lg:p-5">
          <p className="text-sm text-muted">Mening balansim</p>
          <Amounts values={balance(own)} className="text-3xl font-bold" />
          <Link to="/balances" className="mt-2 inline-block py-1 text-sm font-semibold text-accent">Harakatlar tarixi</Link>
        </section>
      )}
      {(due.length > 0 || Boolean(data.unresolved)) && (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-warn-soft p-4">
          <div className="space-y-1">
            {due.length > 0 && <div><span className="text-sm">Hali topshirilmagan pul</span><Amounts values={Object.fromEntries(due.map(([currency, item]) => [currency, item.amount]))} className="text-xl font-bold" /></div>}
            {Boolean(data.unresolved) && <p className="text-sm"><Link to="/groups?tab=messages" className="font-semibold text-accent">{data.unresolved} ta xabar</Link> aniqlashtirilishi kerak</p>}
          </div>
          {due.length > 0 && <Link to={`/day?date=${oldest}`} className={buttonClass(me.role === "ADMIN" ? "primary" : "secondary")}>{me.role === "ADMIN" ? "Pulni qabul qilish" : "Ko'rish"}</Link>}
        </section>
      )}
      <Tabs label="Davr" value={span} onChange={setSpan} items={[{ value: "today", label: "Bugun" }, { value: "week", label: "Bu hafta" }, { value: "month", label: "Bu oy" }]} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Kirim" values={pick(totals, "income")} />
        <Stat label="To'y xarajatlari" values={pick(totals, "spent")} />
        <Stat label="Admin haqi" values={pick(totals, "admin_fee")} />
        <Stat label="Sof summa" values={pick(totals, "net")} />
        <Stat label="Qabul qilingan pul" values={pick(totals, "received")} />
        <Stat label="Kamomad" values={pick(totals, "shortage")} />
        <Stat label="To'ylar" text={`${orders} ta`} to="/orders" />
        {me.role === "ARTIST" ? <Stat label="Mening ulushim" values={pick(totals, "artist_share")} />
          : me.role === "PRODUCER" ? <Stat label="Mening ulushim" values={pick(totals, "producer_share")} />
          : <Stat label="Xonandalar" text={`${data.artists} ta`} to="/artists" />}
      </div>
      {me.role === "ADMIN" && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Xonandalar balansi" values={balance("ARTIST")} to="/balances" />
          <Stat label="Produser balansi" values={balance("PRODUCER")} to="/balances" />
          <Stat label="To'lanmagan admin haqi" values={balance("ADMIN")} to="/balances" />
        </div>
      )}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        <SeriesCharts series={data.series} period="day" />
        <Recent />
      </div>
    </div>
  );
}

function Recent() {
  const list = useList<Order>("orders", { page_size: 6 });
  const [chosen, setChosen] = useState<Order | null>(null);
  return (
    <Card title="So'nggi to'ylar" flush action={<Link to="/orders" className="py-2 text-sm font-semibold text-accent">Barchasi</Link>}>
      <Ready query={list} rows={2}>
        {() => (list.items.length ? <Rows>{list.items.map((order) => <OrderRow key={order.id} order={order} onClick={() => setChosen(order)} />)}</Rows>
          : <Empty title="Hozircha to'y yo'q" hint="Guruhga yozilgan hisob-kitob shu yerda o'zi paydo bo'ladi." />)}
      </Ready>
      {chosen && <OrderDialog order={chosen} onClose={() => setChosen(null)} />}
    </Card>
  );
}
