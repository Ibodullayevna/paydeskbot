import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, api, session } from "./api";
import { telegram } from "./telegram";
import type { Me } from "./types";

type State =
  | { phase: "loading" }
  | { phase: "signed-out"; error?: ApiError }
  | { phase: "ready"; me: Me };

interface Auth {
  state: State;
  signIn(path: "auth/telegram" | "auth/login", body: object): Promise<void>;
  signOut(): Promise<void>;
  setMe(me: Me): void;
}

const Context = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [state, setState] = useState<State>({ phase: "loading" });

  const signIn = useCallback(async (path: string, body: object) => {
    const result = await api<{ token: string; user: Me }>(path, { method: "POST", body });
    session.set(result.token);
    setState({ phase: "ready", me: result.user });
  }, []);

  const leave = useCallback(() => {
    session.set(null);
    client.clear();
    setState({ phase: "signed-out" });
  }, [client]);

  useEffect(() => {
    session.onSignedOut(leave);
    const start = async () => {
      if (session.active) return setState({ phase: "ready", me: await api<Me>("auth/me") });
      if (telegram) return signIn("auth/telegram", { init_data: telegram.initData });
      setState({ phase: "signed-out" });
    };
    start().catch((error: ApiError) => setState({ phase: "signed-out", error }));
  }, [leave, signIn]);

  const value = useMemo<Auth>(
    () => ({
      state,
      signIn,
      signOut: async () => {
        await api("auth/logout", { method: "POST" }).catch(() => undefined);
        leave();
      },
      setMe: (me) => setState({ phase: "ready", me }),
    }),
    [state, signIn, leave],
  );
  return <Context value={value}>{children}</Context>;
}

export function useAuth(): Auth {
  const auth = useContext(Context);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

export function useMe(): Me {
  const { state } = useAuth();
  if (state.phase !== "ready") throw new Error("useMe is only available after sign-in");
  return state.me;
}
