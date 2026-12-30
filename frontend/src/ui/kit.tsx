import { AlertCircle, CheckCircle2, ChevronRight, Inbox, LoaderCircle, Search, X } from "lucide-react";
import {
  type ButtonHTMLAttributes, createContext, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes,
  type TextareaHTMLAttributes, useCallback, useContext, useEffect, useId, useRef, useState,
} from "react";
import { Link } from "react-router";
import type { ApiError, Fields } from "../lib/api";
import { amountInput, byCurrency, digits, isNegative, money } from "../lib/format";
import { CURRENCIES, options, type Tone } from "../lib/labels";
import { useBlobUrl } from "../lib/query";
import type { ByCurrency, Currency } from "../lib/types";

export const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(" ");

// --- Buttons ------------------------------------------------------------------------------------

const BUTTON = {
  primary: "bg-accent text-on-accent hover:brightness-110",
  secondary: "bg-surface text-ink border border-line hover:bg-sunken",
  danger: "bg-surface text-bad border border-line hover:bg-bad-soft",
  quiet: "text-accent hover:bg-accent-soft",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  kind?: keyof typeof BUTTON;
  busy?: boolean;
}

export function Button({ kind = "secondary", busy, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" disabled={disabled || busy} aria-busy={busy} className={cx(buttonClass(kind), className)} {...rest}>
      {busy && <LoaderCircle size={17} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export const buttonClass = (kind: keyof typeof BUTTON = "secondary") =>
  cx(
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold transition",
    "disabled:cursor-not-allowed disabled:opacity-50", BUTTON[kind],
  );

// --- Layout -------------------------------------------------------------------------------------

export function PageHead({ title, note, action }: { title: string; note?: ReactNode; action?: ReactNode }) {
  return (
    <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-xl font-bold text-balance lg:text-2xl">{title}</h1>
        {note && <div className="mt-0.5 text-sm text-muted">{note}</div>}
      </div>
      {action}
    </header>
  );
}

export function Card({ title, action, children, flush }: { title?: string; action?: ReactNode; children: ReactNode; flush?: boolean }) {
  return (
    <section className="rounded-xl border border-line bg-surface">
      {title && (
        <div className="flex min-h-13 items-center justify-between gap-3 px-4 pt-2">
          <h2 className="font-semibold">{title}</h2>
          {action}
        </div>
      )}
      <div className={flush ? "" : cx("px-4 pb-4", title ? "pt-1" : "pt-4")}>{children}</div>
    </section>
  );
}

export function Rows({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-line">{children}</ul>;
}

interface RowProps {
  title: ReactNode;
  note?: ReactNode;
  value?: ReactNode;
  aside?: ReactNode;
  lead?: ReactNode;
  to?: string;
  onClick?: () => void;
}

export function Row({ title, note, value, aside, lead, to, onClick }: RowProps) {
  const body = (
    <>
      {lead}
      <span className="min-w-0 flex-1">
        <span className="block font-medium wrap-anywhere">{title}</span>
        {note && <span className="block text-sm text-muted wrap-anywhere">{note}</span>}
      </span>
      {(value || aside) && (
        <span className="flex shrink-0 flex-col items-end gap-1">
          {value && <span className="money font-semibold">{value}</span>}
          {aside}
        </span>
      )}
      {(to || onClick) && <ChevronRight size={18} className="shrink-0 text-muted" aria-hidden />}
    </>
  );
  const style = "flex w-full items-center gap-3 px-4 py-3 text-left";
  return (
    <li>
      {to ? <Link to={to} className={cx(style, "hover:bg-sunken")}>{body}</Link>
        : onClick ? <button type="button" onClick={onClick} className={cx(style, "hover:bg-sunken")}>{body}</button>
        : <div className={style}>{body}</div>}
    </li>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.filter(([, value]) => value !== null && value !== undefined && value !== "").map(([label, value]) => (
        <div key={label}>
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const TONES: Record<Tone, string> = {
  neutral: "bg-sunken text-muted",
  accent: "bg-accent-soft text-accent",
  good: "bg-good-soft text-good",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};

export function Badge({ tone, label }: { tone: Tone; label: string }) {
  return <span className={cx("inline-block rounded-md px-2 py-0.5 text-xs font-semibold whitespace-nowrap", TONES[tone])}>{label}</span>;
}

export function Money({ value, currency, className }: { value: string; currency: Currency; className?: string }) {
  return <span className={cx("money whitespace-nowrap", isNegative(value) && "text-bad", className)}>{money(value, currency)}</span>;
}

/** The same figure in every currency it exists in, one under another. Currencies are never added up. */
export function Amounts({ values, className }: { values: ByCurrency<string>; className?: string }) {
  const rows = (Object.entries(values) as [Currency, string][]).sort(([a], [b]) => byCurrency(a, b));
  const shown = rows.filter(([, value]) => /[1-9]/.test(value));
  return <>{(shown.length ? shown : ([["UZS", "0"]] as [Currency, string][])).map(([currency, value]) => <Money key={currency} value={value} currency={currency} className={cx("block", className)} />)}</>;
}

export function Stat({ label, values, text, to }: { label: string; values?: ByCurrency<string>; text?: ReactNode; to?: string }) {
  const body = (
    <>
      <span className="mb-0.5 block text-sm text-muted">{label}</span>
      {values ? <Amounts values={values} className="font-bold sm:text-lg" /> : <span className="block font-bold sm:text-lg">{text}</span>}
    </>
  );
  const style = "block rounded-xl border border-line bg-surface px-3 py-3 sm:px-4";
  return to ? <Link to={to} className={cx(style, "hover:bg-sunken")}>{body}</Link> : <div className={style}>{body}</div>;
}

export function Avatar({ name, path }: { name: string; path: string | null }) {
  const url = useBlobUrl(path);
  const initials = name.split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join("");
  return url ? <img src={url} alt="" className="size-11 shrink-0 rounded-full object-cover" /> : (
    <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-full bg-accent-soft text-sm font-bold text-accent">
      {initials}
    </span>
  );
}

// --- States -------------------------------------------------------------------------------------

export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Yuklanmoqda" className="space-y-3">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="h-20 animate-pulse rounded-xl bg-line/60" />
      ))}
    </div>
  );
}

export function Empty({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <Inbox size={28} className="text-muted" aria-hidden />
      <p className="font-semibold">{title}</p>
      {hint && <p className="max-w-sm text-sm text-muted">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Failed({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border border-line bg-surface px-6 py-10 text-center">
      <AlertCircle size={28} className="text-bad" aria-hidden />
      <p>{error.status === 404 ? "Bu sahifa topilmadi yoki sizga ochiq emas." : error.message}</p>
      {onRetry && error.status !== 404 && <Button onClick={onRetry}>Qayta urinish</Button>}
    </div>
  );
}

interface QueryLike<T> {
  data: T | undefined;
  error: ApiError | null;
  refetch: () => unknown;
}

/** Shows the loading, error or ready state of a query. */
export function Ready<T>({ query, children, rows }: { query: QueryLike<T>; children: (data: T) => ReactNode; rows?: number }) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error) return <Failed error={query.error} onRetry={() => void query.refetch()} />;
  return <Loading rows={rows} />;
}

interface ListLike<T> extends Omit<QueryLike<unknown>, "data"> {
  data: unknown;
  items: T[];
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  fetchNextPage: () => unknown;
}

export function Listing<T>({ query, children, empty }: { query: ListLike<T>; children: (item: T) => ReactNode; empty: ReactNode }) {
  return (
    <Ready query={query}>
      {() => (
        <div className="overflow-hidden rounded-xl border border-line bg-surface">
          {query.items.length ? <Rows>{query.items.map(children)}</Rows> : empty}
          {query.hasNextPage && (
            <div className="border-t border-line p-2 text-center">
              <Button kind="quiet" busy={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Yana ko'rsatish</Button>
            </div>
          )}
        </div>
      )}
    </Ready>
  );
}

// --- Forms --------------------------------------------------------------------------------------

const ErrorsContext = createContext<Fields>({});
const INPUT = "block w-full min-h-11 rounded-lg border bg-surface px-3 text-base text-ink placeholder:text-muted";

interface FieldProps {
  label: string;
  name: string;
  hint?: string;
}

function Field({ label, name, hint, children }: FieldProps & { children: (props: { id: string; className: string; "aria-invalid": boolean; "aria-describedby"?: string }) => ReactNode }) {
  const id = useId();
  const error = useContext(ErrorsContext)[name]?.[0];
  const help = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">{label}</label>
      {children({ id, className: cx(INPUT, error ? "border-bad" : "border-line"), "aria-invalid": Boolean(error), "aria-describedby": help ? `${id}-help` : undefined })}
      {help && <p id={`${id}-help`} className={cx("mt-1 text-sm", error ? "text-bad" : "text-muted")}>{help}</p>}
    </div>
  );
}

export function TextField({ label, name, hint, ...rest }: FieldProps & InputHTMLAttributes<HTMLInputElement>) {
  return <Field {...{ label, name, hint }}>{(props) => <input name={name} {...rest} {...props} />}</Field>;
}

export function AreaField({ label, name, hint, ...rest }: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <Field {...{ label, name, hint }}>
      {(props) => <textarea name={name} rows={3} {...rest} {...props} className={cx(props.className, "py-2")} />}
    </Field>
  );
}

export function SelectField({ label, name, hint, items, placeholder, ...rest }: FieldProps & SelectHTMLAttributes<HTMLSelectElement> & { items: { value: string | number; label: string }[]; placeholder?: string }) {
  return (
    <Field {...{ label, name, hint }}>
      {(props) => (
        <select name={name} {...rest} {...props}>
          {placeholder !== undefined && <option value="">{placeholder}</option>}
          {items.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
      )}
    </Field>
  );
}

type MoneyProps = FieldProps & { currency: Currency; initial?: string; onAmount?: (value: string) => void }
  & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange">;

/** Shows grouped digits while typing and submits a plain decimal number. */
export function MoneyField({ label, name, hint, currency, initial = "", onAmount, ...rest }: MoneyProps) {
  const [typed, setTyped] = useState(initial.replace(/\.00$/, ""));
  const value = amountInput(typed, currency);
  return (
    <Field {...{ label, name, hint }}>
      {(props) => (
        <>
          <input {...rest} {...props} inputMode="decimal" autoComplete="off" placeholder="0" value={value && grouped(value)}
            onChange={(event) => { setTyped(event.target.value); onAmount?.(amountInput(event.target.value, currency)); }}
            className={cx(props.className, "money text-lg font-semibold")} />
          <input type="hidden" name={name} value={value.replace(/\.$/, "")} />
        </>
      )}
    </Field>
  );
}

const grouped = (value: string) => {
  const [whole = "", fraction] = value.split(".");
  return digits(whole) + (fraction === undefined ? "" : `,${fraction}`);
};

/** An amount with its currency next to it. */
export function AmountFields({ label = "Summa", initial, currency: first = "UZS", hint, autoFocus }: { label?: string; initial?: string; currency?: Currency; hint?: string; autoFocus?: boolean }) {
  const [currency, setCurrency] = useState<Currency>(first);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_7.5rem] items-start gap-3">
      <MoneyField label={label} name="amount" currency={currency} initial={initial} hint={hint} autoFocus={autoFocus} required />
      <SelectField label="Valyuta" name="currency" value={currency} onChange={(event) => setCurrency(event.target.value as Currency)} items={options(CURRENCIES)} />
    </div>
  );
}

export function Check({ label, hint, ...rest }: { label: string; hint?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="flex min-h-11 items-center gap-3">
      <input type="checkbox" className="size-5 shrink-0 accent-(--accent)" {...rest} />
      <span>{label}{hint && <span className="block text-sm text-muted">{hint}</span>}</span>
    </label>
  );
}

interface FormProps {
  error: ApiError | null;
  busy: boolean;
  submit: string;
  kind?: "primary" | "danger";
  disabled?: boolean;
  onSubmit: (values: Record<string, string>, form: FormData) => void;
  children?: ReactNode;
}

/** Collects named inputs, shows server validation next to each field and prevents double submission. */
export function Form({ error, busy, submit, kind = "primary", disabled, onSubmit, children }: FormProps) {
  const fields = error?.fields ?? {};
  const placed = useRef<HTMLFormElement>(null);
  const known = placed.current ? Object.keys(fields).some((name) => placed.current?.elements.namedItem(name)) : false;
  return (
    <ErrorsContext value={fields}>
      <form ref={placed} noValidate className="space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (busy) return;
        const form = new FormData(event.currentTarget);
        const values = Object.fromEntries([...form].filter((pair): pair is [string, string] => typeof pair[1] === "string"));
        onSubmit(values, form);
      }}>
        {children}
        {error && !known && <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">{error.message}</p>}
        <Button type="submit" kind={kind} busy={busy} disabled={disabled} className="w-full">{submit}</Button>
      </form>
    </ErrorsContext>
  );
}

export function SearchBox({ value, onChange, label }: { value: string; onChange: (value: string) => void; label: string }) {
  return (
    <div className="relative min-w-0 grow basis-full sm:basis-56">
      <Search size={18} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted" aria-hidden />
      <input type="search" aria-label={label} placeholder={label} value={value} onChange={(event) => onChange(event.target.value)}
        className={cx(INPUT, "border-line pl-10")} />
    </div>
  );
}

export function FilterSelect({ label, value, onChange, items }: { label: string; value: string; onChange: (value: string) => void; items: { value: string | number; label: string }[] }) {
  return (
    <select aria-label={label} value={value} onChange={(event) => onChange(event.target.value)} className={cx(INPUT, "w-auto min-w-0 flex-1 basis-[calc(50%-0.5rem)] border-line text-sm sm:w-auto sm:flex-none sm:basis-auto")}>
      <option value="">{label}</option>
      {items.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
    </select>
  );
}

export function DateRange({ from, to, onChange }: { from: string; to: string; onChange: (from: string, to: string) => void }) {
  const style = cx(INPUT, "w-auto min-w-0 flex-1 border-line text-sm sm:w-40 sm:flex-none");
  return (
    <div className="flex w-full items-center gap-2 sm:w-auto">
      <input type="date" aria-label="Boshlanish sanasi" value={from} max={to || undefined} onChange={(event) => onChange(event.target.value, to)} className={style} />
      <span className="text-muted" aria-hidden>–</span>
      <input type="date" aria-label="Tugash sanasi" value={to} min={from || undefined} onChange={(event) => onChange(from, event.target.value)} className={style} />
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items, label }: { value: T; onChange: (value: T) => void; items: { value: T; label: string }[]; label: string }) {
  return (
    <div role="group" aria-label={label} className="flex max-w-full gap-1 overflow-x-auto rounded-lg bg-line/50 p-1">
      {items.map((item) => (
        <button key={item.value} type="button" aria-pressed={item.value === value} onClick={() => onChange(item.value)}
          className={cx("min-h-9 flex-1 rounded-md px-3 text-sm font-semibold whitespace-nowrap", item.value === value ? "bg-surface text-ink" : "text-muted hover:text-ink")}>
          {item.label}
        </button>
      ))}
    </div>
  );
}

// --- Dialogs ------------------------------------------------------------------------------------

/** A native modal: a bottom sheet on phones, centred on larger screens. Mount it to open it. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={titleId} onCancel={(event) => { event.preventDefault(); onClose(); }}
      className="m-0 mt-auto max-h-[92dvh] w-full max-w-none overflow-y-auto rounded-t-2xl bg-surface p-0 backdrop:bg-black/50 sm:m-auto sm:max-w-md sm:rounded-2xl">
      <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-surface py-2 pr-2 pl-4">
        <h2 id={titleId} className="font-semibold">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Yopish" className="grid size-11 place-items-center rounded-lg text-muted hover:bg-sunken"><X size={20} /></button>
      </div>
      <div className="p-4 pb-[max(1rem,env(safe-area-inset-bottom))]">{children}</div>
    </dialog>
  );
}

interface ConfirmProps {
  title: string;
  text: ReactNode;
  submit: string;
  danger?: boolean;
  /** Label of a required explanation, for actions that are recorded with a reason. */
  reason?: string;
  busy: boolean;
  error: ApiError | null;
  onConfirm: (reason: string) => void;
  onClose: () => void;
}

export function Confirm({ title, text, submit, danger, reason, busy, error, onConfirm, onClose }: ConfirmProps) {
  return (
    <Dialog title={title} onClose={onClose}>
      <Form error={error} busy={busy} submit={submit} kind={danger ? "danger" : "primary"} onSubmit={(values) => onConfirm(values.reason ?? "")}>
        <div>{text}</div>
        {reason && <TextField label={reason} name="reason" required maxLength={300} />}
      </Form>
    </Dialog>
  );
}

// --- Toasts -------------------------------------------------------------------------------------

const ToastContext = createContext<(text: string) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [text, setText] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const show = useCallback((message: string) => {
    clearTimeout(timer.current);
    setText(message);
    timer.current = setTimeout(() => setText(""), 3500);
  }, []);
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-0 bottom-20 z-50 flex justify-center px-4 lg:bottom-6">
        {text && (
          <p className="flex items-center gap-2 rounded-lg bg-ink px-4 py-3 text-sm font-medium text-canvas">
            <CheckCircle2 size={18} aria-hidden /> {text}
          </p>
        )}
      </div>
    </ToastContext>
  );
}
