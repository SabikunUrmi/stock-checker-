import { Info } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useDialog } from "@/components/common/confirm";
import { PageHeader, StatCard, Toolbar } from "@/components/common/page";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert, LoadingBlock } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { useAuth, useCurrency } from "@/lib/auth";
import { date, dateTime, int, money, num, pct } from "@/lib/format";
import { useGet } from "@/lib/hooks";
import type { BranchComparison, Comparison, RestockItem, RestockReport, SalesPerformance, SlowReport } from "@/lib/types";

const axis = { tickLine: false, axisLine: false, fontSize: 12 } as const;
const kfmt = (v: number) => (v >= 1000 ? `${v / 1000}k` : String(v));

function Sales() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const [r, setR] = useState({ date_from: "", date_to: "", sort_by: "revenue" });
  const q = useGet<SalesPerformance>("/analytics/sales", { branch_id: branchId, ...r, limit: 10 });
  const d = q.data;
  return (
    <div className="space-y-6">
      <Card><Toolbar>
        <label className="flex items-center gap-2 text-sm text-ink-600">From <Input type="date" className="w-40" value={r.date_from} onChange={(e) => setR({ ...r, date_from: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm text-ink-600">To <Input type="date" className="w-40" value={r.date_to} onChange={(e) => setR({ ...r, date_to: e.target.value })} /></label>
        <Select aria-label="Rank medicines by" className="w-48" value={r.sort_by} onChange={(e) => setR({ ...r, sort_by: e.target.value })}><option value="revenue">Rank by revenue</option><option value="gross_profit">Rank by gross profit</option><option value="margin_pct">Rank by margin %</option><option value="units">Rank by units</option></Select>
        {d && <span className="text-xs text-ink-500">{date(d.period.date_from)} – {date(d.period.date_to)} (default: last 30 days)</span>}
      </Toolbar></Card>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Net revenue" value={d ? money(d.totals.revenue, cur) : ""} loading={q.isLoading} hint={d ? `${int(d.totals.sales_count)} sales` : ""} />
        <StatCard label="Gross profit" value={d ? money(d.totals.gross_profit, cur) : ""} loading={q.isLoading} tone="success" hint="Revenue − purchase cost" />
        <StatCard label="Gross margin" value={d ? pct(d.totals.margin_pct) : ""} loading={q.isLoading} />
        <StatCard label="Units sold" value={d ? int(d.totals.units_sold) : ""} loading={q.isLoading} hint={d?.totals.average_sale_value ? `Avg sale ${money(d.totals.average_sale_value, cur)}` : ""} />
      </div>
      <Card><CardHeader title="Daily revenue and gross profit" />
        <CardBody>{q.isLoading ? <LoadingBlock rows={3} /> : !d?.daily.length ? <p className="py-8 text-center text-sm text-ink-500">No sales in this period.</p> : (
          <div className="h-64" role="img" aria-label="Line chart of daily revenue and gross profit"><ResponsiveContainer width="100%" height="100%">
            <LineChart data={d.daily.map((x) => ({ day: date(x.date).slice(0, 6), revenue: num(x.revenue), profit: num(x.gross_profit) }))}>
              <CartesianGrid vertical={false} stroke="#eef0f4" /><XAxis dataKey="day" {...axis} /><YAxis {...axis} width={48} tickFormatter={kfmt} /><Tooltip formatter={(v: number) => money(v, cur)} /><Legend />
              <Line type="monotone" dataKey="revenue" name="Revenue" stroke="#2a9d80" strokeWidth={2} dot={false} /><Line type="monotone" dataKey="profit" name="Gross profit" stroke="#6366f1" strokeWidth={2} dot={false} />
            </LineChart></ResponsiveContainer></div>)}</CardBody></Card>
      <Card><CardHeader title="Top medicines" description={d?.note} />
        <DataTable caption="Top medicines" rows={d?.top_medicines} rowKey={(m) => m.medicine_id} loading={q.isLoading} error={q.error?.message} empty={{ title: "No sales in this period" }}
          columns={[{ header: "Medicine", cell: (m) => <span className="font-medium">{m.medicine_name}</span> }, { header: "Units", align: "right", cell: (m) => int(m.units_sold) }, { header: "Revenue", align: "right", cell: (m) => money(m.revenue, cur) },
            { header: "Cost", align: "right", cell: (m) => money(m.cost_of_goods, cur) }, { header: "Gross profit", align: "right", cell: (m) => money(m.gross_profit, cur) }, { header: "Margin", align: "right", cell: (m) => pct(m.margin_pct) }]} /></Card>
    </div>
  );
}

function Compare() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const q = useGet<Comparison>("/analytics/compare-periods", { branch_id: branchId });
  const d = q.data;
  if (q.isLoading) return <LoadingBlock />;
  if (!d) return <Alert tone="danger">{q.error?.message ?? "Unable to load"}</Alert>;
  const rows = [["Revenue", d.current.totals.revenue, d.previous_same_span.totals.revenue, d.previous_full_month.totals.revenue, true], ["Gross profit", d.current.totals.gross_profit, d.previous_same_span.totals.gross_profit, d.previous_full_month.totals.gross_profit, true], ["Units sold", d.current.totals.units_sold, d.previous_same_span.totals.units_sold, d.previous_full_month.totals.units_sold, false], ["Sales count", d.current.totals.sales_count, d.previous_same_span.totals.sales_count, d.previous_full_month.totals.sales_count, false]] as const;
  const ch = d.change_vs_same_span;
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Revenue vs same days last month" value={money(ch.revenue_change, cur)} trend={ch.revenue_change_pct == null ? null : num(ch.revenue_change_pct)} hint={ch.revenue_change_pct == null ? "No sales last period" : ""} />
        <StatCard label="Gross profit change" value={money(ch.gross_profit_change, cur)} trend={ch.gross_profit_change_pct == null ? null : num(ch.gross_profit_change_pct)} />
        <StatCard label="Sales count change" value={`${ch.sales_count_change >= 0 ? "+" : ""}${ch.sales_count_change}`} hint={`${ch.units_change >= 0 ? "+" : ""}${ch.units_change} units`} />
      </div>
      <Card><CardHeader title="This month vs previous month" description={d.note} />
        <table className="w-full text-sm"><thead className="bg-ink-50 text-xs uppercase text-ink-500"><tr><th className="px-4 py-2.5 text-left">Metric</th><th className="px-4 py-2.5 text-right">{date(d.current.period.date_from)} – {date(d.current.period.date_to)}<br /><span className="normal-case">This month so far</span></th>
          <th className="px-4 py-2.5 text-right">{date(d.previous_same_span.period.date_from)} – {date(d.previous_same_span.period.date_to)}<br /><span className="normal-case">Same span last month</span></th><th className="px-4 py-2.5 text-right">Full previous month</th></tr></thead>
          <tbody className="divide-y divide-ink-100">{rows.map(([label, a, b, c, isMoney]) => <tr key={label}><th scope="row" className="px-4 py-2.5 text-left font-medium">{label}</th>{[a, b, c].map((v, i) => <td key={i} className="tabular px-4 py-2.5 text-right">{isMoney ? money(v as string, cur) : int(v as number)}</td>)}</tr>)}</tbody></table></Card>
    </div>
  );
}

