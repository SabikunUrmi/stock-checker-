import { AlertTriangle, CalendarClock, ClipboardList, DollarSign, Package, Pill, ShoppingCart, TrendingDown } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader, StatCard } from "@/components/common/page";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { useAuth, useCurrency } from "@/lib/auth";
import { compact, date, int, money, num } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import type { Dashboard, RestockReport } from "@/lib/types";

export default function DashboardPage() {
  const { branchId, user, isManager } = useAuth();
  const cur = useCurrency();
  const q = useGet<Dashboard>("/analytics/dashboard", { branch_id: branchId });
  const risks = useGet<RestockReport>("/restocking/recommendations", { branch_id: branchId, limit: 6 }, { enabled: isManager });
  const d = q.data;
  const urgent = risks.data?.items.filter((i) => i.urgency === "critical" || i.urgency === "high") ?? [];
  return (
    <>
      <PageHeader title={`Hello, ${user?.full_name?.split(" ")[0] ?? ""}`} description="Here is how your pharmacy stands right now." />
      {q.error && <Card><ErrorState message={q.error.message} onRetry={() => q.refetch()} /></Card>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Inventory value (at cost)" value={d ? compact(d.total_inventory_value, cur) : ""} hint="Saleable stock only" icon={<DollarSign className="h-5 w-5" />} loading={q.isLoading} to="/inventory" />
        <StatCard label="Today's sales" value={d ? money(d.todays_sales, cur) : ""} hint={d ? `${d.todays_sales_count} sales` : ""} icon={<ShoppingCart className="h-5 w-5" />} loading={q.isLoading} to="/sales" tone="success" />
        <StatCard label="Active medicines" value={d ? int(d.total_active_medicines) : ""} icon={<Pill className="h-5 w-5" />} loading={q.isLoading} to="/medicines" />
        <StatCard label="Pending purchase orders" value={d ? int(d.pending_purchase_orders) : ""} hint={d ? `${money(d.pending_purchase_order_value, cur)} on order` : ""} icon={<ClipboardList className="h-5 w-5" />} loading={q.isLoading} to={isManager ? "/purchase-orders" : undefined} />
        <StatCard label="Low-stock products" value={d ? int(d.low_stock_products) : ""} hint="At or below minimum" icon={<Package className="h-5 w-5" />} tone={d && d.low_stock_products ? "warning" : "neutral"} loading={q.isLoading} to="/inventory" />
        <StatCard label="Stockout risks" value={d ? int(d.stockout_risks) : ""} hint="Will run out before restock arrives" icon={<TrendingDown className="h-5 w-5" />} tone={d && d.stockout_risks ? "danger" : "neutral"} loading={q.isLoading} to={isManager ? "/analytics" : undefined} />
        <StatCard label="Near-expiry batches" value={d ? int(d.near_expiry_batches) : ""} hint="Within the warning period" icon={<CalendarClock className="h-5 w-5" />} tone={d && d.near_expiry_batches ? "warning" : "neutral"} loading={q.isLoading} to="/expiry" />
        <StatCard label="Expired inventory value" value={d ? money(d.expired_inventory_value, cur) : ""} hint="Not saleable, at cost" icon={<AlertTriangle className="h-5 w-5" />} tone={d && num(d.expired_inventory_value) > 0 ? "danger" : "neutral"} loading={q.isLoading} to="/expiry" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Net sales, last 14 days" description={`In ${cur}, after returns`} />
          <CardBody>
            {q.isLoading ? <LoadingBlock rows={3} /> : !d?.sales_last_14_days.length ? <EmptyState title="No sales yet" description="Sales you record in Sales / POS appear here." /> : (
              <div className="h-64" role="img" aria-label="Bar chart of daily net sales for the last 14 days">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.sales_last_14_days.map((x) => ({ day: date(x.date).slice(0, 6), revenue: num(x.revenue) }))}>
                    <CartesianGrid vertical={false} stroke="#eef0f4" />
                    <XAxis dataKey="day" tickLine={false} axisLine={false} fontSize={12} />
                    <YAxis tickLine={false} axisLine={false} fontSize={12} width={48} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : v)} />
                    <Tooltip formatter={(v: number) => money(v, cur)} cursor={{ fill: "#f7f8fa" }} />
                    <Bar dataKey="revenue" name="Net sales" fill="#2a9d80" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Top sellers (30 days)" description="By net revenue" />
          {q.isLoading ? <LoadingBlock rows={5} /> : !d?.top_medicines_30d.length ? <EmptyState title="No sales data yet" /> : (
            <ol className="divide-y divide-ink-100">
              {d.top_medicines_30d.map((m, i) => (
                <li key={m.medicine_id} className="flex items-center gap-3 px-5 py-3">
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-ink-100 text-xs font-semibold text-ink-600">{i + 1}</span>
                  <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{m.medicine_name}</p><p className="text-xs text-ink-500">{int(m.units_sold)} units</p></div>
                  <span className="tabular text-sm font-medium">{money(m.revenue, cur)}</span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      {isManager && (
        <Card className="mt-6">
          <CardHeader title="Needs attention: restocking" description="Medicines expected to run out before a new order could arrive"
            action={<Link to="/analytics" className="text-sm font-medium text-brand-700 hover:underline">All recommendations</Link>} />
          {risks.isLoading ? <LoadingBlock rows={3} /> : !urgent.length ? <EmptyState title="No urgent stockout risks" description="Nothing is projected to run out before replenishment." /> : (
            <ul className="divide-y divide-ink-100">
              {urgent.map((i) => (
                <li key={`${i.branch_id}-${i.medicine_id}`} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <StatusBadge status={i.urgency} />
                  <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{i.medicine_name} <span className="font-normal text-ink-500">· {i.branch_name}</span></p>
                    <p className="text-xs text-ink-500">{i.available_quantity} left{i.days_of_stock_remaining ? ` (~${i.days_of_stock_remaining} days)` : ""} · lead time {i.lead_time_days} days</p></div>
                  <Badge tone="brand">Order {i.suggested_quantity}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  );
}
