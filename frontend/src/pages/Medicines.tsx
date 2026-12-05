import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { ConfirmDialog, useDialog } from "@/components/common/confirm";
import { PageHeader, Toolbar } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { DataTable } from "@/components/ui/table";
import { useAuth } from "@/lib/auth";
import { useAction, useGet } from "@/lib/hooks";
import { api } from "@/lib/api";
import type { Medicine, Page } from "@/lib/types";

const FORMS = ["Tablet", "Capsule", "Syrup", "Suspension", "Injection", "Cream", "Ointment", "Drops", "Inhaler", "Powder", "Solution", "Device", "Other"];
const blank = { name: "", generic_name: "", brand: "", manufacturer: "", strength: "", dosage_form: "Tablet", category: "", barcode: "", unit: "strip", min_stock_threshold: "0", description: "", is_active: true };
type FormState = typeof blank;

function MedicineForm({ med, onClose }: { med: Medicine | null; onClose: () => void }) {
  const [f, setF] = useState<FormState>(med ? { ...blank, ...Object.fromEntries(Object.entries(med).map(([k, v]) => [k, v ?? ""])), min_stock_threshold: String(med.min_stock_threshold) } as FormState : blank);
  const cats = useGet<string[]>("/medicines/categories");
  const save = useAction(
    (b: Record<string, unknown>) => (med ? api.patch(`/medicines/${med.id}`, b) : api.post("/medicines", b)),
    { invalidate: ["/medicines", "/analytics/dashboard"], success: med ? "Medicine updated" : "Medicine added", onSuccess: onClose },
  );
  const set = (k: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body: Record<string, unknown> = { ...f, min_stock_threshold: Number(f.min_stock_threshold || 0) };
    ["generic_name", "brand", "manufacturer", "strength", "category", "barcode", "description"].forEach((k) => { if (body[k] === "") body[k] = null; });
    save.mutate(body);
  };
  return (
    <Modal open onClose={onClose} title={med ? "Edit medicine" : "Add medicine"} description="Catalog details only. Stock is tracked per branch and batch under Inventory." wide
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="med-form" loading={save.isPending} disabled={!f.name.trim()}>Save</Button></>}>
      <form id="med-form" onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Medicine name" required className="sm:col-span-2">{(p) => <Input {...p} value={f.name} onChange={set("name")} placeholder="e.g. Napa 500" autoFocus />}</Field>
        <Field label="Generic name">{(p) => <Input {...p} value={f.generic_name} onChange={set("generic_name")} placeholder="Paracetamol" />}</Field>
        <Field label="Brand">{(p) => <Input {...p} value={f.brand} onChange={set("brand")} />}</Field>
        <Field label="Manufacturer">{(p) => <Input {...p} value={f.manufacturer} onChange={set("manufacturer")} />}</Field>
        <Field label="Strength">{(p) => <Input {...p} value={f.strength} onChange={set("strength")} placeholder="500 mg" />}</Field>
        <Field label="Dosage form">{(p) => <Select {...p} value={f.dosage_form} onChange={set("dosage_form")}>{FORMS.map((x) => <option key={x}>{x}</option>)}</Select>}</Field>
        <Field label="Category">{(p) => <><Input {...p} list="cat-list" value={f.category} onChange={set("category")} placeholder="Analgesic" /><datalist id="cat-list">{cats.data?.map((c) => <option key={c} value={c} />)}</datalist></>}</Field>
        <Field label="Barcode">{(p) => <Input {...p} value={f.barcode} onChange={set("barcode")} />}</Field>
        <Field label="Unit of measure" required>{(p) => <Input {...p} value={f.unit} onChange={set("unit")} placeholder="strip, bottle, box…" />}</Field>
        <Field label="Minimum stock threshold" hint="Per branch. Below this the item counts as low stock.">{(p) => <Input {...p} type="number" min={0} value={f.min_stock_threshold} onChange={set("min_stock_threshold")} />}</Field>
        <Field label="Status">{(p) => <Select {...p} value={String(f.is_active)} onChange={(e) => setF({ ...f, is_active: e.target.value === "true" })}><option value="true">Active</option><option value="false">Inactive</option></Select>}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} value={f.description} onChange={set("description")} />}</Field>
      </form>
    </Modal>
  );
}

