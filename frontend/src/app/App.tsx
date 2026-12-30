import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ComponentType, lazy } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router";
import type { ApiError } from "../lib/api";
import { AuthProvider, useAuth } from "../lib/auth";
import type { Role } from "../lib/types";
import { buttonClass, Empty, Loading, ToastProvider } from "../ui/kit";
import { Layout } from "./Layout";
import { SignIn } from "./SignIn";

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      // Calculations written in Telegram groups appear on their own. Hidden tabs do not poll.
      refetchInterval: 10_000,
      retry: (count, error) => count < 2 && ((error as ApiError).status === 0 || (error as ApiError).status >= 500),
    },
  },
});

const page = <N extends string>(load: () => Promise<Record<N, ComponentType>>, name: N) => lazy(async () => ({ default: (await load())[name] }));

const Dashboard = page(() => import("../pages/Dashboard"), "Dashboard");
const Orders = page(() => import("../pages/Orders"), "Orders");
const Costs = page(() => import("../pages/Costs"), "Costs");
const Day = page(() => import("../pages/Day"), "Day");
const Balances = page(() => import("../pages/Balances"), "Balances");
const Groups = page(() => import("../pages/Groups"), "Groups");
const Reports = page(() => import("../pages/Reports"), "Reports");
const Artists = page(() => import("../pages/People"), "Artists");
const ArtistPage = page(() => import("../pages/People"), "ArtistPage");
const Producers = page(() => import("../pages/People"), "Producers");
const ProducerPage = page(() => import("../pages/People"), "ProducerPage");
const Notifications = page(() => import("../pages/Notifications"), "Notifications");
const Settings = page(() => import("../pages/Settings"), "Settings");
const Profile = page(() => import("../pages/Profile"), "Profile");

const ROUTES: { path: string; Page: ComponentType; roles?: Role[] }[] = [
  { path: "/", Page: Dashboard },
  { path: "/orders", Page: Orders },
  { path: "/costs", Page: Costs, roles: ["ADMIN", "PRODUCER", "ARTIST"] },
  { path: "/day", Page: Day },
  { path: "/balances", Page: Balances, roles: ["ADMIN", "PRODUCER", "ARTIST"] },
  { path: "/groups", Page: Groups, roles: ["ADMIN", "MANAGER"] },
  { path: "/reports", Page: Reports },
  { path: "/artists", Page: Artists, roles: ["ADMIN", "MANAGER", "PRODUCER"] },
  { path: "/artists/:id", Page: ArtistPage },
  { path: "/producers", Page: Producers, roles: ["ADMIN"] },
  { path: "/producers/:id", Page: ProducerPage },
  { path: "/notifications", Page: Notifications },
  { path: "/settings", Page: Settings, roles: ["ADMIN"] },
  { path: "/profile", Page: Profile },
];

/** Hides pages a role does not use. The server enforces access on its own. */
function Pages() {
  const { state } = useAuth();
  if (state.phase === "loading") return <div className="mx-auto max-w-lg p-4 pt-10"><Loading /></div>;
  if (state.phase === "signed-out") return <SignIn />;
  return (
    <Routes>
      <Route element={<Layout />}>
        {ROUTES.filter((route) => !route.roles || route.roles.includes(state.me.role)).map(({ path, Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Empty title="Sahifa topilmadi" action={<Link to="/" className={buttonClass()}>Asosiy sahifa</Link>} />} />
      </Route>
    </Routes>
  );
}

export const App = () => (
  <QueryClientProvider client={client}>
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter><Pages /></BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  </QueryClientProvider>
);
