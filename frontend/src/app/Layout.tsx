import { BarChart3, Bell, CalendarCheck, LayoutGrid, type LucideIcon, Menu, MessagesSquare, Mic2, Music, Receipt, Settings, UserRound, Users, Wallet } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useMe } from "../lib/auth";
import { ROLES } from "../lib/labels";
import { useGet } from "../lib/query";
import { telegram } from "../lib/telegram";
import type { Role } from "../lib/types";
import { cx, Dialog, Loading } from "../ui/kit";

interface Item {
  to: string;
  label: string;
  icon: LucideIcon;
}

const I = {
  home: { to: "/", label: "Asosiy", icon: LayoutGrid },
  orders: { to: "/orders", label: "To'ylar", icon: Music },
  day: { to: "/day", label: "Kun yakuni", icon: CalendarCheck },
  balances: { to: "/balances", label: "Balanslar", icon: Wallet },
  reports: { to: "/reports", label: "Hisobotlar", icon: BarChart3 },
  costs: { to: "/costs", label: "Xarajatlar", icon: Receipt },
  artists: { to: "/artists", label: "Xonandalar", icon: Mic2 },
  producers: { to: "/producers", label: "Produserlar", icon: Users },
  groups: { to: "/groups", label: "Guruhlar", icon: MessagesSquare },
  notifications: { to: "/notifications", label: "Bildirishnomalar", icon: Bell },
  settings: { to: "/settings", label: "Sozlamalar", icon: Settings },
  profile: { to: "/profile", label: "Profil", icon: UserRound },
} satisfies Record<string, Item>;

/** The first four are the bottom bar on phones; the rest open under "Yana". */
const NAV: Record<Role, Item[]> = {
  ADMIN: [I.home, I.orders, I.day, I.balances, I.reports, I.costs, I.artists, I.producers, I.groups, I.notifications, I.settings, I.profile],
  MANAGER: [I.home, I.orders, I.day, { ...I.groups, label: "Xabarlar" }, I.reports, I.artists, I.notifications, I.profile],
  PRODUCER: [I.home, I.reports, I.balances, I.artists, I.orders, I.costs, I.day, I.notifications, I.profile],
  ARTIST: [I.home, I.reports, { ...I.balances, label: "Balansim" }, I.orders, I.costs, I.day, I.notifications, I.profile],
};

export function Layout() {
  const me = useMe();
  const items = NAV[me.role];
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [more, setMore] = useState(false);
  const { data } = useGet<{ unread: number }>("notifications/unread");
  const unread = data?.unread ?? 0;

  useEffect(() => {
    window.scrollTo(0, 0);
    setMore(false);
    if (!telegram?.isVersionAtLeast("6.1") || pathname === "/") return;
    const button = telegram.BackButton;
    const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate("/"));
    button.show();
    button.onClick(back);
    return () => {
      button.offClick(back);
      button.hide();
    };
  }, [pathname, navigate]);

  const isCurrent = (to: string) => (to === "/" ? pathname === "/" : pathname.startsWith(to));

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col overflow-y-auto border-r border-line bg-surface p-3 lg:flex">
        <Brand />
        <nav aria-label="Asosiy menyu" className="mt-4 space-y-0.5">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === "/"}
              className={({ isActive }) => cx("flex min-h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium", isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-sunken hover:text-ink")}>
              <item.icon size={18} aria-hidden /> <span className="flex-1">{item.label}</span>
              {item === I.notifications && <Unread count={unread} />}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto px-3 pt-4 text-sm">
          <p className="font-semibold">{me.full_name}</p>
          <p className="text-muted">{ROLES[me.role]}</p>
        </div>
      </aside>

      <div className="min-w-0">
        <div className="flex items-center justify-between border-b border-line bg-surface px-4 py-1.5 lg:hidden">
          <Brand />
          <Link to="/notifications" aria-label={`Bildirishnomalar, o'qilmagan: ${unread}`} className="relative grid size-11 place-items-center rounded-lg hover:bg-sunken">
            <Bell size={20} aria-hidden />
            <span className="absolute top-1 right-0"><Unread count={unread} /></span>
          </Link>
        </div>
        <main className="mx-auto max-w-5xl px-4 pt-5 pb-28 lg:px-8 lg:pt-8 lg:pb-12">
          <Suspense fallback={<Loading />}><Outlet /></Suspense>
        </main>
      </div>

      <nav aria-label="Pastki menyu" className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden">
        {items.slice(0, 4).map((item) => (
          <Link key={item.to} to={item.to} aria-current={isCurrent(item.to) ? "page" : undefined} className={tab(isCurrent(item.to))}>
            <item.icon size={21} aria-hidden /> {item.label}
          </Link>
        ))}
        <button type="button" onClick={() => setMore(true)} className={tab(items.slice(4).some((item) => isCurrent(item.to)))}>
          <Menu size={21} aria-hidden /> Yana
        </button>
      </nav>
      {more && (
        <Dialog title="Barcha bo'limlar" onClose={() => setMore(false)}>
          <ul className="grid grid-cols-2 gap-2">
            {items.slice(4).map((item) => (
              <li key={item.to}>
                <Link to={item.to} onClick={() => setMore(false)} className="flex min-h-13 items-center gap-3 rounded-lg border border-line px-3 text-sm font-medium hover:bg-sunken">
                  <item.icon size={19} className="text-accent" aria-hidden /> {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </div>
  );
}

const tab = (active: boolean) => cx("flex min-h-15 flex-col items-center justify-center gap-0.5 text-xs font-medium", active ? "text-accent" : "text-muted");

const Brand = () => (
  <Link to="/" className="flex min-h-11 items-center gap-2.5 px-1 font-bold lg:px-3">
    <img src="/icon.svg" alt="" className="size-7" /> Hisob-kitob boti
  </Link>
);

const Unread = ({ count }: { count: number }) =>
  count > 0 ? <span className="money inline-block min-w-5 rounded-full bg-bad px-1.5 text-center text-xs leading-5 font-bold text-surface">{count > 99 ? "99+" : count}</span> : null;
