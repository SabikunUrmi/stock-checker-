import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type Tone = "neutral" | "success" | "warning" | "danger" | "info" | "brand";
const tones: Record<Tone, string> = {
  neutral: "bg-ink-100 text-ink-700", success: "bg-emerald-50 text-emerald-700 ring-emerald-200", warning: "bg-amber-50 text-amber-800 ring-amber-200",
  danger: "bg-red-50 text-red-700 ring-red-200", info: "bg-sky-50 text-sky-700 ring-sky-200", brand: "bg-brand-50 text-brand-700 ring-brand-200",
};
export const Badge = ({ tone = "neutral", children, className }: { tone?: Tone; children: ReactNode; className?: string }) => (
  <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ring-transparent", tones[tone], className)}>{children}</span>
);

const statusTone: Record<string, Tone> = {
  ok: "success", near_expiry: "warning", expired: "danger", depleted: "neutral", draft: "neutral", submitted: "info", partially_received: "warning",
  received: "success", cancelled: "danger", completed: "success", partially_returned: "warning", returned: "neutral", paid: "success", partial: "warning",
  unpaid: "danger", critical: "danger", high: "warning", medium: "info", none: "success", low: "warning", owner: "brand", manager: "info", staff: "neutral",
  info: "info", warning: "warning",
};
export const StatusBadge = ({ status }: { status: string }) => (
  <Badge tone={statusTone[status] ?? "neutral"}>{status.replace(/_/g, " ")}</Badge>
);
