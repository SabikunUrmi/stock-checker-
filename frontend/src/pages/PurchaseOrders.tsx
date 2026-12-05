import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { BranchSelect, MedicinePicker, SupplierSelect } from "@/components/common/pickers";
import { ConfirmDialog, useDialog } from "@/components/common/confirm";
import { PageHeader, Toolbar } from "@/components/common/page";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert, LoadingBlock } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useAuth, useCurrency } from "@/lib/auth";
import { date, isoToday, money, num } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Medicine, Page, PO } from "@/lib/types";

const INV = ["/purchase-orders", "/inventory", "/analytics", "/restocking", "/suppliers"];
interface Line { med: Medicine | null; qty: string; price: string }

function CreateDialog({ onClose }: { onClose: () => void }) {
  const { branchId, branches } = useAuth();
  const cur = useCurrency();
  const [f, setF] = useState({ branch_id: branchId || branches[0]?.id || "", supplier_id: "", expected_date: "", notes: "" });
  const [lines, setLines] = useState<Line[]>([{ med: null, qty: "", price: "" }]);
  const upd = (i: number, p: Partial<Line>) => setLines(lines.map((l, j) => (j === i ? { ...l, ...p } : l)));
  const valid = lines.filter((l) => l.med && Number(l.qty) > 0 && l.price !== "");
  const dup = new Set(valid.map((l) => l.med!.id)).size !== valid.length;
  const total = valid.reduce((s, l) => s + Number(l.qty) * num(l.price), 0);
  const save = useAction((b: object) => api.post<PO>("/purchase-orders", b), { invalidate: INV, success: "Purchase order saved as draft", onSuccess: onClose });
  return (
    <Modal open onClose={onClose} wide title="New purchase order" description="Saved as a draft. Submit it when you place the order with the supplier."
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={!f.branch_id || !f.supplier_id || !valid.length || dup}
        onClick={() => save.mutate({ branch_id: f.branch_id, supplier_id: f.supplier_id, expected_date: f.expected_date || null, notes: f.notes || null, items: valid.map((l) => ({ medicine_id: l.med!.id, quantity: Number(l.qty), unit_price: l.price })) })}>Save draft</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Deliver to branch" required>{(p) => <BranchSelect {...p} value={f.branch_id} onChange={(v) => setF({ ...f, branch_id: v })} />}</Field>
          <Field label="Supplier" required>{(p) => <SupplierSelect {...p} value={f.supplier_id} onChange={(v) => setF({ ...f, supplier_id: v })} />}</Field>
          <Field label="Expected date">{(p) => <Input {...p} type="date" min={isoToday()} value={f.expected_date} onChange={(e) => setF({ ...f, expected_date: e.target.value })} />}</Field>
        </div>
        <div>
          <p className="mb-1 text-sm font-medium text-ink-700">Items</p>
          <div className="space-y-2">
            {lines.map((l, i) => (
              <div key={i} className="grid items-center gap-2 sm:grid-cols-[1fr_6rem_8rem_2rem]">
                <MedicinePicker value={l.med} onChange={(m) => upd(i, { med: m })} id={`po-med-${i}`} />
                <Input aria-label="Quantity" type="number" min={1} placeholder="Qty" value={l.qty} onChange={(e) => upd(i, { qty: e.target.value })} />
                <Input aria-label="Unit price" type="number" min={0} step="0.01" placeholder={`Unit price`} value={l.price} onChange={(e) => upd(i, { price: e.target.value })} />
                <button type="button" aria-label="Remove line" disabled={lines.length === 1} className="text-ink-400 hover:text-red-600 disabled:opacity-30" onClick={() => setLines(lines.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
          <Button variant="ghost" size="sm" className="mt-2" onClick={() => setLines([...lines, { med: null, qty: "", price: "" }])}><Plus className="h-4 w-4" aria-hidden />Add item</Button>
          {dup && <Alert tone="danger">Each medicine can appear only once per order.</Alert>}
        </div>
        <Field label="Notes">{(p) => <Textarea {...p} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} />}</Field>
        <p className="text-right text-sm text-ink-600">Order total: <strong className="tabular text-base text-ink-900">{money(total, cur)}</strong></p>
      </div>
    </Modal>
  );
}

function ReceiveForm({ po, onDone }: { po: PO; onDone: () => void }) {
  const [rows, setRows] = useState<Record<string, { qty: string; batch: string; mfg: string; exp: string; price: string }>>({});
  const open = po.items.filter((i) => i.received_quantity < i.ordered_quantity);
  const row = (id: string) => rows[id] ?? { qty: "", batch: "", mfg: "", exp: "", price: "" };
  const set = (id: string, p: Partial<ReturnType<typeof row>>) => setRows({ ...rows, [id]: { ...row(id), ...p } });
  const lines = open.filter((i) => Number(row(i.id).qty) > 0);
  const complete = lines.length > 0 && lines.every((i) => row(i.id).batch.trim() && row(i.id).exp && row(i.id).price !== "" && Number(row(i.id).qty) <= i.ordered_quantity - i.received_quantity);
  const save = useAction((b: object) => api.post<PO>(`/purchase-orders/${po.id}/receive`, b), { invalidate: INV, success: "Goods received into inventory", onSuccess: onDone });
  return (
    <div className="space-y-3">
      <Alert tone="info">Enter the quantity actually received for each item that arrived. Batches and the stock ledger update together, or not at all.</Alert>
      {open.map((i) => {
        const r = row(i.id);
        return (
          <div key={i.id} className="rounded-lg border border-ink-200 p-3">
            <p className="text-sm font-medium">{i.medicine_name} <span className="font-normal text-ink-500">· {i.ordered_quantity - i.received_quantity} outstanding</span></p>
            <div className="mt-2 grid gap-2 sm:grid-cols-5">
              <Input aria-label={`Quantity received, ${i.medicine_name}`} type="number" min={0} max={i.ordered_quantity - i.received_quantity} placeholder="Qty" value={r.qty} onChange={(e) => set(i.id, { qty: e.target.value })} />
              <Input aria-label={`Batch number, ${i.medicine_name}`} placeholder="Batch no." value={r.batch} onChange={(e) => set(i.id, { batch: e.target.value })} />
              <Input aria-label={`Manufacturing date, ${i.medicine_name}`} type="date" max={isoToday()} value={r.mfg} onChange={(e) => set(i.id, { mfg: e.target.value })} title="Manufacturing date (optional)" />
              <Input aria-label={`Expiry date, ${i.medicine_name}`} type="date" min={isoToday()} value={r.exp} onChange={(e) => set(i.id, { exp: e.target.value })} title="Expiry date" />
              <Input aria-label={`Selling price, ${i.medicine_name}`} type="number" min={0} step="0.01" placeholder="Sell price" value={r.price} onChange={(e) => set(i.id, { price: e.target.value })} />
            </div>
          </div>
        );
      })}
      <div className="flex justify-end"><Button loading={save.isPending} disabled={!complete} onClick={() => save.mutate({ lines: lines.map((i) => ({ item_id: i.id, quantity: Number(row(i.id).qty), batch_number: row(i.id).batch.trim(), manufacturing_date: row(i.id).mfg || null, expiry_date: row(i.id).exp, selling_price: row(i.id).price })) })}>Receive into inventory</Button></div>
    </div>
  );
}

function PayForm({ po, onDone }: { po: PO; onDone: () => void }) {
  const [amount, setAmount] = useState(po.outstanding_amount);
  const [method, setMethod] = useState("bank_transfer");
  const [reference, setReference] = useState("");
  const save = useAction((b: object) => api.post<PO>(`/purchase-orders/${po.id}/payments`, b), { invalidate: INV, success: "Payment recorded", onSuccess: onDone });
  return (
    <div className="grid items-end gap-3 sm:grid-cols-[8rem_10rem_1fr_auto]">
      <Field label="Amount">{(p) => <Input {...p} type="number" min={0.01} step="0.01" max={po.outstanding_amount} value={amount} onChange={(e) => setAmount(e.target.value)} />}</Field>
      <Field label="Method">{(p) => <Select {...p} value={method} onChange={(e) => setMethod(e.target.value)}><option value="bank_transfer">Bank transfer</option><option value="mobile_banking">Mobile banking</option><option value="cash">Cash</option><option value="cheque">Cheque</option><option value="other">Other</option></Select>}</Field>
      <Field label="Reference">{(p) => <Input {...p} value={reference} onChange={(e) => setReference(e.target.value)} placeholder="Txn / cheque no." />}</Field>
      <Button loading={save.isPending} disabled={num(amount) <= 0 || num(amount) > num(po.outstanding_amount)} onClick={() => save.mutate({ amount, method, reference: reference || null })}>Record payment</Button>
    </div>
  );
}

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const cur = useCurrency();
  const q = useGet<PO>(`/purchase-orders/${id}`);
  const payments = useGet<{ id: string; amount: string; method: string; paid_on: string; reference: string | null }[]>(`/purchase-orders/${id}/payments`);
  const [view, setView] = useState<"" | "receive" | "pay">("");
  const cancel = useDialog();
  const submit = useAction(() => api.post(`/purchase-orders/${id}/submit`), { invalidate: INV, success: "Order submitted" });
  const doCancel = useAction(() => api.post(`/purchase-orders/${id}/cancel`), { invalidate: INV, success: "Order cancelled", onSuccess: cancel.close });
  const po = q.data;
  return (
    <Modal open onClose={onClose} wide title={po ? `Purchase order ${po.po_number}` : "Purchase order"} description={po ? `${po.supplier_name} → ${po.branch_name}` : undefined}>
      {!po ? <LoadingBlock rows={3} /> : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 text-sm"><StatusBadge status={po.status} /><span className="text-ink-500">Ordered {date(po.order_date)}{po.expected_date ? ` · expected ${date(po.expected_date)}` : ""}</span>
            <span className="ml-auto flex items-center gap-2">Payment <StatusBadge status={po.payment_status} /></span></div>
          <DataTable caption="Order items" rows={po.items} rowKey={(i) => i.id} columns={[
            { header: "Medicine", cell: (i) => i.medicine_name }, { header: "Ordered", align: "right", cell: (i) => i.ordered_quantity }, { header: "Received", align: "right", cell: (i) => i.received_quantity },
            { header: "Unit price", align: "right", cell: (i) => money(i.unit_price, cur) }, { header: "Line total", align: "right", cell: (i) => money(i.line_total, cur) }]} />
          <div className="grid gap-2 rounded-lg bg-ink-50 p-3 text-sm sm:grid-cols-3"><span>Total <strong className="tabular block text-base">{money(po.total_amount, cur)}</strong></span><span>Paid <strong className="tabular block text-base">{money(po.paid_amount, cur)}</strong></span><span>Outstanding <strong className="tabular block text-base">{money(po.outstanding_amount, cur)}</strong></span></div>
          {po.notes && <p className="text-sm text-ink-600">Notes: {po.notes}</p>}
          {!!payments.data?.length && <div><p className="mb-1 text-sm font-medium">Payments</p><ul className="divide-y divide-ink-100 rounded-lg border border-ink-200 text-sm">{payments.data.map((p) => <li key={p.id} className="flex justify-between px-3 py-2"><span>{date(p.paid_on)} · {p.method.replace("_", " ")}{p.reference ? ` · ${p.reference}` : ""}</span><span className="tabular font-medium">{money(p.amount, cur)}</span></li>)}</ul></div>}
          {view === "receive" && <ReceiveForm po={po} onDone={() => setView("")} />}
          {view === "pay" && <PayForm po={po} onDone={() => setView("")} />}
          {!view && (
            <div className="flex flex-wrap justify-end gap-2">
              {po.status === "draft" && <Button loading={submit.isPending} onClick={() => submit.mutate(undefined)}>Submit order</Button>}
              {(po.status === "submitted" || po.status === "partially_received") && <Button onClick={() => setView("receive")}>Receive goods</Button>}
              {(po.status === "submitted" || po.status === "partially_received" || po.status === "received") && num(po.outstanding_amount) > 0 && <Button variant="outline" onClick={() => setView("pay")}>Record payment</Button>}
              {(po.status === "draft" || po.status === "submitted") && <Button variant="outline" onClick={() => cancel.open()}>Cancel order</Button>}
            </div>
          )}
          {view && <div className="flex justify-end"><Button variant="ghost" size="sm" onClick={() => setView("")}>Back</Button></div>}
        </div>
      )}
      <ConfirmDialog open={cancel.isOpen} onClose={cancel.close} danger title="Cancel this order?" confirmLabel="Cancel order" loading={doCancel.isPending} onConfirm={() => doCancel.mutate(undefined)}>
        <p>The order will be marked cancelled. Orders that have already received goods cannot be cancelled.</p>
      </ConfirmDialog>
    </Modal>
  );
}

export default function PurchaseOrdersPage() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const [status, setStatus] = useState(""); const [page, setPage] = useState(1);
  const list = useGet<Page<PO>>("/purchase-orders", { branch_id: branchId, status, page, page_size: 20 });
  const create = useDialog();
  const detail = useDialog<string>();
  return (
    <>
      <PageHeader title="Purchase orders" description="Draft → Submitted → Partially received → Received. Receiving updates batches and the stock ledger atomically." actions={<Button onClick={() => create.open()}><Plus className="h-4 w-4" aria-hidden />New order</Button>} />
      <Card>
        <Toolbar><Select aria-label="Status" className="w-48" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["draft", "submitted", "partially_received", "received", "cancelled"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select></Toolbar>
        <DataTable caption="Purchase orders" rows={list.data?.items} rowKey={(p) => p.id} loading={list.isLoading} error={list.error?.message} onRetry={() => list.refetch()} page={page} pageSize={20} total={list.data?.total} onPage={setPage} onRowClick={(p) => detail.open(p.id)}
          empty={{ title: "No purchase orders", description: "Create an order for a supplier, or start from the restocking recommendations in Analytics.", action: <Button onClick={() => create.open()}>New order</Button> }}
          columns={[{ header: "Order", cell: (p) => <div><p className="font-medium">{p.po_number}</p><p className="text-xs text-ink-500">{date(p.order_date)}</p></div> }, { header: "Supplier", cell: (p) => p.supplier_name }, { header: "Branch", cell: (p) => p.branch_name },
            { header: "Status", cell: (p) => <StatusBadge status={p.status} /> }, { header: "Payment", cell: (p) => <StatusBadge status={p.payment_status} /> }, { header: "Total", align: "right", cell: (p) => money(p.total_amount, cur) }]} />
      </Card>
      {create.isOpen && <CreateDialog onClose={create.close} />}
      {detail.value && <Detail id={detail.value} onClose={detail.close} />}
    </>
  );
}
