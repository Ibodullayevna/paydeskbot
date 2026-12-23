import { useNavigate } from "react-router";
import { moment } from "../lib/format";
import { useChange, useList } from "../lib/query";
import type { Notice } from "../lib/types";
import { Button, cx, Empty, Listing, PageHead } from "../ui/kit";

export function Notifications() {
  const navigate = useNavigate();
  const list = useList<Notice>("notifications");
  const read = useChange();
  const unread = list.items.some((item) => !item.read_at);
  return (
    <>
      <PageHead title="Bildirishnomalar" action={unread && <Button busy={read.isPending} onClick={() => read.mutate({ path: "notifications/unread" })}>Hammasini o'qilgan qilish</Button>} />
      <Listing query={list} empty={<Empty title="Hozircha bildirishnoma yo'q" hint="Xizmat, xarajat va to'lovlar haqidagi xabarlar shu yerda chiqadi." />}>
        {(item) => (
          <li key={item.id}>
            <button type="button" disabled={!item.service} onClick={() => navigate(`/services/${item.service}`)} className="flex w-full gap-3 px-4 py-3 text-left enabled:hover:bg-sunken">
              <span aria-hidden className={cx("mt-2 size-2 shrink-0 rounded-full", item.read_at ? "bg-transparent" : "bg-accent")} />
              <span className="min-w-0">
                <span className={cx("block wrap-anywhere", !item.read_at && "font-semibold")}>{!item.read_at && <span className="sr-only">O'qilmagan: </span>}{item.text}</span>
                <span className="text-sm text-muted">{moment(item.created_at)}</span>
              </span>
            </button>
          </li>
        )}
      </Listing>
    </>
  );
}
