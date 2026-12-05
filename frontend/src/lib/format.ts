// Money arrives from the API as exact decimal strings; format for display only (never do arithmetic on floats for storage).
export const num = (v: string | number | null | undefined): number => (v == null || v === "" ? 0 : Number(v));

export function money(v: string | number | null | undefined, currency = "BDT"): string {
  if (v == null || v === "") return "—";
  try {
    return new Intl.NumberFormat("en-BD", { style: "currency", currency, maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(num(v));
  } catch {
    return `${currency} ${num(v).toFixed(2)}`;
  }
}

export const compact = (v: string | number, currency = "BDT") =>
  new Intl.NumberFormat("en-BD", { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 }).format(num(v));

export const int = (v: number | string | null | undefined) => new Intl.NumberFormat("en-BD").format(num(v));

export function date(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(v: string | null | undefined): string {
  if (!v) return "—";
  return new Date(v).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export const pct = (v: string | number | null | undefined) => (v == null ? "—" : `${num(v).toFixed(1)}%`);
export const isoToday = () => new Date().toISOString().slice(0, 10);
export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
