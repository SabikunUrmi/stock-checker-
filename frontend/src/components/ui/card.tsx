import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export const Card = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => (
  <div className={cn("rounded-xl border border-ink-200 bg-white shadow-card", className)} {...p} />
);
export const CardHeader = ({ title, description, action }: { title: string; description?: string; action?: ReactNode }) => (
  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-ink-100 px-5 py-4">
    <div><h2 className="text-base font-semibold text-ink-900">{title}</h2>{description && <p className="mt-0.5 text-sm text-ink-500">{description}</p>}</div>
    {action}
  </div>
);
export const CardBody = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => <div className={cn("p-5", className)} {...p} />;