function Slow() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const [days, setDays] = useState("");
  const q = useGet<SlowReport>("/analytics/slow-moving", { branch_id: branchId, days: days || undefined });
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3"><StatCard label="Cash tied up in slow movers" value={q.data ? money(q.data.total_tied_up_cost, cur) : ""} loading={q.isLoading} tone="warning" hint="At purchase cost" /><StatCard label="Slow-moving products" value={q.data ? int(q.data.items.length) : ""} loading={q.isLoading} />
        <Card className="p-4"><label htmlFor="slow-days" className="text-sm font-medium text-ink-500">No sale in the last</label><Select id="slow-days" className="mt-2" value={days} onChange={(e) => setDays(e.target.value)}><option value="">Default ({q.data?.days ?? "…"} days)</option>{[30, 60, 90, 120, 180].map((d) => <option key={d} value={d}>{d} days</option>)}</Select></Card></div>
      <Card><DataTable caption="Slow-moving stock" rows={q.data?.items} rowKey={(i) => `${i.branch_id}-${i.medicine_id}`} loading={q.isLoading} error={q.error?.message} empty={{ title: "No slow-moving stock", description: "Everything in stock has sold recently." }}
        columns={[{ header: "Medicine", cell: (i) => <span className="font-medium">{i.medicine_name}</span> }, { header: "Branch", cell: (i) => i.branch_name }, { header: "Units in stock", align: "right", cell: (i) => int(i.units_in_stock) },
          { header: "Tied-up cost", align: "right", cell: (i) => money(i.tied_up_cost, cur) }, { header: "Last sold", cell: (i) => (i.last_sold_at ? `${dateTime(i.last_sold_at)} (${i.days_since_last_sale}d ago)` : <Badge tone="warning">Never sold</Badge>) }, { header: "In stock for", align: "right", cell: (i) => `${i.days_in_stock} days` }]} /></Card>
      {q.data && <p className="flex items-start gap-2 text-xs text-ink-500"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />{q.data.note}</p>}
    </div>
  );
}

