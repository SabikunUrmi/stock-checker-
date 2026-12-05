import { AlertTriangle, Bell, CalendarClock, CheckCheck, PackageX, RefreshCw, TrendingDown } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "@/components/common/page";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Notification, Page } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICON: Record<string, typeof Bell> = { low_stock: PackageX, expired: AlertTriangle, near_expiry: CalendarClock, stockout_risk: TrendingDown };

export default function NotificationsPage() {
  const { isManager, branchName } = useAuth();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const q = useGet<Page<Notification>>("/notifications", { unread_only: unreadOnly, page, page_size: 20 });
  const inv = ["/notifications"];
  const refresh = useAction(() => api.post<{ created: number; updated: number }>("/notifications/refresh"), { invalidate: inv, success: "Alerts refreshed from current stock" });
  const read = useAction((id: string) => api.post(`/notifications/${id}/read`), { invalidate: inv });
  const readAll = useAction(() => api.post("/notifications/read-all"), { invalidate: inv, success: "All marked as read" });
  return (
    <>
      <PageHeader title="Notifications" description="Low stock, expiry and stockout alerts built from your live inventory. One digest per branch per day."
        actions={<>
          <Button variant="outline" onClick={() => setUnreadOnly(!unreadOnly)} aria-pressed={unreadOnly}>{unreadOnly ? "Showing unread" : "Show unread only"}</Button>
          <Button variant="outline" onClick={() => readAll.mutate(undefined)} loading={readAll.isPending}><CheckCheck className="h-4 w-4" aria-hidden />Mark all read</Button>
          {isManager && <Button onClick={() => refresh.mutate(undefined)} loading={refresh.isPending}><RefreshCw className="h-4 w-4" aria-hidden />Refresh alerts</Button>}
        </>} />
      <Card>
        {q.isLoading ? <LoadingBlock /> : q.error ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : !q.data?.items.length ? (
          <EmptyState title={unreadOnly ? "You're all caught up" : "No alerts yet"} icon={<Bell className="h-6 w-6" />}
            description={isManager ? "Use “Refresh alerts” to scan current stock for low stock, expiring and expired batches." : "A manager can generate alerts from current stock."} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {q.data.items.map((n) => {
              const Icon = ICON[n.type] ?? Bell;
              return (
                <li key={n.id} className={cn("flex items-start gap-3 px-5 py-4", !n.is_read && "bg-brand-50/40")}>
                  <span className={cn("mt-0.5 rounded-lg p-2", n.severity === "critical" ? "bg-red-50 text-red-600" : n.severity === "warning" ? "bg-amber-50 text-amber-600" : "bg-sky-50 text-sky-600")}><Icon className="h-4 w-4" aria-hidden /></span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2"><p className={cn("text-sm", n.is_read ? "font-medium text-ink-700" : "font-semibold text-ink-900")}>{n.title}</p><StatusBadge status={n.severity} />{n.branch_id && <span className="text-xs text-ink-500">{branchName(n.branch_id)}</span>}</div>
                    <p className="mt-0.5 text-sm text-ink-600">{n.message}</p>
                    <p className="mt-1 text-xs text-ink-400">{dateTime(n.created_at)}</p>
                  </div>
                  {!n.is_read && <Button variant="ghost" size="sm" onClick={() => read.mutate(n.id)}>Mark read</Button>}
                </li>
              );
            })}
          </ul>
        )}
        {q.data && q.data.total > 20 && (
          <div className="flex justify-between border-t border-ink-100 px-5 py-3 text-sm"><Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button variant="ghost" size="sm" disabled={page * 20 >= q.data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
        )}
      </Card>
    </>
  );
}
