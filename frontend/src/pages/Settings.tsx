import { useState, type FormEvent } from "react";
import { PageHeader } from "@/components/common/page";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useAction } from "@/lib/hooks";
import type { Org } from "@/lib/types";

const FIELDS: { key: keyof Org; label: string; hint: string; min: number; max: number }[] = [
  { key: "expiry_warning_days", label: "Expiry warning period (days)", hint: "Batches expiring within this period are flagged as near expiry.", min: 1, max: 730 },
  { key: "slow_moving_days", label: "Slow-moving threshold (days)", hint: "Stock with no sale for this long is reported as slow-moving.", min: 1, max: 730 },
  { key: "restock_lookback_days", label: "Sales history window (days)", hint: "How far back average daily demand is measured.", min: 7, max: 365 },
  { key: "restock_cover_days", label: "Order cover (days)", hint: "How many days of demand a reorder should cover above the reorder point.", min: 1, max: 180 },
  { key: "safety_stock_days", label: "Safety stock (days)", hint: "Extra days of demand kept as a buffer.", min: 0, max: 90 },
  { key: "default_lead_time_days", label: "Default supplier lead time (days)", hint: "Used when a medicine has no supplier lead time on record.", min: 0, max: 180 },
];

export default function SettingsPage() {
  const { org } = useAuth();
  const [f, setF] = useState<Record<string, string>>(() => ({ name: org?.name ?? "", ...Object.fromEntries(FIELDS.map((x) => [x.key, String(org?.[x.key] ?? "")])) }));
  const save = useAction((b: object) => api.patch("/organizations/current", b), { invalidate: ["/organizations/current", "/expiry", "/analytics", "/restocking"], success: "Settings saved" });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ name: f.name.trim(), ...Object.fromEntries(FIELDS.map((x) => [x.key, Number(f[x.key])])) });
  };
  return (
    <>
      <PageHeader title="Settings" description="Rules that drive expiry alerts, slow-moving reports and restocking suggestions." />
      <form onSubmit={submit} className="space-y-6">
        <Card><CardHeader title="Organization" />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            <Field label="Business name">{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
            <div className="text-sm text-ink-600"><p className="mb-1 font-medium text-ink-700">Regional settings</p><p>{org?.currency} · {org?.country} · {org?.timezone}</p><p className="mt-1 text-xs text-ink-500">Set when the organization was created.</p></div>
          </CardBody></Card>
        <Card><CardHeader title="Inventory rules" description="Every restocking recommendation shows the calculation that uses these values." />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            {FIELDS.map((x) => <Field key={x.key} label={x.label} hint={x.hint}>{(p) => <Input {...p} type="number" min={x.min} max={x.max} value={f[x.key]} onChange={(e) => setF({ ...f, [x.key]: e.target.value })} />}</Field>)}
          </CardBody></Card>
        <div className="flex justify-end"><Button type="submit" loading={save.isPending}>Save settings</Button></div>
      </form>
    </>
  );
}
