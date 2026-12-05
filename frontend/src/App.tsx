import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { Spinner } from "@/components/ui/states";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import AnalyticsPage from "@/pages/Analytics";
import AssistantPage from "@/pages/Assistant";
import { LoginPage, RegisterPage } from "@/pages/AuthPages";
import BranchesPage from "@/pages/Branches";
import DashboardPage from "@/pages/Dashboard";
import ExpiryPage from "@/pages/Expiry";
import InventoryPage from "@/pages/Inventory";
import MedicinesPage from "@/pages/Medicines";
import NotificationsPage from "@/pages/Notifications";
import OrgSetupPage from "@/pages/OrgSetup";
import PurchaseOrdersPage from "@/pages/PurchaseOrders";
import SalesPage from "@/pages/Sales";
import SettingsPage from "@/pages/Settings";
import SuppliersPage from "@/pages/Suppliers";
import UsersPage from "@/pages/Users";

const FullPageSpinner = () => <div className="grid min-h-screen place-items-center" role="status" aria-label="Loading"><Spinner className="h-8 w-8" /></div>;

function Protected({ children, roles }: { children: JSX.Element; roles?: Role[] }) {
  const { token, loading, hasOrg, role } = useAuth();
  if (!token) return <Navigate to="/login" replace />;
  if (loading) return <FullPageSpinner />;
  if (!hasOrg) return <Navigate to="/setup" replace />;
  if (roles && role && !roles.includes(role)) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  const { token, loading, hasOrg } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={token ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/register" element={token ? <Navigate to="/" replace /> : <RegisterPage />} />
      <Route path="/setup" element={!token ? <Navigate to="/login" replace /> : loading ? <FullPageSpinner /> : hasOrg ? <Navigate to="/" replace /> : <OrgSetupPage />} />
      <Route element={<Protected><AppShell /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="sales" element={<SalesPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="expiry" element={<ExpiryPage />} />
        <Route path="medicines" element={<MedicinesPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="purchase-orders" element={<Protected roles={["owner", "manager"]}><PurchaseOrdersPage /></Protected>} />
        <Route path="suppliers" element={<Protected roles={["owner", "manager"]}><SuppliersPage /></Protected>} />
        <Route path="analytics" element={<Protected roles={["owner", "manager"]}><AnalyticsPage /></Protected>} />
        <Route path="branches" element={<Protected roles={["owner"]}><BranchesPage /></Protected>} />
        <Route path="users" element={<Protected roles={["owner"]}><UsersPage /></Protected>} />
        <Route path="settings" element={<Protected roles={["owner"]}><SettingsPage /></Protected>} />
      </Route>
      <Route path="*" element={<Navigate to={token && hasOrg ? "/" : "/login"} replace />} />
    </Routes>
  );
}
