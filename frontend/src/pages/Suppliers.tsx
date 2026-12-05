import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useDialog } from "@/components/common/confirm";
import { MedicinePicker } from "@/components/common/pickers";
import { PageHeader, Toolbar } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { DataTable } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useCurrency } from "@/lib/auth";
import { date, money } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { Medicine, Page, Supplier } from "@/lib/types";

function SupplierForm({ supplier, onClose }: { supplier: Supplier | null; onClose: () => void }) {
  const [f, setF] = useState({ name: supplier?.name ?? "", contact_person: supplier?.contact_person ?? "", phone: supplier?.phone ?? "", email: supplier?.email ?? "", address: supplier?.address ?? "", payment_terms: supplier?.payment_terms ?? "", lead_time_days: String(supplier?.lead_time_days ?? 7), notes: supplier?.notes ?? "", is_active: supplier?.is_active ?? true });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  const save = useAction((b: object) => (supplier ? api.patch(`/suppliers/${supplier.id}`, b) : api.post("/suppliers", b)), { invalidate: ["/suppliers"], success: supplier ? "Supplier updated" : "Supplier added", onSuccess: onClose });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const nul = (s: string) => (s.trim() ? s.trim() : null);
    save.mutate({ name: f.name.trim(), contact_person: nul(f.contact_person), phone: nul(f.phone), email: nul(f.email), address: nul(f.address), payment_terms: nul(f.payment_terms), lead_time_days: Number(f.lead_time_days), notes: nul(f.notes), ...(supplier ? { is_active: f.is_active } : {}) });
  };
  return (
    <Modal open onClose={onClose} title={supplier ? "Edit supplier" : "Add supplier"} wide footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="sup-form" loading={save.isPending} disabled={f.name.trim().length < 2}>Save</Button></>}>
      <form id="sup-form" onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Supplier name" required className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={set("name")} autoFocus />}</Field>
        <Field label="Contact person">{(p) => <Input {...p} value={f.contact_person} onChange={set("contact_person")} />}</Field>
        <Field label="Phone">{(p) => <Input {...p} value={f.phone} onChange={set("phone")} />}</Field>
        <Field label="Email">{(p) => <Input {...p} type="email" value={f.email} onChange={set("email")} />}</Field>
        <Field label="Lead time (days)" hint="Used by the restocking engine." required>{(p) => <Input {...p} type="number" min={0} max={365} value={f.lead_time_days} onChange={set("lead_time_days")} />}</Field>
        <Field label="Payment terms">{(p) => <Input {...p} value={f.payment_terms} onChange={set("payment_terms")} placeholder="Net 30" />}</Field>
        {supplier && <Field label="Status">{(p) => <Select {...p} value={String(f.is_active)} onChange={(e) => setF({ ...f, is_active: e.target.value === "true" })}><option value="true">Active</option><option value="false">Inactive</option></Select>}</Field>}
        <Field label="Address" className="sm:col-span-2">{(p) => <Input {...p} value={f.address} onChange={set("address")} />}</Field>
        <Field label="Notes" className="sm:col-span-2">{(p) => <Textarea {...p} value={f.notes} onChange={set("notes")} />}</Field>
      </form>
    </Modal>
  );
}

