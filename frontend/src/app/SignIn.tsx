import { useState } from "react";
import type { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { telegram } from "../lib/telegram";
import { Button, Form, TextField } from "../ui/kit";

/** Inside Telegram: a two-factor code or an explanation. In a browser: superadmin sign-in. */
export function SignIn() {
  const { state, signIn } = useAuth();
  const initial = state.phase === "signed-out" ? (state.error ?? null) : null;
  const [error, setError] = useState<ApiError | null>(initial);
  const [busy, setBusy] = useState(false);

  const submit = async (path: "auth/telegram" | "auth/login", body: object) => {
    setBusy(true);
    setError(null);
    try {
      await signIn(path, body);
    } catch (failure) {
      setError(failure as ApiError);
      setBusy(false);
    }
  };

  const needsCode = error?.code === "totp_required" || error?.code === "totp_invalid";
  const code = <TextField label="Tasdiqlash kodi" name="totp_code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required />;
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-5 py-10">
      <img src="/icon.svg" alt="" className="mb-5 size-12" />
      <h1 className="text-2xl font-bold">Hisob-kitob boti</h1>
      {telegram ? (
        needsCode ? (
          <>
            <p className="mt-1 mb-6 text-muted">Autentifikator ilovasidagi 6 xonali kodni kiriting.</p>
            <Form error={error?.code === "totp_invalid" ? error : null} busy={busy} submit="Kirish"
              onSubmit={(values) => void submit("auth/telegram", { init_data: telegram?.initData, ...values })}>{code}</Form>
          </>
        ) : (
          <>
            <p role="alert" className="mt-2 mb-6">{error?.message ?? "Sessiya tugadi."}</p>
            <Button kind="primary" busy={busy} onClick={() => void submit("auth/telegram", { init_data: telegram?.initData })}>Qayta urinish</Button>
          </>
        )
      ) : (
        <>
          <p className="mt-1 mb-6 text-muted">Superadmin kirishi. Admin, xonanda va produserlar Telegram bot orqali kiradi.</p>
          <Form error={error} busy={busy} submit="Kirish" onSubmit={(values) => void submit("auth/login", values)}>
            <TextField label="Login" name="username" autoComplete="username" autoCapitalize="none" required />
            <TextField label="Parol" name="password" type="password" autoComplete="current-password" required />
            {code}
          </Form>
        </>
      )}
    </main>
  );
}
