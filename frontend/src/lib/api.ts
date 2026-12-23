import { telegram } from "./telegram";

const BASE = "/api/v1/";
const TOKEN_KEY = "paydesk.token";

export type Fields = Record<string, string[]>;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fields: Fields = {},
  ) {
    super(message);
  }
}

let token = sessionStorage.getItem(TOKEN_KEY);
let onSignedOut: () => void = () => {};

export const session = {
  get active() {
    return token !== null;
  },
  set(value: string | null) {
    token = value;
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  },
  onSignedOut(handler: () => void) {
    onSignedOut = handler;
  },
};

interface Options {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  /** Sent with every money-moving request: the server runs each key at most once. */
  key?: string;
  signal?: AbortSignal;
}

async function send(path: string, { method = "GET", body, key, signal }: Options): Promise<Response> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (key) headers["Idempotency-Key"] = key;
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  try {
    return await fetch(BASE + path, {
      method,
      headers,
      body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "network", "Internet aloqasi yo'q. Ulanishni tekshirib, qayta urinib ko'ring.");
  }
}

let renewal: Promise<boolean> | null = null;

/** Sign in again silently inside Telegram. Concurrent requests share one attempt. */
function renew(): Promise<boolean> {
  renewal ??= (async () => {
    session.set(null);
    if (!telegram) return false;
    const response = await send("auth/telegram", { method: "POST", body: { init_data: telegram.initData } });
    if (!response.ok) return false;
    session.set(((await response.json()) as { token: string }).token);
    return true;
  })()
    .catch(() => false)
    .finally(() => {
      renewal = null;
    });
  return renewal;
}

async function request(path: string, options: Options): Promise<Response> {
  let response = await send(path, options);
  if (response.status === 401 && token && !path.startsWith("auth/telegram") && !path.startsWith("auth/login")) {
    if (await renew()) response = await send(path, options);
    if (response.status === 401) onSignedOut();
  }
  if (response.ok) return response;
  const error = (await response.json().catch(() => ({}))) as { code?: string; message?: string; fields?: Fields };
  const fallback =
    response.status === 429 ? "So'rovlar juda ko'p. Bir daqiqadan keyin urinib ko'ring." : "Serverda xatolik yuz berdi.";
  const message = response.status === 429 ? fallback : (error.message ?? fallback);
  throw new ApiError(response.status, error.code ?? "error", message, error.fields);
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const response = await request(path, options);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export async function apiBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  return (await request(path, { signal })).blob();
}

export type Params = Record<string, string | number | null | undefined>;

export function withParams(path: string, params: Params): string {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") query.set(name, String(value));
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}
