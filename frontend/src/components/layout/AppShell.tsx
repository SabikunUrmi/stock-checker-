import * as Menu from "@radix-ui/react-dropdown-menu";
import { BarChart3, Bell, Building2, CalendarClock, ChevronDown, ClipboardList, LayoutDashboard, LogOut, Menu as MenuIcon, Pill, Settings, ShoppingCart, Sparkles, Store, Truck, Users, Warehouse, X } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { BranchSelect } from "@/components/common/pickers";
import { useAuth } from "@/lib/auth";
import { useGet } from "@/lib/hooks";
import { cn } from "@/lib/utils";

interface Item { to: string; label: string; icon: typeof Pill; roles?: ("owner" | "manager" | "staff")[] }
const NAV: { group: string; items: Item[] }[] = [
  { group: "Overview", items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard }, { to: "/assistant", label: "AI Assistant", icon: Sparkles }] },
  { group: "Operations", items: [
    { to: "/sales", label: "Sales / POS", icon: ShoppingCart },
    { to: "/inventory", label: "Inventory", icon: Warehouse },
    { to: "/expiry", label: "Expiry", icon: CalendarClock },
    { to: "/medicines", label: "Medicines", icon: Pill },
  ] },
  { group: "Purchasing", items: [
    { to: "/purchase-orders", label: "Purchase orders", icon: ClipboardList, roles: ["owner", "manager"] },
    { to: "/suppliers", label: "Suppliers", icon: Truck, roles: ["owner", "manager"] },
  ] },
  { group: "Insights", items: [{ to: "/analytics", label: "Analytics", icon: BarChart3, roles: ["owner", "manager"] }, { to: "/notifications", label: "Notifications", icon: Bell }] },
  { group: "Administration", items: [
    { to: "/branches", label: "Branches", icon: Store, roles: ["owner"] },
    { to: "/users", label: "Users & roles", icon: Users, roles: ["owner"] },
    { to: "/settings", label: "Settings", icon: Settings, roles: ["owner"] },
  ] },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { role, org } = useAuth();
  return (
    <nav aria-label="Main" className="flex h-full flex-col overflow-y-auto bg-ink-900 px-3 py-4 text-ink-300">
      <div className="mb-5 flex items-center gap-2.5 px-2">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-white"><Pill className="h-5 w-5" aria-hidden /></span>
        <div className="leading-tight"><p className="text-sm font-semibold text-white">PharmaStock AI</p><p className="max-w-[10rem] truncate text-xs text-ink-400">{org?.name}</p></div>
      </div>
      {NAV.map((g) => {
        const items = g.items.filter((i) => !i.roles || (role && i.roles.includes(role)));
        if (!items.length) return null;
        return (
          <div key={g.group} className="mb-4">
            <p className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wider text-ink-500">{g.group}</p>
            {items.map((i) => (
              <NavLink key={i.to} to={i.to} end={i.to === "/"} onClick={onNavigate}
                className={({ isActive }) => cn("mb-0.5 flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors", isActive ? "bg-white/10 text-white" : "hover:bg-white/5 hover:text-white")}>
                <i.icon className="h-[18px] w-[18px]" aria-hidden />{i.label}
              </NavLink>
            ))}
          </div>
        );
      })}
    </nav>
  );
}

export function AppShell() {
  const { user, logout, branches, branchId, setBranchId, role } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const loc = useLocation();
  const unread = useGet<{ unread: number }>("/notifications/unread-count", undefined, { refetchInterval: 60_000 });
  return (
    <div className="min-h-screen lg:pl-64">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[200] focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow">Skip to content</a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block"><Sidebar /></aside>
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-ink-900/50" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85vw]"><Sidebar onNavigate={() => setDrawer(false)} />
            <button aria-label="Close menu" className="absolute right-3 top-4 text-ink-300" onClick={() => setDrawer(false)}><X className="h-5 w-5" /></button></div>
        </div>
      )}
      <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-ink-200 bg-white/90 px-4 backdrop-blur">
        <button aria-label="Open menu" className="rounded-md p-1.5 text-ink-600 hover:bg-ink-100 lg:hidden" onClick={() => setDrawer(true)}><MenuIcon className="h-5 w-5" /></button>
        <div className="flex items-center gap-2">
          <Building2 className="hidden h-4 w-4 text-ink-400 sm:block" aria-hidden />
          {branches.length > 1 || role === "owner"
            ? <BranchSelect value={branchId} onChange={setBranchId} includeAll className="w-44" label="Filter data by branch" />
            : <span className="text-sm font-medium text-ink-700">{branches[0]?.name ?? "No branch assigned"}</span>}
        </div>
        <div className="ml-auto flex items-center gap-1">
          <NavLink to="/notifications" aria-label={`Notifications${unread.data?.unread ? `, ${unread.data.unread} unread` : ""}`} className="relative rounded-lg p-2 text-ink-600 hover:bg-ink-100">
            <Bell className="h-5 w-5" />
            {!!unread.data?.unread && <span className="absolute right-1 top-1 grid min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">{unread.data.unread > 99 ? "99+" : unread.data.unread}</span>}
          </NavLink>
          <Menu.Root>
            <Menu.Trigger className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-ink-100" aria-label="Account menu">
              <span className="grid h-7 w-7 place-items-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700">{user?.full_name?.slice(0, 1).toUpperCase()}</span>
              <span className="hidden text-left leading-tight sm:block"><span className="block text-sm font-medium text-ink-800">{user?.full_name}</span><span className="block text-xs capitalize text-ink-500">{role}</span></span>
              <ChevronDown className="h-4 w-4 text-ink-400" aria-hidden />
            </Menu.Trigger>
            <Menu.Portal>
              <Menu.Content align="end" sideOffset={6} className="z-50 min-w-52 rounded-lg border border-ink-200 bg-white p-1 shadow-lg">
                <div className="px-3 py-2 text-xs text-ink-500">{user?.email}</div>
                <Menu.Item onSelect={() => logout()} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm text-ink-800 outline-none data-[highlighted]:bg-ink-100"><LogOut className="h-4 w-4" aria-hidden />Sign out</Menu.Item>
              </Menu.Content>
            </Menu.Portal>
          </Menu.Root>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-7xl px-4 py-6 sm:px-6" key={loc.pathname}><Outlet /></main>
    </div>
  );
}