export default function MedicinesPage() {
  const { isManager } = useAuth();
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [active, setActive] = useState("true");
  const [page, setPage] = useState(1);
  const editor = useDialog<Medicine | "new">();
  const del = useDialog<Medicine>();
  useEffect(() => { const t = setTimeout(() => { setSearch(q); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const cats = useGet<string[]>("/medicines/categories");
  const list = useGet<Page<Medicine>>("/medicines", { q: search, category, is_active: active === "" ? undefined : active === "true", page, page_size: 20 });
  const remove = useAction((id: string) => api.del(`/medicines/${id}`), { invalidate: ["/medicines"], success: "Medicine deleted", onSuccess: del.close });
  const toggle = useAction((m: Medicine) => api.patch(`/medicines/${m.id}`, { is_active: !m.is_active }), { invalidate: ["/medicines"], success: "Status updated" });
  return (
    <>
      <PageHeader title="Medicines" description="Your product catalog. Quantities live in Inventory, per branch and batch."
        actions={isManager && <Button onClick={() => editor.open("new")}><Plus className="h-4 w-4" aria-hidden />Add medicine</Button>} />
      <Card>
        <Toolbar>
          <div className="relative min-w-56 flex-1 sm:max-w-sm"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-400" aria-hidden />
            <Input aria-label="Search medicines" className="pl-9" placeholder="Search name, generic, brand, barcode…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <Select aria-label="Category" className="w-44" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}><option value="">All categories</option>{cats.data?.map((c) => <option key={c}>{c}</option>)}</Select>
          <Select aria-label="Status" className="w-36" value={active} onChange={(e) => { setActive(e.target.value); setPage(1); }}><option value="true">Active</option><option value="false">Inactive</option><option value="">All</option></Select>
        </Toolbar>
        <DataTable caption="Medicines" rows={list.data?.items} rowKey={(m) => m.id} loading={list.isLoading} error={list.error?.message} onRetry={() => list.refetch()}
          page={page} pageSize={20} total={list.data?.total} onPage={setPage}
          empty={{ title: search || category ? "No medicines match your filters" : "No medicines yet", description: isManager ? "Add your first medicine to start tracking stock." : undefined, action: isManager && !search ? <Button onClick={() => editor.open("new")}>Add medicine</Button> : undefined }}
          columns={[
            { header: "Medicine", cell: (m) => <div><p className="font-medium text-ink-900">{m.name}</p><p className="text-xs text-ink-500">{[m.generic_name, m.strength].filter(Boolean).join(" · ")}</p></div> },
            { header: "Form", cell: (m) => m.dosage_form ?? "—" },
            { header: "Category", cell: (m) => m.category ?? "—" },
            { header: "Manufacturer", cell: (m) => m.manufacturer ?? "—" },
            { header: "Min stock", align: "right", cell: (m) => `${m.min_stock_threshold} ${m.unit}` },
            { header: "Status", cell: (m) => <Badge tone={m.is_active ? "success" : "neutral"}>{m.is_active ? "Active" : "Inactive"}</Badge> },
            ...(isManager ? [{ header: "", align: "right" as const, cell: (m: Medicine) => (
              <div className="flex justify-end gap-1">
                <Button variant="ghost" size="sm" aria-label={`Edit ${m.name}`} onClick={() => editor.open(m)}><Pencil className="h-4 w-4" /></Button>
                <Button variant="ghost" size="sm" onClick={() => toggle.mutate(m)}>{m.is_active ? "Deactivate" : "Activate"}</Button>
                <Button variant="ghost" size="sm" aria-label={`Delete ${m.name}`} onClick={() => del.open(m)}><Trash2 className="h-4 w-4 text-red-600" /></Button>
              </div>) }] : []),
          ]} />
      </Card>
      {editor.isOpen && <MedicineForm med={editor.value === "new" ? null : (editor.value as Medicine)} onClose={editor.close} />}
      <ConfirmDialog open={del.isOpen} onClose={del.close} danger confirmLabel="Delete" title="Delete medicine?" loading={remove.isPending} onConfirm={() => del.value && remove.mutate(del.value.id)}>
        <p><strong>{del.value?.name}</strong> will be removed from the catalog. Medicines with stock, sales or purchase history cannot be deleted. Deactivate them instead.</p>
      </ConfirmDialog>
    </>
  );
}
