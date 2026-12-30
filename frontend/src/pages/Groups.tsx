import { useState } from "react";
import { useSearchParams } from "react-router";
import { useMe } from "../lib/auth";
import { day, moment } from "../lib/format";
import { MESSAGE_STATUS } from "../lib/labels";
import { useChange, useGet, useList } from "../lib/query";
import type { Group, GroupMessage } from "../lib/types";
import { Badge, Button, Card, Dialog, Empty, FilterSelect, Form, Listing, PageHead, Ready, Row, Rows, SelectField, Tabs, useToast } from "../ui/kit";
import { ArtistFilter, useArtists } from "./shared";

export function Groups() {
  const me = useMe();
  const [params, setParams] = useSearchParams();
  const messages = me.role !== "ADMIN" || params.get("tab") === "messages";
  return (
    <>
      <PageHead title={me.role === "ADMIN" ? "Guruhlar" : "Xabarlar"} note={messages ? "Guruhga yozilgan hisob-kitoblar" : "Har bir Telegram guruh bitta xonandaga tegishli"} />
      {me.role === "ADMIN" && (
        <div className="mb-4 max-w-sm"><Tabs label="Bo'lim" value={messages ? "messages" : "groups"} onChange={(tab) => setParams({ tab }, { replace: true })} items={[{ value: "groups", label: "Guruhlar" }, { value: "messages", label: "Xabarlar" }]} /></div>
      )}
      {messages ? <Messages /> : <GroupList />}
    </>
  );
}

function GroupList() {
  const query = useGet<{ groups: Group[]; bot_reads_all: boolean | null }>("groups");
  const [chosen, setChosen] = useState<Group | null>(null);
  return (
    <Ready query={query}>
      {({ groups, bot_reads_all }) => (
        <div className="space-y-4">
          <Card title="Yangi guruh ulash">
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              <li>Xonanda uchun Telegram guruh oching va botni unga qo'shing.</li>
              <li>Guruh sozlamasida botni administrator qiling, shunda u hamma xabarni o'qiydi.</li>
              <li>Guruh pastda paydo bo'ladi, uni xonandaga biriktiring.</li>
            </ol>
          </Card>
          <Card title="Bot qo'shilgan guruhlar" flush>
            {groups.length ? (
              <Rows>
                {groups.map((group) => (
                  <Row key={group.id} onClick={() => setChosen(group)} title={group.title} note={group.artist_name ? `Xonanda: ${group.artist_name}` : "Xonandaga biriktirilmagan, hisob-kitob saqlanmaydi"}
                    aside={!group.is_member ? <Badge tone="bad" label="Bot chiqarilgan" /> : !group.is_admin && !bot_reads_all ? <Badge tone="warn" label="Bot admin emas" /> : group.artist ? <Badge tone="good" label="Ishlayapti" /> : <Badge tone="warn" label="Biriktirilmagan" />} />
                ))}
              </Rows>
            ) : <Empty title="Bot hali guruhga qo'shilmagan" />}
          </Card>
          {chosen && <LinkGroup group={chosen} onClose={() => setChosen(null)} />}
        </div>
      )}
    </Ready>
  );
}

function LinkGroup({ group, onClose }: { group: Group; onClose: () => void }) {
  const toast = useToast();
  const artists = useArtists();
  const save = useChange(() => { toast("Saqlandi"); onClose(); });
  return (
    <Dialog title={group.title} onClose={onClose}>
      <Form error={save.error} busy={save.isPending} submit="Saqlash" onSubmit={(values) => save.mutate({ path: `groups/${group.id}`, method: "PATCH", body: { artist: values.artist || null } })}>
        <SelectField key={artists.length} label="Xonanda" name="artist" defaultValue={group.artist ?? ""} placeholder="Biriktirilmagan" items={artists.map((item) => ({ value: item.id, label: item.full_name }))}
          hint="Oldingi hisob-kitoblar o'z xonandasida qoladi." />
        <p className="text-sm text-muted">Guruh ID: {group.chat_id}</p>
      </Form>
    </Dialog>
  );
}

function Messages() {
  const [status, setStatus] = useState("OPEN");
  const [artist, setArtist] = useState("");
  const [chosen, setChosen] = useState<GroupMessage | null>(null);
  const list = useList<GroupMessage>("messages", { status, artist });
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <FilterSelect label="Barcha xabarlar" value={status} onChange={setStatus} items={[{ value: "OPEN", label: "Hal qilinmagan" }, ...Object.entries(MESSAGE_STATUS).map(([value, { label }]) => ({ value, label }))]} />
        <ArtistFilter value={artist} onChange={setArtist} />
      </div>
      <Listing query={list} empty={<Empty title={status === "OPEN" ? "Hal qilinmagan xabar yo'q" : "Xabar topilmadi"} />}>
        {(item) => (
          <Row key={item.id} onClick={() => setChosen(item)} title={`${item.artist_name}: ${item.text.split("\n")[0]}`} note={[item.sender_name, moment(item.sent_at), item.problem.split("\n")[0]].filter(Boolean).join(" · ")}
            aside={<><Badge {...MESSAGE_STATUS[item.status]} />{item.has_error && <Badge tone="bad" label="Admin xato hisoblagan" />}</>} />
        )}
      </Listing>
      {chosen && <MessageDialog message={chosen} onClose={() => setChosen(null)} />}
    </>
  );
}

function MessageDialog({ message, onClose }: { message: GroupMessage; onClose: () => void }) {
  const toast = useToast();
  const [reply, setReply] = useState("");
  const confirm = useChange<{ reply: string; message: GroupMessage }>((result) => {
    if (result.message.status !== "SAVED") return setReply(result.reply);
    toast("Hisob-kitob saqlandi");
    onClose();
  });
  const dismiss = useChange(() => { toast("Hisobga olinmadi"); onClose(); });
  const open = message.status !== "SAVED" && message.status !== "DISMISSED";
  const error = confirm.error ?? dismiss.error;
  return (
    <Dialog title={`${message.artist_name}, ${day(message.day)}`} onClose={onClose}>
      <blockquote className="rounded-lg bg-sunken p-3 whitespace-pre-wrap wrap-anywhere">{message.text}</blockquote>
      <p className="mt-2 text-sm text-muted">{message.sender_name}, {message.group_title}, {moment(message.sent_at)}</p>
      {message.problem && open && <p className="mt-3 text-sm whitespace-pre-line text-warn">{message.problem}</p>}
      {reply && <p role="alert" className="mt-3 rounded-lg bg-warn-soft p-3 text-sm whitespace-pre-line">{reply}</p>}
      {error && <p role="alert" className="mt-3 text-sm text-bad">{error.message}</p>}
      {open && (
        <>
          <div className="mt-4 flex flex-wrap gap-2">
            {message.status !== "UNCLEAR" && <Button kind="primary" busy={confirm.isPending} onClick={() => confirm.mutate({ path: `messages/${message.id}/confirm` })}>To'g'ri, saqlansin</Button>}
            <Button busy={dismiss.isPending} onClick={() => dismiss.mutate({ path: `messages/${message.id}/dismiss` })}>Hisobga olinmasin</Button>
          </div>
          {message.status === "UNCLEAR" && <p className="mt-3 text-sm text-muted">Admin guruhdagi xabarni tahrirlasa, bot uni qayta o'qiydi. Yoki to'yni “To'ylar” bo'limida qo'lda qo'shib, bu xabarni hisobdan chiqaring.</p>}
        </>
      )}
    </Dialog>
  );
}
