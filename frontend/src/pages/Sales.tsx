import { useQueries } from "@tanstack/react-query";
import { CheckCircle2, Minus, Plus, ShoppingCart, Trash2 } from "lucide-react";
import { useState } from "react";
import { BranchSelect, MedicinePicker } from "@/components/common/pickers";
import { useDialog } from "@/components/common/confirm";
import { PageHeader, Toolbar } from "@/components/common/page";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth, useCurrency } from "@/lib/auth";
import { date, dateTime, money, num, titleCase } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Medicine, Page, Sale } from "@/lib/types";

const INV = ["/sales", "/inventory", "/analytics", "/restocking", "/expiry"];
interface Fefo { allocated_quantity: number; shortfall: number; lines: { batch_number: string; expiry_date: string; allocate_quantity: number; selling_price: string }[] }
interface CartLine { med: Medicine; qty: number }

function Receipt({ sale, onClose }: { sale: Sale; onClose: () => void }) {
  const cur = useCurrency();
  return (
    <Modal open onClose={onClose} title="Sale completed" description={`${sale.sale_number} · ${sale.branch_name} · ${dateTime(sale.sold_at)}`} footer={<Button onClick={onClose}>New sale</Button>}>
      <div className="mb-3 flex items-center gap-2 text-emerald-700"><CheckCircle2 className="h-5 w-5" aria-hidden /><span className="text-sm font-medium">Stock deducted using first-expiry-first-out</span></div>
      <ul className="divide-y divide-ink-100 text-sm">{sale.items.map((i) => (
        <li key={i.id} className="flex justify-between py-2"><span>{i.medicine_name} × {i.quantity}<span className="block text-xs text-ink-500">Batch {i.batch_number} · exp {date(i.expiry_date)}</span></span><span className="tabular">{money(i.line_total, cur)}</span></li>))}</ul>
      <dl className="mt-3 space-y-1 border-t border-ink-200 pt-3 text-sm">
        <div className="flex justify-between"><dt>Subtotal</dt><dd className="tabular">{money(sale.subtotal, cur)}</dd></div>
        {num(sale.discount_amount) > 0 && <div className="flex justify-between"><dt>Discount</dt><dd className="tabular">−{money(sale.discount_amount, cur)}</dd></div>}
        <div className="flex justify-between text-base font-semibold"><dt>Total ({titleCase(sale.payment_method)})</dt><dd className="tabular">{money(sale.total_amount, cur)}</dd></div>
      </dl>
    </Modal>
  );
}

