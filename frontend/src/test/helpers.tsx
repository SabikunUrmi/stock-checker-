import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "@/App";
import { ToastProvider } from "@/components/ui/toast";
import { AuthProvider } from "@/lib/auth";

export function renderApp(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 0 } } });
  return render(
    <QueryClientProvider client={client}><ToastProvider><MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter></ToastProvider></QueryClientProvider>,
  );
}

const BASE = process.env.API_BASE ?? "http://localhost:8000";
export const PASSWORD = "Str0ngPassw0rd!";
let counter = 0;
export const uniqueEmail = (p: string) => `${p}.${Date.now()}.${counter++}@ui-test.example`;

async function call(method: string, path: string, body?: unknown, token?: string) {
  const r = await fetch(`${BASE}/api/v1${path}`, { method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const text = await r.text();
  if (!r.ok) throw new Error(`${method} ${path} -> ${r.status} ${text}`);
  return text ? JSON.parse(text) : null;
}
export const login = async (email: string, password = PASSWORD) => (await call("POST", "/auth/login", { email, password })).access_token as string;
const iso = (d: number) => new Date(Date.now() + d * 864e5).toISOString().slice(0, 10);

/** Create an isolated organization through the real API: owner, two branches, two medicines, stock, a staff user. */
export async function seedOrg() {
  const email = uniqueEmail("owner");
  await call("POST", "/auth/register", { email, full_name: "Olivia Owner", password: PASSWORD });
  const token = await login(email);
  await call("POST", "/organizations", { name: "UI Test Pharmacy" }, token);
  const b1 = await call("POST", "/branches", { name: "Main Branch" }, token);
  const b2 = await call("POST", "/branches", { name: "Second Branch" }, token);
  const napa = await call("POST", "/medicines", { name: "Napa 500", generic_name: "Paracetamol", strength: "500 mg", dosage_form: "Tablet", category: "Analgesic", min_stock_threshold: 10 }, token);
  const seclo = await call("POST", "/medicines", { name: "Seclo 20", generic_name: "Omeprazole", strength: "20 mg", dosage_form: "Capsule", category: "Antacid", min_stock_threshold: 5 }, token);
  const receive = (b: any, m: any, qty: number, batch: string, exp: number, price: string) =>
    call("POST", "/inventory/receive", { branch_id: b.id, medicine_id: m.id, batch_number: batch, expiry_date: iso(exp), purchase_price: "2.00", selling_price: price, quantity: qty }, token);
  await receive(b1, napa, 6, "N-LATE", 300, "3.00");
  await receive(b1, napa, 4, "N-SOON", 20, "2.50");
  await receive(b1, seclo, 50, "S-1", 400, "7.00");
  const staffEmail = uniqueEmail("staff");
  await call("POST", "/organizations/members", { email: staffEmail, full_name: "Sam Staff", password: PASSWORD, role: "staff", branch_ids: [b1.id] }, token);
  return { email, token, staffEmail, b1, b2, napa, seclo };
}
export const api = { call };
