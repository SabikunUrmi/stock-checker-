import { ArrowRightLeft, PackagePlus, SlidersHorizontal } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { BranchSelect, MedicinePicker, SupplierSelect } from "@/components/common/pickers";
import { useDialog } from "@/components/common/confirm";
import { PageHeader, StatCard, Toolbar } from "@/components/common/page";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth, useCurrency } from "@/lib/auth";
import { date, dateTime, isoToday, money, titleCase } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Batch, Medicine, Page, StockLevel, Tx, Valuation } from "@/lib/types";

const INV = ["/inventory", "/analytics", "/expiry", "/restocking"];

function ReceiveDialog({ onClose }: { onClose: () => void }) {
  const { branchId, branches } = useAuth();
  const [med, setMed] = useState<Medicine | null>(null);
  const [f, setF] = useState({ branch_id: branchId || branches[0]?.id || "", supplier_id: "", batch_number: "", manufacturing_date: "", expiry_date: "", purchase_price: "", selling_price: "", quantity: "" });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  const save = useAction((b: object) => api.post("/inventory/receive", b), { invalidate: INV, success: "Stock received", onSuccess: onClose });
  const ok = med && f.branch_id && f.batch_number && f.expiry_date && f.purchase_price !== "" && f.selling_price !== "" && Number(f.quantity) > 0;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ branch_id: f.branch_id, medicine_id: med!.id, supplier_id: f.supplier_id || null, batch_number: f.batch_number.trim(), manufacturing_date: f.manufacturing_date || null, expiry_date: f.expiry_date, purchase_price: f.purchase_price, selling_price: f.selling_price, quantity: Number(f.quantity) });
  };
  return (
    <Modal open onClose={onClose} title="Receive stock" description="Creates a batch (or adds to an existing batch with the same number) and records it in the stock ledger." wide
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="recv-form" loading={save.isPending} disabled={!ok}>Receive stock</Button></>}>
      <form id="recv-form" onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Branch" required>{(p) => <BranchSelect {...p} value={f.branch_id} onChange={(v) => setF({ ...f, branch_id: v })} />}</Field>
        <Field label="Supplier">{(p) => <SupplierSelect {...p} allowNone value={f.supplier_id} onChange={(v) => setF({ ...f, supplier_id: v })} />}</Field>
        <Field label="Medicine" required className="sm:col-span-2">{(p) => <MedicinePicker id={p.id} value={med} onChange={setMed} />}</Field>
        <Field label="Batch number" required>{(p) => <Input {...p} value={f.batch_number} onChange={set("batch_number")} />}</Field>
        <Field label="Quantity" required>{(p) => <Input {...p} type="number" min={1} value={f.quantity} onChange={set("quantity")} />}</Field>
        <Field label="Manufacturing date">{(p) => <Input {...p} type="date" max={isoToday()} value={f.manufacturing_date} onChange={set("manufacturing_date")} />}</Field>
        <Field label="Expiry date" required hint="Expired stock cannot be received.">{(p) => <Input {...p} type="date" min={isoToday()} value={f.expiry_date} onChange={set("expiry_date")} />}</Field>
        <Field label="Purchase price (per unit)" required>{(p) => <Input {...p} type="number" min={0} step="0.01" value={f.purchase_price} onChange={set("purchase_price")} />}</Field>
        <Field label="Selling price (per unit)" required>{(p) => <Input {...p} type="number" min={0} step="0.01" value={f.selling_price} onChange={set("selling_price")} />}</Field>
      </form>
    </Modal>
  );
}

