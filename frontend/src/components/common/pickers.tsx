import { Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Input, Select } from "@/components/ui/form";
import { useAuth } from "@/lib/auth";
import { useGet } from "@/lib/hooks";
import type { Medicine, Page, Supplier } from "@/lib/types";

export function BranchSelect({ value, onChange, includeAll, id, className, required, label }: {
  value: string; onChange: (v: string) => void; includeAll?: boolean; id?: string; className?: string; required?: boolean; label?: string;
}) {
  const { branches } = useAuth();
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={className} required={required} aria-label={id ? undefined : (label ?? "Branch")}>
      {includeAll ? <option value="">All branches</option> : <option value="" disabled>Select branch…</option>}
      {branches.filter((b) => b.is_active || b.id === value).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
    </Select>
  );
}

export function SupplierSelect({ value, onChange, id, allowNone }: { value: string; onChange: (v: string) => void; id?: string; allowNone?: boolean }) {
  const q = useGet<Page<Supplier>>("/suppliers", { page_size: 100, is_active: true });
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{allowNone ? "No supplier" : "Select supplier…"}</option>
      {q.data?.items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
    </Select>
  );
}

/** Type-ahead medicine search backed by the API (never loads the whole catalog). */
export function MedicinePicker({ value, onChange, id, activeOnly = true }: { value: Medicine | null; onChange: (m: Medicine | null) => void; id?: string; activeOnly?: boolean }) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { const t = setTimeout(() => setDebounced(q), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const res = useGet<Page<Medicine>>("/medicines", { q: debounced, page_size: 8, is_active: activeOnly ? true : undefined }, { enabled: open });

  if (value) {
    return (
      <div className="flex h-9 items-center justify-between rounded-lg border border-ink-300 bg-ink-50 px-3 text-sm">
        <span className="truncate"><span className="font-medium">{value.name}</span>{value.strength && <span className="text-ink-500"> · {value.strength}</span>}</span>
        <button type="button" aria-label="Clear medicine" className="ml-2 text-ink-400 hover:text-ink-700" onClick={() => { onChange(null); setQ(""); }}><X className="h-4 w-4" /></button>
      </div>
    );
  }
  return (
    <div ref={box} className="relative">
      <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-400" aria-hidden />
      <Input id={id} className="pl-9" placeholder="Search medicine, generic or barcode…" value={q} autoComplete="off" role="combobox" aria-expanded={open} aria-controls={`${id ?? "med"}-list`}
        onFocus={() => setOpen(true)} onChange={(e) => { setQ(e.target.value); setOpen(true); }} />
      {open && (
        <ul id={`${id ?? "med"}-list`} role="listbox" className="absolute z-30 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-ink-200 bg-white py-1 shadow-lg">
          {res.isLoading && <li className="px-3 py-2 text-sm text-ink-500">Searching…</li>}
          {res.data?.items.length === 0 && <li className="px-3 py-2 text-sm text-ink-500">No medicines found</li>}
          {res.data?.items.map((m) => (
            <li key={m.id} role="option" aria-selected="false">
              <button type="button" className="flex w-full flex-col px-3 py-1.5 text-left text-sm hover:bg-brand-50" onClick={() => { onChange(m); setOpen(false); }}>
                <span className="font-medium text-ink-900">{m.name}{m.strength ? ` · ${m.strength}` : ""}</span>
                <span className="text-xs text-ink-500">{[m.generic_name, m.dosage_form, m.manufacturer].filter(Boolean).join(" · ")}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