function POS() {
  const { branchId, branches } = useAuth();
  const cur = useCurrency();
  const [branch, setBranch] = useState(branchId || (branches.length === 1 ? branches[0].id : ""));
  const [cart, setCart] = useState<CartLine[]>([]);
  const [picker, setPicker] = useState<Medicine | null>(null);
  const [discount, setDiscount] = useState("");
  const [payment, setPayment] = useState("cash");
  const [customer, setCustomer] = useState("");
  const receipt = useDialog<Sale>();

  const fefos = useQueries({ queries: cart.map((l) => ({
    queryKey: ["/inventory/fefo", l.med.id, branch, l.qty], enabled: !!branch,
    queryFn: () => api.get<Fefo>("/inventory/fefo", { medicine_id: l.med.id, branch_id: branch, quantity: l.qty }),
  })) });
  const lineTotal = (i: number) => (fefos[i]?.data?.lines ?? []).reduce((s, x) => s + x.allocate_quantity * num(x.selling_price), 0);
  const subtotal = cart.reduce((s, _, i) => s + lineTotal(i), 0);
  const disc = Math.min(num(discount), subtotal);
  const short = cart.some((_, i) => (fefos[i]?.data?.shortfall ?? 0) > 0);
  const loading = fefos.some((f) => f.isLoading);

  const add = (m: Medicine | null) => {
    setPicker(null);
    if (!m) return;
    setCart((c) => (c.some((l) => l.med.id === m.id) ? c.map((l) => (l.med.id === m.id ? { ...l, qty: l.qty + 1 } : l)) : [...c, { med: m, qty: 1 }]));
  };
  const setQty = (id: string, qty: number) => setCart((c) => c.map((l) => (l.med.id === id ? { ...l, qty: Math.max(1, qty || 1) } : l)));
  const sell = useAction((b: object) => api.post<Sale>("/sales", b), { invalidate: INV, onSuccess: (s) => { receipt.open(s); setCart([]); setDiscount(""); setCustomer(""); } });

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
      <Card>
        <CardHeader title="Current sale" description="Batches are chosen automatically: earliest expiry first, expired stock never." />
        <CardBody className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-[14rem_1fr]">
            <Field label="Branch" required>{(p) => <BranchSelect {...p} value={branch} onChange={(v) => { setBranch(v); }} />}</Field>
            <Field label="Add medicine">{(p) => <MedicinePicker id={p.id} value={picker} onChange={add} />}</Field>
          </div>
          {!branch && <Alert tone="warning">Choose the branch you are selling from.</Alert>}
          {!cart.length ? <EmptyState icon={<ShoppingCart className="h-6 w-6" />} title="Cart is empty" description="Search for a medicine above to add it to the sale." /> : (
            <ul className="divide-y divide-ink-100 rounded-lg border border-ink-200">
              {cart.map((l, i) => {
                const f = fefos[i]?.data;
                return (
                  <li key={l.med.id} className="flex flex-wrap items-center gap-3 p-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{l.med.name}{l.med.strength ? ` · ${l.med.strength}` : ""}</p>
                      {f ? (f.shortfall > 0 ? <p className="text-xs font-medium text-red-600">Only {f.allocated_quantity} in stock (non-expired)</p>
                        : <p className="text-xs text-ink-500">{f.lines.map((x) => `${x.allocate_quantity} from batch ${x.batch_number} (exp ${date(x.expiry_date)})`).join(" + ")}</p>) : <p className="text-xs text-ink-400">Checking stock…</p>}
                    </div>
                    <div className="flex items-center gap-1" role="group" aria-label={`Quantity of ${l.med.name}`}>
                      <Button variant="outline" size="sm" aria-label="Decrease" onClick={() => setQty(l.med.id, l.qty - 1)} disabled={l.qty <= 1}><Minus className="h-3.5 w-3.5" /></Button>
                      <Input aria-label="Quantity" className="h-8 w-16 text-center" type="number" min={1} value={l.qty} onChange={(e) => setQty(l.med.id, Number(e.target.value))} />
                      <Button variant="outline" size="sm" aria-label="Increase" onClick={() => setQty(l.med.id, l.qty + 1)}><Plus className="h-3.5 w-3.5" /></Button>
                    </div>
                    <span className="tabular w-24 text-right text-sm font-medium">{money(lineTotal(i), cur)}</span>
                    <button aria-label={`Remove ${l.med.name}`} className="text-ink-400 hover:text-red-600" onClick={() => setCart(cart.filter((x) => x.med.id !== l.med.id))}><Trash2 className="h-4 w-4" /></button>
                  </li>
                );
              })}
            </ul>
          )}
        </CardBody>
      </Card>
      <Card className="h-fit lg:sticky lg:top-20">
        <CardHeader title="Payment" />
        <CardBody className="space-y-4">
          <Field label="Discount" hint="Amount off the whole sale">{(p) => <Input {...p} type="number" min={0} step="0.01" value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="0.00" />}</Field>
          <Field label="Payment method">{(p) => <Select {...p} value={payment} onChange={(e) => setPayment(e.target.value)}><option value="cash">Cash</option><option value="mobile_banking">Mobile banking (bKash / Nagad)</option><option value="card">Card</option><option value="other">Other</option></Select>}</Field>
          <Field label="Customer (optional)">{(p) => <Input {...p} value={customer} onChange={(e) => setCustomer(e.target.value)} />}</Field>
          <dl className="space-y-1 border-t border-ink-200 pt-3 text-sm">
            <div className="flex justify-between"><dt className="text-ink-600">Subtotal</dt><dd className="tabular">{money(subtotal, cur)}</dd></div>
            <div className="flex justify-between"><dt className="text-ink-600">Discount</dt><dd className="tabular">−{money(disc, cur)}</dd></div>
            <div className="flex justify-between pt-1 text-lg font-semibold"><dt>Total</dt><dd className="tabular">{money(subtotal - disc, cur)}</dd></div>
          </dl>
          {num(discount) > subtotal && subtotal > 0 && <Alert tone="warning">Discount cannot exceed the subtotal.</Alert>}
          <Button size="lg" className="w-full" loading={sell.isPending} disabled={!branch || !cart.length || short || loading || num(discount) > subtotal}
            onClick={() => sell.mutate({ branch_id: branch, items: cart.map((l) => ({ medicine_id: l.med.id, quantity: l.qty })), discount_amount: discount || "0", payment_method: payment, customer_name: customer || null })}>Complete sale</Button>
          <p className="text-center text-xs text-ink-500">The server re-checks stock when you complete the sale.</p>
        </CardBody>
      </Card>
      {receipt.value && <Receipt sale={receipt.value} onClose={receipt.close} />}
    </div>
  );
}

function SaleDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const cur = useCurrency();
  const { isManager } = useAuth();
  const q = useGet<Sale>(`/sales/${id}`);
  const [mode, setMode] = useState<"" | "return" | "cancel">("");
  const [qty, setQty] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const done = () => { setMode(""); setQty({}); setReason(""); };
  const ret = useAction((b: object) => api.post(`/sales/${id}/return`, b), { invalidate: INV, success: "Return processed, stock restored", onSuccess: done });
  const cancel = useAction((b: object) => api.post(`/sales/${id}/cancel`, b), { invalidate: INV, success: "Sale cancelled, stock restored", onSuccess: done });
  const s = q.data;
  const lines = s ? s.items.filter((i) => Number(qty[i.id]) > 0).map((i) => ({ sale_item_id: i.id, quantity: Number(qty[i.id]) })) : [];
  return (
    <Modal open onClose={onClose} wide title={s ? s.sale_number : "Sale"} description={s ? `${s.branch_name} · ${dateTime(s.sold_at)}` : undefined}>
      {!s ? <LoadingBlock rows={3} /> : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 text-sm"><StatusBadge status={s.status} /><span className="text-ink-500">{titleCase(s.payment_method)}{s.customer_name ? ` · ${s.customer_name}` : ""}</span></div>
          <DataTable caption="Sale items" rows={s.items} rowKey={(i) => i.id} columns={[
            { header: "Medicine", cell: (i) => <div><p>{i.medicine_name}</p><p className="text-xs text-ink-500">Batch {i.batch_number}</p></div> }, { header: "Qty", align: "right", cell: (i) => i.quantity },
            { header: "Returned", align: "right", cell: (i) => i.returned_quantity }, { header: "Line total", align: "right", cell: (i) => money(i.line_total, cur) },
            ...(mode === "return" ? [{ header: "Return qty", align: "right" as const, cell: (i: Sale["items"][number]) => <Input aria-label={`Return quantity for ${i.medicine_name}`} className="ml-auto h-8 w-20" type="number" min={0} max={i.quantity - i.returned_quantity} disabled={i.quantity === i.returned_quantity} value={qty[i.id] ?? ""} onChange={(e) => setQty({ ...qty, [i.id]: e.target.value })} /> }] : [])]} />
          <dl className="grid gap-2 rounded-lg bg-ink-50 p-3 text-sm sm:grid-cols-4"><div><dt className="text-ink-500">Subtotal</dt><dd className="tabular font-medium">{money(s.subtotal, cur)}</dd></div><div><dt className="text-ink-500">Discount</dt><dd className="tabular font-medium">{money(s.discount_amount, cur)}</dd></div><div><dt className="text-ink-500">Refunded</dt><dd className="tabular font-medium">{money(s.refunded_amount, cur)}</dd></div><div><dt className="text-ink-500">Net</dt><dd className="tabular font-semibold">{money(s.net_amount, cur)}</dd></div></dl>
          {mode && <Field label={mode === "cancel" ? "Reason for cancelling" : "Reason (optional)"} required={mode === "cancel"}>{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>}
          {isManager && (s.status === "completed" || s.status === "partially_returned") && (
            <div className="flex flex-wrap justify-end gap-2">
              {!mode && <><Button variant="outline" onClick={() => setMode("return")}>Return items</Button>{s.status === "completed" && <Button variant="outline" onClick={() => setMode("cancel")}>Cancel sale</Button>}</>}
              {mode === "return" && <><Button variant="ghost" onClick={done}>Back</Button><Button loading={ret.isPending} disabled={!lines.length} onClick={() => ret.mutate({ items: lines, reason: reason || null })}>Process return</Button></>}
              {mode === "cancel" && <><Button variant="ghost" onClick={done}>Back</Button><Button variant="danger" loading={cancel.isPending} disabled={reason.trim().length < 3} onClick={() => cancel.mutate({ reason: reason.trim() })}>Cancel sale</Button></>}
            </div>)}
        </div>
      )}
    </Modal>
  );
}

