import { Pencil, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useDialog } from "@/components/common/confirm";
import { PageHeader } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { DataTable } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useAction, useGet } from "@/lib/hooks";
import type { Branch } from "@/lib/types";

function BranchForm({ branch, onClose }: { branch: Branch | null; onClose: () => void }) {
  const [f, setF] = useState({ name: branch?.name ?? "", code: branch?.code ?? "", address: branch?.address ?? "", phone: branch?.phone ?? "", is_active: branch?.is_active ?? true });
  const save = useAction((b: object) => (branch ? api.patch(`/branches/${branch.id}`, b) : api.post("/branches", b)),
    { invalidate: ["/branches", "/analytics"], success: branch ? "Branch updated" : "Branch created", onSuccess: onClose });
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate({ name: f.name.trim(), code: f.code || null, address: f.address || null, phone: f.phone || null, ...(branch ? { is_active: f.is_active } : {}) }); };
  return (
    <Modal open onClose={onClose} title={branch ? "Edit branch" : "Add branch"} footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="branch-form" loading={save.isPending} disabled={f.name.trim().length < 2}>Save</Button></>}>
      <form id="branch-form" onSubmit={submit} className="space-y-4">
        <Field label="Branch name" required>{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus />}</Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Code">{(p) => <Input {...p} value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} placeholder="DHM" />}</Field>
          <Field label="Phone">{(p) => <Input {...p} value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />}</Field>
        </div>
        <Field label="Address">{(p) => <Input {...p} value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />}</Field>
        {branch && <Field label="Status">{(p) => <Select {...p} value={String(f.is_active)} onChange={(e) => setF({ ...f, is_active: e.target.value === "true" })}><option value="true">Active</option><option value="false">Inactive</option></Select>}</Field>}
      </form>
    </Modal>
  );
}

export default function BranchesPage() {
  const q = useGet<Branch[]>("/branches");
  const dlg = useDialog<Branch | "new">();
  return (
    <>
      <PageHeader title="Branches" description="Each branch keeps its own stock, sales and purchase orders."
        actions={<Button onClick={() => dlg.open("new")}><Plus className="h-4 w-4" aria-hidden />Add branch</Button>} />
      <Card>
        <DataTable caption="Branches" rows={q.data} rowKey={(b) => b.id} loading={q.isLoading} error={q.error?.message} onRetry={() => q.refetch()}
          empty={{ title: "No branches yet", action: <Button onClick={() => dlg.open("new")}>Add branch</Button> }}
          columns={[
            { header: "Branch", cell: (b) => <div><p className="font-medium">{b.name}</p>{b.code && <p className="text-xs text-ink-500">{b.code}</p>}</div> },
            { header: "Address", cell: (b) => b.address ?? "—" }, { header: "Phone", cell: (b) => b.phone ?? "—" },
            { header: "Status", cell: (b) => <Badge tone={b.is_active ? "success" : "neutral"}>{b.is_active ? "Active" : "Inactive"}</Badge> },
            { header: "", align: "right", cell: (b) => <Button variant="ghost" size="sm" aria-label={`Edit ${b.name}`} onClick={() => dlg.open(b)}><Pencil className="h-4 w-4" /></Button> },
          ]} />
      </Card>
      {dlg.isOpen && <BranchForm branch={dlg.value === "new" ? null : (dlg.value as Branch)} onClose={dlg.close} />}
    </>
  );
}
