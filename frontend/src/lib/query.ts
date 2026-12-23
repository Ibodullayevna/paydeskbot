import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { type ApiError, api, apiBlob, type Params, withParams } from "./api";
import { haptic } from "./telegram";
import type { Page } from "./types";

export function useGet<T>(path: string, params: Params = {}, enabled = true) {
  const url = withParams(path, params);
  return useQuery<T, ApiError>({
    queryKey: [url],
    queryFn: ({ signal }) => api<T>(url, { signal }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useList<T>(path: string, params: Params = {}) {
  const query = useInfiniteQuery<Page<T>, ApiError>({
    queryKey: [path, params],
    initialPageParam: 1,
    queryFn: ({ pageParam, signal }) => api(withParams(path, { ...params, page: pageParam as number }), { signal }),
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
    placeholderData: keepPreviousData,
  });
  return { ...query, items: query.data?.pages.flatMap((page) => page.results) ?? [], count: query.data?.pages[0]?.count ?? 0 };
}

interface Call {
  path: string;
  method?: "POST" | "PATCH" | "DELETE";
  body?: unknown;
}

/**
 * A change on the server. The idempotency key stays the same until the change succeeds, so pressing the
 * button again after a lost connection cannot repeat a payment. Everything shown is reloaded afterwards.
 */
export function useChange<T = unknown>(onDone?: (result: T) => void) {
  const client = useQueryClient();
  const key = useRef(crypto.randomUUID());
  return useMutation<T, ApiError, Call>({
    mutationFn: ({ path, method = "POST", body }) => api<T>(path, { method, body, key: key.current }),
    onSuccess: async (result) => {
      key.current = crypto.randomUUID();
      haptic("success");
      onDone?.(result);
      await client.invalidateQueries();
    },
    onError: () => haptic("error"),
  });
}

export function useBlobUrl(path: string | null): string | null {
  const { data } = useQuery({
    queryKey: ["blob", path],
    queryFn: ({ signal }) => apiBlob(path as string, signal),
    enabled: path !== null,
    staleTime: 5 * 60_000,
  });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return setUrl(null);
    const next = URL.createObjectURL(data);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [data]);
  return url;
}

export function useDebounced<T>(value: T, delay = 300): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return settled;
}