function History() {
  const cur = useCurrency();
  const { branchId } = useAuth();
  const [f, setF] = useState({ status: "", payment_method: "", date_from: "", date_to: "" }); const [page, setPage] = useState(1);
  const q = useGet<Page<Sale>>("/sales", { branch_id: branchId, ...f, page, page_size: 20 });
  const detail = useDialog<string>();
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLSelectElement | HTMLInputElement>) => { setF({ ...f, [k]: e.target.value }); setPage(1); };
  return (
    <Card>
      <Toolbar>
        <Select aria-label="Status" className="w-40" value={f.status} onChange={set("status")}><option value="">Any status</option>{["completed", "partially_returned", "returned", "cancelled"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <Select aria-label="Payment method" className="w-44" value={f.payment_method} onChange={set("payment_method")}><option value="">Any payment</option>{["cash", "mobile_banking", "card", "other"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</Select>
        <label className="flex items-center gap-2 text-sm text-ink-600">From <Input type="date" className="w-40" value={f.date_from} onChange={set("date_from")} /></label>
        <label className="flex items-center gap-2 text-sm text-ink-600">To <Input type="date" className="w-40" value={f.date_to} onChange={set("date_to")} /></label>
      </Toolbar>
      <DataTable caption="Sales history" rows={q.data?.items} rowKey={(s) => s.id} loading={q.isLoading} error={q.error?.message} onRetry={() => q.refetch()} page={page} pageSize={20} total={q.data?.total} onPage={setPage} onRowClick={(s) => detail.open(s.id)}
        empty={{ title: "No sales found", description: "Sales recorded in the POS appear here." }}
        columns={[{ header: "Sale", cell: (s) => <div><p className="font-medium">{s.sale_number}</p><p className="text-xs text-ink-500">{dateTime(s.sold_at)}</p></div> }, { header: "Branch", cell: (s) => s.branch_name },
          { header: "Items", align: "right", cell: (s) => s.items.reduce((n, i) => n + i.quantity, 0) }, { header: "Payment", cell: (s) => <Badge>{titleCase(s.payment_method)}</Badge> },
          { header: "Status", cell: (s) => <StatusBadge status={s.status} /> }, { header: "Net amount", align: "right", cell: (s) => money(s.net_amount, cur) }]} />
      {detail.value && <SaleDetail id={detail.value} onClose={detail.close} />}
    </Card>
  );
}

export default function SalesPage() {
  return (
    <>
      <PageHeader title="Sales / POS" description="Record sales with automatic first-expiry-first-out batch selection. Returns and cancellations restore stock." />
      <Tabs tabs={[{ id: "pos", label: "New sale", content: <POS /> }, { id: "history", label: "Sales history", content: <History /> }]} />
    </>
  );
}