function Branches() {
  const cur = useCurrency();
  const q = useGet<BranchComparison>("/analytics/branches");
  const d = q.data;
  return (
    <div className="space-y-4">
      {d?.highest_stockout_risk_branch && <Alert tone="warning">Highest stockout risk: <strong>{d.highest_stockout_risk_branch}</strong></Alert>}
      <Card><CardHeader title="Revenue and gross profit by branch" /><CardBody>{q.isLoading ? <LoadingBlock rows={2} /> : (
        <div className="h-60" role="img" aria-label="Bar chart comparing branch revenue and gross profit"><ResponsiveContainer width="100%" height="100%"><BarChart data={d?.branches.map((b) => ({ name: b.branch_name, revenue: num(b.revenue), profit: num(b.gross_profit) }))}>
          <CartesianGrid vertical={false} stroke="#eef0f4" /><XAxis dataKey="name" {...axis} /><YAxis {...axis} width={52} tickFormatter={kfmt} /><Tooltip formatter={(v: number) => money(v, cur)} /><Legend />
          <Bar dataKey="revenue" name="Revenue" fill="#2a9d80" radius={[4, 4, 0, 0]} /><Bar dataKey="profit" name="Gross profit" fill="#6366f1" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>)}</CardBody></Card>
      <Card><DataTable caption="Branch comparison" rows={d?.branches} rowKey={(b) => b.branch_id} loading={q.isLoading} error={q.error?.message}
        columns={[{ header: "Branch", cell: (b) => <span className="font-medium">{b.branch_name}</span> }, { header: "Revenue", align: "right", cell: (b) => money(b.revenue, cur) }, { header: "Margin", align: "right", cell: (b) => pct(b.margin_pct) },
          { header: "Sales", align: "right", cell: (b) => int(b.sales_count) }, { header: "Stock value", align: "right", cell: (b) => money(b.inventory_cost_value, cur) }, { header: "Expired value", align: "right", cell: (b) => money(b.expired_cost_value, cur) },
          { header: "Low stock", align: "right", cell: (b) => b.low_stock_count }, { header: "Stockout risk", align: "right", cell: (b) => (b.stockout_risk_count ? <Badge tone={b.critical_count ? "danger" : "warning"}>{b.stockout_risk_count} ({b.critical_count} critical)</Badge> : <Badge tone="success">None</Badge>) }]} /></Card>
      {d && <p className="text-xs text-ink-500">{d.note}</p>}
    </div>
  );
}

