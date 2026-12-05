import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useDialog } from "@/components/common/confirm";
import { PageHeader } from "@/components/common/page";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Modal } from "@/components/ui/modal";
import { Alert } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { AuditLog, Member, Page, Role } from "@/lib/types";

function BranchChecks({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const { branches } = useAuth();
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-ink-700">Branch access</legend>
      <div className="space-y-1.5 rounded-lg border border-ink-200 p-3">
        {branches.map((b) => (
          <label key={b.id} className="flex cursor-pointer items-center gap-2 text-sm">
            <input type="checkbox" className="h-4 w-4 rounded border-ink-300 text-brand-600" checked={value.includes(b.id)} onChange={(e) => onChange(e.target.checked ? [...value, b.id] : value.filter((x) => x !== b.id))} />{b.name}
          </label>
        ))}
        {!branches.length && <p className="text-sm text-ink-500">Create a branch first.</p>}
      </div>
    </fieldset>
  );
}

function MemberForm({ member, onClose }: { member: Member | null; onClose: () => void }) {
  const [f, setF] = useState({ full_name: member?.full_name ?? "", email: member?.email ?? "", password: "", role: (member?.role ?? "staff") as Role, branch_ids: member?.branch_ids ?? [], is_active: member?.is_active ?? true });
  const save = useAction((b: object) => (member ? api.patch(`/organizations/members/${member.member_id}`, b) : api.post("/organizations/members", b)),
    { invalidate: ["/organizations/members", "/audit-logs"], success: member ? "User updated" : "User created", onSuccess: onClose });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(member ? { role: f.role, is_active: f.is_active, branch_ids: f.branch_ids } : { full_name: f.full_name.trim(), email: f.email.trim(), password: f.password, role: f.role, branch_ids: f.branch_ids });
  };
  const weak = !member && (f.password.length < 10 || !/\d/.test(f.password) || !/[A-Za-z]/.test(f.password));
  return (
    <Modal open onClose={onClose} title={member ? `Edit ${member.full_name}` : "Add team member"} description={member ? member.email : "They can sign in immediately with the password you set. Ask them to keep it private."}
      footer={<><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" form="member-form" loading={save.isPending} disabled={!member && (!f.full_name.trim() || !f.email || weak)}>Save</Button></>}>
      <form id="member-form" onSubmit={submit} className="space-y-4">
        {!member && <>
          <Field label="Full name" required>{(p) => <Input {...p} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} autoFocus />}</Field>
          <Field label="Email" required>{(p) => <Input {...p} type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />}</Field>
          <Field label="Temporary password" required hint="At least 10 characters with a letter and a digit." error={f.password && weak ? "Does not meet the requirements" : undefined}>{(p) => <Input {...p} type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />}</Field>
        </>}
        <Field label="Role">{(p) => <Select {...p} value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}><option value="manager">Branch manager: manage stock, purchasing, reports</option><option value="staff">Pharmacist / staff: sell and view</option></Select>}</Field>
        <BranchChecks value={f.branch_ids} onChange={(v) => setF({ ...f, branch_ids: v })} />
        {member && <Field label="Account status">{(p) => <Select {...p} value={String(f.is_active)} onChange={(e) => setF({ ...f, is_active: e.target.value === "true" })}><option value="true">Active</option><option value="false">Deactivated (cannot sign in)</option></Select>}</Field>}
        {f.branch_ids.length === 0 && <Alert tone="warning">With no branches selected this person will not see any branch data.</Alert>}
      </form>
    </Modal>
  );
}

export default function UsersPage() {
  const { branchName } = useAuth();
  const q = useGet<Member[]>("/organizations/members");
  const [auditPage, setAuditPage] = useState(1);
  const audit = useGet<Page<AuditLog>>("/audit-logs", { page: auditPage, page_size: 10 });
  const dlg = useDialog<Member | "new">();
  return (
    <>
      <PageHeader title="Users & roles" description="Owners control who can see which branch. Permissions are enforced on the server, not just hidden in the interface."
        actions={<Button onClick={() => dlg.open("new")}><Plus className="h-4 w-4" aria-hidden />Add team member</Button>} />
      <Card>
        <DataTable caption="Team members" rows={q.data} rowKey={(m) => m.member_id} loading={q.isLoading} error={q.error?.message} onRetry={() => q.refetch()}
          columns={[
            { header: "Name", cell: (m) => <div><p className="font-medium">{m.full_name}</p><p className="text-xs text-ink-500">{m.email}</p></div> },
            { header: "Role", cell: (m) => <StatusBadge status={m.role} /> },
            { header: "Branches", cell: (m) => m.role === "owner" ? <span className="text-ink-500">All branches</span> : m.branch_ids.length ? <div className="flex flex-wrap gap-1">{m.branch_ids.map((b) => <Badge key={b}>{branchName(b)}</Badge>)}</div> : <span className="text-ink-400">None</span> },
            { header: "Status", cell: (m) => <Badge tone={m.is_active ? "success" : "neutral"}>{m.is_active ? "Active" : "Deactivated"}</Badge> },
            { header: "", align: "right", cell: (m) => m.role === "owner" ? null : <Button variant="ghost" size="sm" onClick={() => dlg.open(m)}>Edit</Button> },
          ]} />
      </Card>
      <Card className="mt-6">
        <CardHeader title="Audit log" description="Important business operations, newest first." />
        <CardBody className="p-0">
          <DataTable caption="Audit log" rows={audit.data?.items} rowKey={(a) => a.id} loading={audit.isLoading} error={audit.error?.message} page={auditPage} pageSize={10} total={audit.data?.total} onPage={setAuditPage}
            empty={{ title: "No activity recorded yet" }}
            columns={[{ header: "When", cell: (a) => dateTime(a.created_at) }, { header: "Action", cell: (a) => <code className="rounded bg-ink-100 px-1.5 py-0.5 text-xs">{a.action}</code> },
              { header: "Entity", cell: (a) => a.entity_type }, { header: "Details", className: "max-w-xs truncate text-xs text-ink-500", cell: (a) => (a.details ? JSON.stringify(a.details) : "—") }]} />
        </CardBody>
      </Card>
      {dlg.isOpen && <MemberForm member={dlg.value === "new" ? null : (dlg.value as Member)} onClose={dlg.close} />}
    </>
  );
}
