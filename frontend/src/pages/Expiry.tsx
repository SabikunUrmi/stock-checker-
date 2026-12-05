import { AlertTriangle, CalendarClock } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useDialog } from "@/components/common/confirm";
import { PageHeader, StatCard, Toolbar } from "@/components/common/page";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert, LoadingBlock } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useAuth, useCurrency } from "@/lib/auth";
import { date, int, money, num } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Batch, ExpiryDashboard, Page } from "@/lib/types";

type Mode = { batch: Batch; kind: "remove" | "return" };

function ActionDialog({ mode, onClose }: { mode: Mode; onClose: () => void }) {
  const { batch, kind } = mode;
  const cur = useCurrency();
  const [qty, setQty] = useState(String(batch.current_quantity));
  const [reason, setReason] = useState("");
  const q = Number(qty);
  const save = useAction((b: object) => api.post<{ quantity: number; cost_value: string }>(`/expiry/batches/${batch.id}/${kind === "remove" ? "remove" : "supplier-return"}`, b),
    { invalidate: ["/expiry", "/inventory", "/analytics", "/notifications"], success: kind === "remove" ? "Expired stock removed from inventory" : "Return recorded", onSuccess: onClose });
  const valid = q >= 1 && q <= batch.current_quantity && (kind === "remove" || reason.trim().length >= 3);
  return (
    <Modal open onClose={onClose} title={kind === "remove" ? "Remove expired stock" : "Return to supplier"} description={`${batch.medicine_name} · batch ${batch.batch_number} · expires ${date(batch.expiry_date)}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button variant={kind === "remove" ? "danger" : "primary"} loading={save.isPending} disabled={!valid}
        onClick={() => save.mutate({ quantity: q, reason: reason.trim() || null })}>{kind === "remove" ? "Remove from stock" : "Record return"}</Button></>}>
      <div className="space-y-4">
        <Alert tone="info">{kind === "remove" ? "This writes the units off in the stock ledger. Physically quarantine and dispose of them per your SOP." : "Records stock leaving for the supplier. Agree the credit note with them separately."}</Alert>
        <Field label="Quantity" hint={`${batch.current_quantity} on hand`}>{(p) => <Input {...p} type="number" min={1} max={batch.current_quantity} value={qty} onChange={(e) => setQty(e.target.value)} />}</Field>
        <Field label="Reason" required={kind === "return"}>{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={kind === "remove" ? "e.g. Destroyed with witness, register #12" : "e.g. Near-expiry return agreed with rep"} />}</Field>
        <p className="text-sm text-ink-600">Cost value: <strong>{money(num(batch.purchase_price) * (q || 0), cur)}</strong></p>
      </div>
    </Modal>
  );
}

export default function ExpiryPage() {
  const { branchId, isManager } = useAuth();
  const cur = useCurrency();
  const [days, setDays] = useState("");
  const [status, setStatus] = useState<"near_expiry" | "expired">("near_expiry");
  const [page, setPage] = useState(1);
  const dash = useGet<ExpiryDashboard>("/expiry/dashboard", { branch_id: branchId, warning_days: days || undefined });
  const list = useGet<Page<Batch>>("/expiry/batches", { branch_id: branchId, status, within_days: status === "near_expiry" ? days || undefined : undefined, page, page_size: 15 });
  const act = useDialog<Mode>();
  const d = dash.data;
  const colors: Record<string, string> = { expired: "#dc2626", d30: "#f59e0b", d60: "#fbbf24", d90: "#fcd34d", later: "#2a9d80" };
  return (
    <>
      <PageHeader title="Expiry management" description="Find stock before it expires. Expired medicine is never sellable and is never removed automatically."
        actions={<div className="flex items-center gap-2"><label htmlFor="warn" className="text-sm text-ink-600">Warning period</label><Select id="warn" className="w-36" value={days} onChange={(e) => { setDays(e.target.value); setPage(1); }}>
          <option value="">Default ({d?.warning_days ?? "…"} days)</option>{[30, 60, 90, 120, 180].map((x) => <option key={x} value={x}>{x} days</option>)}</Select></div>} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Expired batches" value={d ? int(d.expired_batches) : ""} hint={d ? `${int(d.expired_units)} units` : ""} tone={d?.expired_batches ? "danger" : "neutral"} icon={<AlertTriangle className="h-5 w-5" />} loading={dash.isLoading} />
        <StatCard label="Expired exposure (cost)" value={d ? money(d.expired_cost_exposure, cur) : ""} hint="Write-off risk" tone={d && num(d.expired_cost_exposure) > 0 ? "danger" : "neutral"} loading={dash.isLoading} />
        <StatCard label="Near-expiry batches" value={d ? int(d.near_expiry_batches) : ""} hint={d ? `${int(d.near_expiry_units)} units within ${d.warning_days} days` : ""} tone={d?.near_expiry_batches ? "warning" : "neutral"} icon={<CalendarClock className="h-5 w-5" />} loading={dash.isLoading} />
        <StatCard label="Near-expiry exposure (cost)" value={d ? money(d.near_expiry_cost_exposure, cur) : ""} hint="Sell first (FEFO) or return" tone={d && num(d.near_expiry_cost_exposure) > 0 ? "warning" : "neutral"} loading={dash.isLoading} />
      </div>
      <Card className="mb-6">
        <CardHeader title="Cost exposure by time to expiry" description={`Units on hand valued at purchase cost, in ${cur}`} />
        <CardBody>{dash.isLoading ? <LoadingBlock rows={2} /> : (
          <div className="h-56" role="img" aria-label="Bar chart of inventory cost exposure grouped by time to expiry">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d?.buckets.map((b) => ({ ...b, value: num(b.cost_exposure) }))}>
                <CartesianGrid vertical={false} stroke="#eef0f4" /><XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
                <YAxis tickLine={false} axisLine={false} fontSize={12} width={52} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : v)} />
                <Tooltip formatter={(v: number) => money(v, cur)} cursor={{ fill: "#f7f8fa" }} />
                <Bar dataKey="value" name="Cost exposure" radius={[4, 4, 0, 0]}>{d?.buckets.map((b) => <Cell key={b.key} fill={colors[b.key] ?? "#fbbf24"} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>)}</CardBody>
      </Card>
      <Card>
        <Toolbar>
          <div role="group" aria-label="Report type" className="inline-flex rounded-lg border border-ink-300 p-0.5">
            {(["near_expiry", "expired"] as const).map((s) => <button key={s} aria-pressed={status === s} onClick={() => { setStatus(s); setPage(1); }}
              className={`rounded-md px-3 py-1 text-sm font-medium ${status === s ? "bg-brand-600 text-white" : "text-ink-600 hover:bg-ink-100"}`}>{s === "expired" ? "Expired" : "Near expiry"}</button>)}
          </div>
        </Toolbar>
        <DataTable caption="Batch-wise expiry report" rows={list.data?.items} rowKey={(b) => b.id} loading={list.isLoading} error={list.error?.message} onRetry={() => list.refetch()} page={page} pageSize={15} total={list.data?.total} onPage={setPage}
          empty={{ title: status === "expired" ? "No expired stock" : "Nothing is close to expiring", description: "Good news: nothing needs action here." }}
          columns={[
            { header: "Medicine", cell: (b) => <div><p className="font-medium">{b.medicine_name}</p><p className="text-xs text-ink-500">Batch {b.batch_number} · {b.branch_name}</p></div> },
            { header: "Expiry", cell: (b) => <div><p>{date(b.expiry_date)}</p><p className="text-xs text-ink-500">{b.days_to_expiry < 0 ? `${-b.days_to_expiry} days ago` : `in ${b.days_to_expiry} days`}</p></div> },
            { header: "Status", cell: (b) => <StatusBadge status={b.status} /> }, { header: "Units", align: "right", cell: (b) => b.current_quantity },
            { header: "Cost exposure", align: "right", cell: (b) => money(b.stock_value, cur) },
            ...(isManager ? [{ header: "", align: "right" as const, cell: (b: Batch) => (
              <div className="flex justify-end gap-1">
                {b.status === "expired" && <Button variant="outline" size="sm" onClick={() => act.open({ batch: b, kind: "remove" })}>Remove</Button>}
                {b.supplier_id && <Button variant="outline" size="sm" onClick={() => act.open({ batch: b, kind: "return" })}>Return to supplier</Button>}
              </div>) }] : []),
          ]} />
      </Card>
      {act.value && <ActionDialog mode={act.value} onClose={act.close} />}
    </>
  );
}
