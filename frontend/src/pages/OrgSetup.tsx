import { useQueryClient } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Alert } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ZONES = ["Asia/Dhaka", "Asia/Kolkata", "Asia/Karachi", "Asia/Kathmandu", "Asia/Colombo", "Asia/Dubai", "Asia/Singapore", "Europe/London", "America/New_York", "Africa/Nairobi"];
const CURRENCIES = ["BDT", "INR", "PKR", "NPR", "LKR", "AED", "SGD", "GBP", "USD", "KES"];

export default function OrgSetupPage() {
  const qc = useQueryClient();
  const { logout, user } = useAuth();
  const [f, setF] = useState({ name: "", branch: "", currency: "BDT", country: "BD", timezone: "Asia/Dhaka" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api.post("/organizations", { name: f.name.trim(), currency: f.currency, country: f.country, timezone: f.timezone });
      if (f.branch.trim()) await api.post("/branches", { name: f.branch.trim() });
      await qc.invalidateQueries();
    } catch (err) { setError((err as Error).message); setBusy(false); }
  };
  return (
    <div className="grid min-h-screen place-items-center px-4 py-10">
      <Card className="w-full max-w-lg">
        <CardBody className="p-8">
          <div className="mb-6 flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-600"><Building2 className="h-5 w-5" aria-hidden /></span>
            <div><h1 className="text-xl font-semibold">Set up your pharmacy</h1><p className="text-sm text-ink-500">Welcome, {user?.full_name}. This takes a minute.</p></div></div>
          <form onSubmit={submit} className="space-y-4" noValidate>
            {error && <Alert tone="danger">{error}</Alert>}
            <Field label="Business / chain name" required>{(p) => <Input {...p} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Shapla Pharmacy" autoFocus />}</Field>
            <Field label="First branch name" hint="You can add more branches later under Branches.">{(p) => <Input {...p} value={f.branch} onChange={(e) => setF({ ...f, branch: e.target.value })} placeholder="e.g. Dhanmondi" />}</Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Currency">{(p) => <Select {...p} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })}>{CURRENCIES.map((c) => <option key={c}>{c}</option>)}</Select>}</Field>
              <Field label="Time zone" hint="Used for “today” and daily reports.">{(p) => <Select {...p} value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })}>{ZONES.map((z) => <option key={z}>{z}</option>)}</Select>}</Field>
            </div>
            <Button type="submit" size="lg" className="w-full" loading={busy} disabled={f.name.trim().length < 2}>Create organization</Button>
          </form>
          <button onClick={() => logout()} className="mt-4 w-full text-center text-sm text-ink-500 hover:text-ink-800">Sign out</button>
        </CardBody>
      </Card>
    </div>
  );
}
