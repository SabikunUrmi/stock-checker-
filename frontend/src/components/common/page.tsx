import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/states";

export const PageHeader = ({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl font-semibold text-ink-900">{title}</h1>{description && <p className="mt-1 max-w-2xl text-sm text-ink-500">{description}</p>}</div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export function StatCard({ label, value, hint, icon, tone = "neutral", to, loading, trend }: {
  label: string; value: ReactNode; hint?: string; icon?: ReactNode; to?: string; loading?: boolean; trend?: number | null;
  tone?: "neutral" | "danger" | "warning" | "success";
}) {
  const body = (
    <Card className={cn("h-full p-4 transition-shadow", to && "hover:shadow-md")}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium text-ink-500">{label}</p>
        {icon && <span className={cn("rounded-lg p-2", tone === "danger" ? "bg-red-50 text-red-600" : tone === "warning" ? "bg-amber-50 text-amber-600" : tone === "success" ? "bg-emerald-50 text-emerald-600" : "bg-brand-50 text-brand-600")}>{icon}</span>}
      </div>
      {loading ? <Skeleton className="mt-3 h-8 w-28" /> : <p className="tabular mt-2 text-2xl font-semibold text-ink-900">{value}</p>}
      <div className="mt-1 flex items-center gap-2 text-xs text-ink-500">
        {trend != null && (
          <span className={cn("inline-flex items-center font-medium", trend >= 0 ? "text-emerald-600" : "text-red-600")}>
            {trend >= 0 ? <ArrowUpRight className="h-3.5 w-3.5" aria-hidden /> : <ArrowDownRight className="h-3.5 w-3.5" aria-hidden />}{Math.abs(trend).toFixed(1)}%
          </span>
        )}
        {hint && <span>{hint}</span>}
      </div>
    </Card>
  );
  return to ? <Link to={to} className="block rounded-xl focus-visible:outline-brand-500">{body}</Link> : body;
}

export const Toolbar = ({ children }: { children: ReactNode }) => <div className="flex flex-wrap items-center gap-2 border-b border-ink-100 px-4 py-3">{children}</div>;
