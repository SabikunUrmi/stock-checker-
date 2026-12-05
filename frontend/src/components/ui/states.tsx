import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./button";
import { cn } from "@/lib/utils";

export const Spinner = ({ className }: { className?: string }) => <Loader2 className={cn("h-5 w-5 animate-spin text-brand-600", className)} aria-hidden />;

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("animate-pulse rounded-md bg-ink-100", className)} aria-hidden />;

export const LoadingBlock = ({ label = "Loading…", rows = 4 }: { label?: string; rows?: number }) => (
  <div role="status" aria-live="polite" className="space-y-3 p-5">
    <span className="sr-only">{label}</span>
    {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}
  </div>
);

export function EmptyState({ title, description, action, icon }: { title: string; description?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 rounded-full bg-ink-100 p-3 text-ink-400">{icon ?? <Inbox className="h-6 w-6" aria-hidden />}</div>
      <p className="font-medium text-ink-800">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-ink-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center px-6 py-10 text-center">
      <div className="mb-3 rounded-full bg-red-50 p-3 text-red-600"><AlertTriangle className="h-6 w-6" aria-hidden /></div>
      <p className="font-medium text-ink-800">Something went wrong</p>
      <p className="mt-1 max-w-md text-sm text-ink-500">{message}</p>
      {onRetry && <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export const Alert = ({ tone = "info", children }: { tone?: "info" | "warning" | "danger"; children: ReactNode }) => (
  <div role={tone === "danger" ? "alert" : "note"} className={cn("rounded-lg border px-3 py-2 text-sm",
    tone === "info" && "border-sky-200 bg-sky-50 text-sky-800", tone === "warning" && "border-amber-200 bg-amber-50 text-amber-900", tone === "danger" && "border-red-200 bg-red-50 text-red-800")}>
    {children}
  </div>
);