function AdjustDialog({ batch, onClose }: { batch: Batch; onClose: () => void }) {
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState("");
  const d = Number(delta);
  const after = batch.current_quantity + (Number.isFinite(d) ? d : 0);
  const save = useAction((b: object) => api.post(`/inventory/batches/${batch.id}/adjust`, b), { invalidate: INV, success: "Stock adjusted", onSuccess: onClose });
  return (
    <Modal open onClose={onClose} title="Adjust stock" description={`${batch.medicine_name} · batch ${batch.batch_number} · ${batch.branch_name}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!d || after < 0 || reason.trim().length < 3} onClick={() => save.mutate({ quantity_delta: d, reason: reason.trim() })}>Apply adjustment</Button></>}>
      <div className="space-y-4">
        <Field label="Change in quantity" hint="Use a negative number to remove stock (e.g. -4 for damage or count correction).">{(p) => <Input {...p} type="number" value={delta} onChange={(e) => setDelta(e.target.value)} autoFocus />}</Field>
        <Field label="Reason" required>{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Stock count correction" />}</Field>
        <p className="text-sm text-ink-600">Current <strong>{batch.current_quantity}</strong> → new <strong className={after < 0 ? "text-red-600" : ""}>{after}</strong></p>
        {after < 0 && <Alert tone="danger">Stock cannot go below zero.</Alert>}
      </div>
    </Modal>
  );
}

function TransferDialog({ batch, onClose }: { batch: Batch; onClose: () => void }) {
  const { branches } = useAuth();
  const [to, setTo] = useState("");
  const [qty, setQty] = useState("");
  const [note, setNote] = useState("");
  const save = useAction((b: object) => api.post(`/inventory/batches/${batch.id}/transfer`, b), { invalidate: INV, success: "Stock transferred", onSuccess: onClose });
  return (
    <Modal open onClose={onClose} title="Transfer stock" description={`${batch.medicine_name} · batch ${batch.batch_number} · ${batch.current_quantity} available at ${batch.branch_name}`}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!to || Number(qty) < 1 || Number(qty) > batch.current_quantity} onClick={() => save.mutate({ to_branch_id: to, quantity: Number(qty), note: note || null })}>Transfer</Button></>}>
      <div className="space-y-4">
        <Field label="Destination branch" required>{(p) => <Select {...p} value={to} onChange={(e) => setTo(e.target.value)}><option value="">Select…</option>{branches.filter((b) => b.id !== batch.branch_id && b.is_active).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select>}</Field>
        <Field label="Quantity" required hint={`Up to ${batch.current_quantity}`}>{(p) => <Input {...p} type="number" min={1} max={batch.current_quantity} value={qty} onChange={(e) => setQty(e.target.value)} />}</Field>
        <Field label="Note">{(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
      </div>
    </Modal>
  );
}

export default function InventoryPage() {
  const { branchId, isManager } = useAuth();
  const cur = useCurrency();
  const [tab, setTab] = useState("batches");
  const val = useGet<Valuation>("/inventory/valuation", { branch_id: branchId });
  const recv = useDialog();
  const adj = useDialog<Batch>();
  const xfer = useDialog<Batch>();

  const [q, setQ] = useState(""); const [search, setSearch] = useState(""); const [status, setStatus] = useState(""); const [inStock, setInStock] = useState(true); const [page, setPage] = useState(1);
  useEffect(() => { const t = setTimeout(() => { setSearch(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const batches = useGet<Page<Batch>>("/inventory/batches", { branch_id: branchId, q: search, status, in_stock_only: inStock, page, page_size: 20 });
  const [lowOnly, setLowOnly] = useState(false);
  const levels = useGet<StockLevel[]>("/inventory/stock-levels", { branch_id: branchId, low_only: lowOnly }, { enabled: tab === "levels" });
  const [txType, setTxType] = useState(""); const [txPage, setTxPage] = useState(1);
  const tx = useGet<Page<Tx>>("/inventory/transactions", { branch_id: branchId, type: txType, page: txPage, page_size: 20 }, { enabled: tab === "ledger" });

  return (
    <>
      <PageHeader title="Inventory" description="Stock is tracked per branch and batch. Every change is recorded in the ledger; expired stock is never counted as available."
        actions={isManager && <Button onClick={() => recv.open()}><PackagePlus className="h-4 w-4" aria-hidden />Receive stock</Button>} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Stock value at cost" value={val.data ? money(val.data.saleable_cost_value, cur) : ""} hint="Saleable stock" loading={val.isLoading} />
        <StatCard label="Retail value" value={val.data ? money(val.data.saleable_retail_value, cur) : ""} hint="At current selling prices" loading={val.isLoading} />
        <StatCard label="Potential gross margin" value={val.data ? money(val.data.potential_gross_margin, cur) : ""} loading={val.isLoading} tone="success" />
        <StatCard label="Expired stock (cost)" value={val.data ? money(val.data.expired_cost_value, cur) : ""} hint="Excluded from the above" loading={val.isLoading} tone={val.data && Number(val.data.expired_cost_value) > 0 ? "danger" : "neutral"} to="/expiry" />
      </div>
      <Card>
        <div className="px-4 pt-3">
          <Tabs value={tab} onChange={setTab} tabs={[
            { id: "batches", label: "Batches", content: (
              <div className="-mx-4">
                <Toolbar>
                  <Input aria-label="Search batches" className="w-64" placeholder="Search medicine or batch…" value={q} onChange={(e) => setQ(e.target.value)} />
                  <Select aria-label="Status" className="w-40" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">Any status</option><option value="ok">OK</option><option value="near_expiry">Near expiry</option><option value="expired">Expired</option><option value="depleted">Depleted</option></Select>
                  <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" className="h-4 w-4 rounded border-ink-300 text-brand-600" checked={inStock} onChange={(e) => { setInStock(e.target.checked); setPage(1); }} />In stock only</label>
                </Toolbar>
                <DataTable caption="Batches" rows={batches.data?.items} rowKey={(b) => b.id} loading={batches.isLoading} error={batches.error?.message} onRetry={() => batches.refetch()} page={page} pageSize={20} total={batches.data?.total} onPage={setPage}
                  empty={{ title: "No batches found", description: isManager ? "Receive stock to create your first batch." : undefined }}
                  columns={[
                    { header: "Medicine", cell: (b) => <div><p className="font-medium">{b.medicine_name}</p><p className="text-xs text-ink-500">Batch {b.batch_number} · {b.branch_name}</p></div> },
                    { header: "Expiry", cell: (b) => <div><p>{date(b.expiry_date)}</p><p className="text-xs text-ink-500">{b.days_to_expiry < 0 ? `${-b.days_to_expiry} days ago` : `in ${b.days_to_expiry} days`}</p></div> },
                    { header: "Status", cell: (b) => <StatusBadge status={b.status} /> },
                    { header: "On hand", align: "right", cell: (b) => <span>{b.current_quantity}<span className="text-ink-400"> / {b.initial_quantity}</span></span> },
                    { header: "Cost", align: "right", cell: (b) => money(b.purchase_price, cur) }, { header: "Price", align: "right", cell: (b) => money(b.selling_price, cur) },
                    { header: "Value", align: "right", cell: (b) => money(b.stock_value, cur) },
                    ...(isManager ? [{ header: "", align: "right" as const, cell: (b: Batch) => (
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" aria-label={`Adjust ${b.medicine_name} batch ${b.batch_number}`} onClick={() => adj.open(b)}><SlidersHorizontal className="h-4 w-4" /></Button>
                        <Button variant="ghost" size="sm" aria-label={`Transfer ${b.medicine_name} batch ${b.batch_number}`} disabled={b.current_quantity === 0 || b.status === "expired"} onClick={() => xfer.open(b)}><ArrowRightLeft className="h-4 w-4" /></Button>
                      </div>) }] : []),
                  ]} />
              </div>) },
            { id: "levels", label: "Stock by medicine", content: (
              <div className="-mx-4">
                <Toolbar><label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" className="h-4 w-4 rounded border-ink-300 text-brand-600" checked={lowOnly} onChange={(e) => setLowOnly(e.target.checked)} />Low stock only</label></Toolbar>
                <DataTable caption="Stock by medicine" rows={levels.data} rowKey={(l) => `${l.branch_id}-${l.medicine_id}`} loading={levels.isLoading} error={levels.error?.message}
                  empty={{ title: lowOnly ? "Nothing is below its minimum" : "No stock recorded" }}
                  columns={[{ header: "Medicine", cell: (l) => <span className="font-medium">{l.medicine_name}</span> }, { header: "Branch", cell: (l) => l.branch_name },
                    { header: "Saleable", align: "right", cell: (l) => l.saleable_quantity }, { header: "Minimum", align: "right", cell: (l) => l.min_stock_threshold },
                    { header: "Expired units", align: "right", cell: (l) => (l.expired_quantity ? <span className="text-red-600">{l.expired_quantity}</span> : 0) },
                    { header: "Value", align: "right", cell: (l) => money(l.saleable_value, cur) }, { header: "Flag", cell: (l) => (l.is_low ? <Badge tone="warning">Low stock</Badge> : <Badge tone="success">OK</Badge>) }]} />
              </div>) },
            { id: "ledger", label: "Movement history", content: (
              <div className="-mx-4">
                <Toolbar><Select aria-label="Movement type" className="w-48" value={txType} onChange={(e) => { setTxType(e.target.value); setTxPage(1); }}><option value="">All movements</option>
                  {["receive", "sale", "sale_return", "sale_cancel", "adjustment", "transfer_in", "transfer_out", "expiry_removal", "supplier_return"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</Select></Toolbar>
                <DataTable caption="Stock movements" rows={tx.data?.items} rowKey={(t) => t.id} loading={tx.isLoading} error={tx.error?.message} page={txPage} pageSize={20} total={tx.data?.total} onPage={setTxPage} empty={{ title: "No movements yet" }}
                  columns={[{ header: "When", cell: (t) => dateTime(t.occurred_at) }, { header: "Medicine", cell: (t) => <div><p className="font-medium">{t.medicine_name}</p><p className="text-xs text-ink-500">Batch {t.batch_number}</p></div> },
                    { header: "Type", cell: (t) => <Badge tone={t.quantity_delta > 0 ? "success" : "neutral"}>{titleCase(t.type)}</Badge> },
                    { header: "Change", align: "right", cell: (t) => <span className={t.quantity_delta > 0 ? "text-emerald-600" : "text-red-600"}>{t.quantity_delta > 0 ? "+" : ""}{t.quantity_delta}</span> },
                    { header: "Balance", align: "right", cell: (t) => t.quantity_after }, { header: "Reason", className: "max-w-[14rem] truncate", cell: (t) => t.reason ?? "—" }]} />
              </div>) },
          ]} />
        </div>
      </Card>
      {recv.isOpen && <ReceiveDialog onClose={recv.close} />}
      {adj.value && <AdjustDialog batch={adj.value} onClose={adj.close} />}
      {xfer.value && <TransferDialog batch={xfer.value} onClose={xfer.close} />}
    </>
  );
}
