import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./button";
import { EmptyState, ErrorState, LoadingBlock } from "./states";
import { cn } from "@/lib/utils";

export interface Column<T> { header: string; cell: (row: T) => ReactNode; align?: "left" | "right"; className?: string }

export function DataTable<T>({ columns, rows, rowKey, loading, error, onRetry, empty, page, pageSize, total, onPage, onRowClick, caption }: {
  columns: Column<T>[]; rows?: T[]; rowKey: (r: T) => string; loading?: boolean; error?: string; onRetry?: () => void;
  empty?: { title: string; description?: string; action?: ReactNode }; page?: number; pageSize?: number; total?: number;
  onPage?: (p: number) => void; onRowClick?: (r: T) => void; caption?: string;
}) {
  if (loading) return <LoadingBlock label={`Loading ${caption ?? "table"}`} />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!rows?.length) return <EmptyState title={empty?.title ?? "Nothing here yet"} description={empty?.description} action={empty?.action} />;
  const pages = page && pageSize && total ? Math.max(1, Math.ceil(total / pageSize)) : 1;
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead className="bg-ink-50 text-xs uppercase tracking-wide text-ink-500">
            <tr>{columns.map((c) => <th key={c.header} scope="col" className={cn("whitespace-nowrap px-4 py-2.5 font-medium", c.align === "right" ? "text-right" : "text-left", c.className)}>{c.header}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-ink-100">
            {rows.map((r) => (
              <tr key={rowKey(r)} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={cn("hover:bg-ink-50/70", onRowClick && "cursor-pointer")}>
                {columns.map((c) => <td key={c.header} className={cn("px-4 py-2.5 align-middle text-ink-800", c.align === "right" && "tabular text-right", c.className)}>{c.cell(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {page && onPage && total != null && pageSize && (
        <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2.5 text-sm text-ink-600">
          <span>{total === 0 ? "0" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)}`} of {total}</span>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></Button>
            <span className="px-2 tabular">Page {page} / {pages}</span>
            <Button variant="ghost" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></Button>
          </div>
        </div>
      )}
    </div>
  );
}
