import { Pill, ShieldCheck, Sparkles, Warehouse } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";
import { Alert } from "@/components/ui/states";
import { useAuth } from "@/lib/auth";

function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-brand-800 to-ink-900 p-10 text-white lg:flex">
        <div className="flex items-center gap-2.5"><span className="grid h-9 w-9 place-items-center rounded-lg bg-white/15"><Pill className="h-5 w-5" aria-hidden /></span><span className="text-lg font-semibold">PharmaStock AI</span></div>
        <div>
          <h2 className="max-w-md text-3xl font-semibold leading-tight">Never run out of what sells. Never lose money on what expires.</h2>
          <ul className="mt-8 space-y-4 text-brand-100">
            {[[Warehouse, "Batch-level stock and expiry tracking across every branch"], [Sparkles, "An AI assistant that answers from your real pharmacy data"], [ShieldCheck, "Strict tenant isolation, audit logs and role-based access"]].map(([I, t], i) => {
              const Icon = I as typeof Pill;
              return <li key={i} className="flex items-start gap-3"><Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden /><span>{t as string}</span></li>;
            })}
          </ul>
        </div>
        <p className="text-xs text-brand-200">Inventory and operations software. Not a medical device and not a source of medical advice.</p>
      </aside>
      <main className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2 lg:hidden"><span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-white"><Pill className="h-4 w-4" aria-hidden /></span><span className="font-semibold">PharmaStock AI</span></div>
          <h1 className="text-2xl font-semibold text-ink-900">{title}</h1>
          <p className="mb-6 mt-1 text-sm text-ink-500">{subtitle}</p>
          {children}
          <p className="mt-6 text-center text-sm text-ink-500">{footer}</p>
        </div>
      </main>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError("");
    try { await login(email.trim(), password); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to manage your pharmacy." footer={<>New to PharmaStock? <Link to="/register" className="font-medium text-brand-700 hover:underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Email" required>{(p) => <Input {...p} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />}</Field>
        <Field label="Password" required>{(p) => <Input {...p} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />}</Field>
        <Button type="submit" className="w-full" size="lg" loading={busy} disabled={!email || !password}>Sign in</Button>
      </form>
    </AuthLayout>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const pwProblem = form.password && (form.password.length < 10 ? "Use at least 10 characters" : !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password) ? "Include at least one letter and one digit" : "");
  const mismatch = form.confirm && form.confirm !== form.password ? "Passwords do not match" : "";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError("");
    try { await register(form.full_name.trim(), form.email.trim(), form.password); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  return (
    <AuthLayout title="Create your account" subtitle="Then set up your pharmacy organization in the next step." footer={<>Already registered? <Link to="/login" className="font-medium text-brand-700 hover:underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <Alert tone="danger">{error}</Alert>}
        <Field label="Full name" required>{(p) => <Input {...p} autoComplete="name" value={form.full_name} onChange={set("full_name")} autoFocus />}</Field>
        <Field label="Email" required>{(p) => <Input {...p} type="email" autoComplete="email" value={form.email} onChange={set("email")} />}</Field>
        <Field label="Password" required hint="At least 10 characters with a letter and a digit." error={pwProblem || undefined}>{(p) => <Input {...p} type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />}</Field>
        <Field label="Confirm password" required error={mismatch || undefined}>{(p) => <Input {...p} type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />}</Field>
        <Button type="submit" className="w-full" size="lg" loading={busy} disabled={!form.full_name.trim() || !form.email || !form.password || !!pwProblem || form.confirm !== form.password}>Create account</Button>
      </form>
    </AuthLayout>
  );
}
