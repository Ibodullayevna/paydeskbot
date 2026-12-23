import { useState } from "react";
import { Link } from "react-router";
import { useAuth, useMe } from "../lib/auth";
import { ROLES } from "../lib/labels";
import { useChange } from "../lib/query";
import type { Me } from "../lib/types";
import { Button, Card, Check, Dialog, Facts, Form, PageHead, TextField, useToast } from "../ui/kit";

export function Profile() {
  const me = useMe();
  const { setMe, signOut } = useAuth();
  const toast = useToast();
  const [leaving, setLeaving] = useState(false);
  const save = useChange<Me>((result) => { setMe(result); toast("Saqlandi"); });
  const own = me.artist_id ? `/artists/${me.artist_id}` : me.producer_id ? `/producers/${me.producer_id}` : null;
  return (
    <div className="max-w-xl">
      <PageHead title="Profil" />
      <div className="space-y-4">
        <Card>
          <Facts items={[["Ism familiya", me.full_name], ["Rol", ROLES[me.role]], ["Telefon", me.phone], ["Telegram ID", me.telegram_id]]} />
          {own && <Link to={own} className="mt-4 inline-block py-2 text-sm font-semibold text-accent">Moliyaviy sahifam</Link>}
        </Card>
        <Card title="Bildirishnomalar">
          <Check label="Telegram bot orqali xabar olish" hint="Ilovadagi xabarlar har doim saqlanadi" checked={me.telegram_notifications} disabled={save.isPending}
            onChange={(event) => save.mutate({ path: "auth/me", method: "PATCH", body: { telegram_notifications: event.target.checked } })} />
          {save.error && <p role="alert" className="text-sm text-bad">{save.error.message}</p>}
        </Card>
        {me.role === "ADMIN" && <Security me={me} setMe={setMe} />}
        <Button kind="danger" busy={leaving} onClick={() => { setLeaving(true); void signOut(); }}>Chiqish</Button>
      </div>
    </div>
  );
}

function Security({ me, setMe }: { me: Me; setMe: (me: Me) => void }) {
  const toast = useToast();
  const [dialog, setDialog] = useState<"enable" | "disable" | "password" | null>(null);
  const done = (result: Me) => { setMe(result); setDialog(null); toast("Saqlandi"); };
  const setup = useChange<{ qr: string; secret: string }>(() => setDialog("enable"));
  const change = useChange<Me>(done);
  const open = (name: "disable" | "password") => { change.reset(); setDialog(name); };
  const code = <TextField label="Ilovadagi 6 xonali kod" name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required />;
  return (
    <Card title="Xavfsizlik">
      <p className="text-sm text-muted">Brauzer orqali kirish uchun parol va ikki bosqichli tasdiqlash ikkalasi ham kerak. Tasdiqlash yoqilsa, Telegram orqali kirishda ham kod so'raladi.</p>
      <ul className="my-3 space-y-1 text-sm">
        <li>Ikki bosqichli tasdiqlash: <b>{me.totp_enabled ? "yoqilgan" : "o'chirilgan"}</b></li>
        <li>Brauzer uchun login: <b>{me.username ?? "o'rnatilmagan"}</b></li>
      </ul>
      <div className="flex flex-wrap gap-2">
        {me.totp_enabled ? <Button kind="danger" onClick={() => open("disable")}>Tasdiqlashni o'chirish</Button>
          : <Button kind="primary" busy={setup.isPending} onClick={() => { change.reset(); setup.mutate({ path: "auth/totp/setup" }); }}>Tasdiqlashni yoqish</Button>}
        <Button onClick={() => open("password")}>Login va parol</Button>
      </div>
      {setup.error && <p role="alert" className="mt-2 text-sm text-bad">{setup.error.message}</p>}
      {dialog === "enable" && setup.data && (
        <Dialog title="Ikki bosqichli tasdiqlash" onClose={() => setDialog(null)}>
          <p className="mb-3">Google Authenticator yoki shunga o'xshash ilovada QR kodni skanerlang.</p>
          <img src={setup.data.qr} alt="Autentifikator uchun QR kod" className="mx-auto size-52 rounded-lg bg-white" />
          <p className="my-3 text-center text-sm break-all text-muted select-all">{setup.data.secret}</p>
          <Form error={change.error} busy={change.isPending} submit="Yoqish" onSubmit={(body) => change.mutate({ path: "auth/totp/enable", body })}>{code}</Form>
        </Dialog>
      )}
      {dialog === "disable" && (
        <Dialog title="Tasdiqlashni o'chirish" onClose={() => setDialog(null)}>
          <Form kind="danger" error={change.error} busy={change.isPending} submit="O'chirish" onSubmit={(body) => change.mutate({ path: "auth/totp/disable", body })}>
            <p>Bundan keyin brauzer orqali kirib bo'lmaydi.</p>
            {code}
          </Form>
        </Dialog>
      )}
      {dialog === "password" && (
        <Dialog title="Brauzer uchun login va parol" onClose={() => setDialog(null)}>
          <Form error={change.error} busy={change.isPending} submit="Saqlash" onSubmit={(body) => change.mutate({ path: "auth/password", body })}>
            <TextField label="Login" name="username" defaultValue={me.username ?? ""} autoComplete="username" autoCapitalize="none" required />
            <TextField label="Yangi parol" name="password" type="password" autoComplete="new-password" minLength={12} hint="Kamida 12 belgi" required />
          </Form>
        </Dialog>
      )}
    </Card>
  );
}