function Calc({ item, onClose }: { item: RestockItem; onClose: () => void }) {
  return (
    <Modal open onClose={onClose} title={`How we calculated: ${item.medicine_name}`} description={`${item.branch_name} · every figure comes from your sales and stock data`}>
      <ol className="space-y-2 text-sm">{item.calculation.map((l, i) => <li key={i} className="flex gap-3"><span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">{i + 1}</span><code className="whitespace-pre-wrap break-words text-ink-800">{l}</code></li>)}</ol>
      <dl className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-ink-50 p-3 text-sm"><div><dt className="text-ink-500">Lead time</dt><dd>{item.lead_time_days} days ({item.lead_time_source})</dd></div><div><dt className="text-ink-500">Unit cost</dt><dd>{item.unit_cost ? `${money(item.unit_cost)} (${item.cost_source})` : "Unknown"}</dd></div><div><dt className="text-ink-500">Supplier</dt><dd>{item.supplier_name ?? "None on record"}</dd></div><div><dt className="text-ink-500">History used</dt><dd>{item.observation_days} days {item.confidence === "low" && <Badge tone="warning">low confidence</Badge>}</dd></div></dl>
    </Modal>
  );
}

function Restock() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const [cover, setCover] = useState("");
  const q = useGet<RestockReport>("/restocking/recommendations", { branch_id: branchId, cover_days: cover || undefined });
  const calc = useDialog<RestockItem>();
  const d = q.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-4">
        {(["critical", "high", "medium"] as const).map((u) => <StatCard key={u} label={`${u[0].toUpperCase()}${u.slice(1)} urgency`} value={d ? d.counts[u] : ""} loading={q.isLoading} tone={u === "critical" ? "danger" : u === "high" ? "warning" : "neutral"} />)}
        <StatCard label="Estimated reorder cost" value={d ? money(d.total_estimated_cost, cur) : ""} loading={q.isLoading} hint="Where a price is known" />
      </div>
      <Card><Toolbar><label htmlFor="cover" className="text-sm text-ink-600">Order should cover</label><Select id="cover" className="w-40" value={cover} onChange={(e) => setCover(e.target.value)}><option value="">Default ({d?.cover_days ?? "…"} days)</option><option value="7">Next week (7 days)</option><option value="14">14 days</option><option value="30">30 days</option></Select></Toolbar>
        <DataTable caption="Restocking recommendations" rows={d?.items} rowKey={(i) => `${i.branch_id}-${i.medicine_id}`} loading={q.isLoading} error={q.error?.message} onRetry={() => q.refetch()} empty={{ title: "Nothing needs reordering", description: "Every stocked medicine is above its reorder point." }}
          columns={[{ header: "Urgency", cell: (i) => <StatusBadge status={i.urgency} /> }, { header: "Medicine", cell: (i) => <div><p className="font-medium">{i.medicine_name}</p><p className="text-xs text-ink-500">{i.branch_name}</p></div> },
            { header: "Available", align: "right", cell: (i) => i.available_quantity }, { header: "On order", align: "right", cell: (i) => i.pending_po_quantity }, { header: "Avg/day", align: "right", cell: (i) => num(i.avg_daily_sales).toFixed(2) },
            { header: "Days left", align: "right", cell: (i) => i.days_of_stock_remaining ?? "—" }, { header: "Suggested qty", align: "right", cell: (i) => <strong>{i.suggested_quantity}</strong> }, { header: "Est. cost", align: "right", cell: (i) => (i.estimated_cost ? money(i.estimated_cost, cur) : "—") },
            { header: "Confidence", cell: (i) => <StatusBadge status={i.confidence} /> }, { header: "", align: "right", cell: (i) => <Button variant="ghost" size="sm" onClick={() => calc.open(i)}>Show calculation</Button> }]} /></Card>
      {d && <ul className="space-y-1 text-xs text-ink-500">{d.notes.map((n) => <li key={n} className="flex gap-2"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />{n}</li>)}</ul>}
      {calc.value && <Calc item={calc.value} onClose={calc.close} />}
    </div>
  );
}

export default function AnalyticsPage() {
  return (
    <>
      <PageHeader title="Analytics & reports" description="Sales, margins, slow-moving stock and restocking, computed deterministically from your own data." />
      <Tabs tabs={[{ id: "sales", label: "Sales & margin", content: <Sales /> }, { id: "compare", label: "Month comparison", content: <Compare /> }, { id: "restock", label: "Restocking", content: <Restock /> }, { id: "slow", label: "Slow-moving stock", content: <Slow /> }, { id: "branches", label: "Branches", content: <Branches /> }]} />
    </>
  );
}
