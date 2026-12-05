import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import { useToast } from "@/components/ui/toast";

type Params = Record<string, string | number | boolean | null | undefined>;

export function useGet<T>(path: string, params?: Params, opts: { enabled?: boolean; refetchInterval?: number } = {}) {
  return useQuery<T, ApiError>({
    queryKey: [path, params ?? {}],
    queryFn: () => api.get<T>(path, params),
    enabled: opts.enabled ?? true,
    refetchInterval: opts.refetchInterval,
  });
}

/** Mutation that invalidates the given path prefixes and shows a toast. */
export function useAction<A, R = unknown>(fn: (a: A) => Promise<R>, opts: { invalidate?: string[]; success?: string; onSuccess?: (r: R, a: A) => void } = {}) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation<R, ApiError, A>({
    mutationFn: fn,
    onSuccess: (r, a) => {
      (opts.invalidate ?? []).forEach((p) => qc.invalidateQueries({ queryKey: [p] as QueryKey }));
      if (opts.success) toast.success(opts.success);
      opts.onSuccess?.(r, a);
    },
    onError: (e) => toast.error(e.message),
  });
}