function SupplierDetail({ supplier, onClose }: { supplier: Supplier; onClose: () => void }) {
  const cur = useCurrency();
  const catalog = useGet<{ medicine_id: string; medicine_name: string; last_unit_price: string }[]>(`/suppliers/${supplier.id}/medicines`);
  const [histMed, setHistMed] = useState("");
  const hist = useGet<{ medicine_id: string; unit_price: string; recorded_on: string; source: string }[]>(`/suppliers/${supplier.id}/price-history`, { medicine_id: histMed });
  const [med, setMed] = useState<Medicine | null>(null);
  const [price, setPrice] = useState("");
  const save = useAction(() => api.put(`/suppliers/${supplier.id}/medicines`, { medicine_id: med!.id, unit_price: price }), { invalidate: [`/suppliers/${supplier.id}`], success: "Price saved", onSuccess: () => { setMed(null); setPrice(""); } });
  const nameOf = (id: string) => catalog.data?.find((c) => c.medicine_id === id)?.medicine_name ?? id.slice(0, 8);
  return (
    <Modal open onClose={onClose} wide title={supplier.name} description={[supplier.contact_person, supplier.phone, `${supplier.lead_time_days}-day lead time`].filter(Boolean).join(" · ")}>
      <Tabs tabs={[
        { id: "catalog", label: "Medicine catalog", content: (
          <div className="space-y-4">
            <div className="grid items-end gap-3 sm:grid-cols-[1fr_9rem_auto]">
              <Field label="Add / update medicine price">{(p) => <MedicinePicker id={p.id} value={med} onChange={setMed} />}</Field>
              <Field label={`Unit price (${cur})`}>{(p) => <Input {...p} type="number" min={0} step="0.01" value={price} onChange={(e) => setPrice(e.target.value)} />}</Field>
              <Button onClick={() => save.mutate(undefined)} loading={save.isPending} disabled={!med || price === ""}>Save price</Button>
            </div>
            <DataTable caption="Supplier catalog" rows={catalog.data} rowKey={(c) => c.medicine_id} loading={catalog.isLoading} error={catalog.error?.message} empty={{ title: "No medicines on this supplier's catalog yet", description: "Prices are also added automatically when you receive a purchase order." }}
              columns={[{ header: "Medicine", cell: (c) => c.medicine_name }, { header: "Latest price", align: "right", cell: (c) => money(c.last_unit_price, cur) }]} />
          </div>) },
        { id: "history", label: "Price history", content: (
          <div className="space-y-3">
            <Select aria-label="Filter by medicine" className="w-64" value={histMed} onChange={(e) => setHistMed(e.target.value)}><option value="">All medicines</option>{catalog.data?.map((c) => <option key={c.medicine_id} value={c.medicine_id}>{c.medicine_name}</option>)}</Select>
            <DataTable caption="Purchase price history" rows={hist.data} rowKey={(h) => `${h.medicine_id}-${h.recorded_on}-${h.unit_price}-${h.source}`} loading={hist.isLoading} error={hist.error?.message} empty={{ title: "No price history yet" }}
              columns={[{ header: "Date", cell: (h) => date(h.recorded_on) }, { header: "Medicine", cell: (h) => nameOf(h.medicine_id) }, { header: "Unit price", align: "right", cell: (h) => money(h.unit_price, cur) }, { header: "Source", cell: (h) => <Badge>{h.source.replace("_", " ")}</Badge> }]} />
          </div>) },
      ]} />
    </Modal>
  );
}

export default function SuppliersPage() {
  const [q, setQ] = useState(""); const [page, setPage] = useState(1);
  const list = useGet<Page<Supplier>>("/suppliers", { q, page, page_size: 20 });
  const form = useDialog<Supplier | "new">();
  const detail = useDialog<Supplier>();
  return (
    <>
      <PageHeader title="Suppliers" description="Who you buy from, what they supply, and how their prices change." actions={<Button onClick={() => form.open("new")}><Plus className="h-4 w-4" aria-hidden />Add supplier</Button>} />
      <Card>
        <Toolbar><Input aria-label="Search suppliers" className="w-72" placeholder="Search suppliers…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} /></Toolbar>
        <DataTable caption="Suppliers" rows={list.data?.items} rowKey={(s) => s.id} loading={list.isLoading} error={list.error?.message} onRetry={() => list.refetch()} page={page} pageSize={20} total={list.data?.total} onPage={setPage}
          empty={{ title: q ? "No suppliers match" : "No suppliers yet", action: !q ? <Button onClick={() => form.open("new")}>Add supplier</Button> : undefined }}
          columns={[
            { header: "Supplier", cell: (s) => <div><p className="font-medium">{s.name}</p><p className="text-xs text-ink-500">{[s.contact_person, s.phone].filter(Boolean).join(" · ")}</p></div> },
            { header: "Lead time", align: "right", cell: (s) => `${s.lead_time_days} days` }, { header: "Payment terms", cell: (s) => s.payment_terms ?? "—" },
            { header: "Status", cell: (s) => <Badge tone={s.is_active ? "success" : "neutral"}>{s.is_active ? "Active" : "Inactive"}</Badge> },
            { header: "", align: "right", cell: (s) => <div className="flex justify-end gap-1"><Button variant="ghost" size="sm" onClick={() => detail.open(s)}>Catalog & prices</Button><Button variant="ghost" size="sm" onClick={() => form.open(s)}>Edit</Button></div> },
          ]} />
      </Card>
      {form.isOpen && <SupplierForm supplier={form.value === "new" ? null : (form.value as Supplier)} onClose={form.close} />}
      {detail.value && <SupplierDetail supplier={detail.value} onClose={detail.close} />}
    </>
  );
}
