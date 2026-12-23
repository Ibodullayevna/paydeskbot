import { useState } from "react";
import { useChange } from "../lib/query";
import { Button, useToast } from "../ui/kit";

/** Creates a one-time link that connects a person's Telegram account to their profile. */
export function InviteButton({ userId, linked }: { userId: number; linked: boolean }) {
  const toast = useToast();
  const [link, setLink] = useState("");
  const create = useChange<{ link: string }>((result) => setLink(result.link));
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      toast("Havola nusxalandi");
    } catch {
      toast("Havolani belgilab nusxalang");
    }
  };
  if (link) {
    return (
      <div className="space-y-2">
        <p className="rounded-lg bg-sunken p-3 text-sm break-all select-all">{link}</p>
        <Button onClick={() => void copy()}>Nusxalash</Button>
        <p className="text-sm text-muted">Bir marta ishlaydi. Faqat shu odamga yuboring.</p>
      </div>
    );
  }
  return (
    <>
      <Button busy={create.isPending} onClick={() => create.mutate({ path: `users/${userId}/invite` })}>{linked ? "Boshqa Telegramga ulash" : "Telegram taklif havolasi"}</Button>
      {create.error && <p role="alert" className="mt-2 text-sm text-bad">{create.error.message}</p>}
    </>
  );
}
