import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider, RequireAuth } from "@/context/AuthContext";
import { AiReportsPage } from "@/pages/AiReportsPage";
import { EnterpriseAdminPage } from "@/pages/EnterpriseAdminPage";
import { FinanceHrPage } from "@/pages/FinanceHrPage";
import { LoginPage } from "@/pages/LoginPage";
import { LogisticsPharmacyPage } from "@/pages/LogisticsPharmacyPage";
import { ManufacturingQualityPage } from "@/pages/ManufacturingQualityPage";
import { ProcurementInventoryPage } from "@/pages/ProcurementInventoryPage";
import { ProductsCatalogPage } from "@/pages/ProductsCatalogPage";
import { SuppliersPage } from "@/pages/SuppliersPage";
import { SystemOverviewPage } from "@/pages/SystemOverviewPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              element={
                <RequireAuth>
                  <AppShell />
                </RequireAuth>
              }
            >
              <Route path="/" element={<SystemOverviewPage />} />
              <Route path="/enterprise" element={<EnterpriseAdminPage defaultTab="company" />} />
              <Route path="/audit" element={<EnterpriseAdminPage defaultTab="audit" />} />
              <Route path="/products" element={<ProductsCatalogPage />} />
              <Route path="/suppliers" element={<SuppliersPage />} />
              <Route path="/procurement" element={<ProcurementInventoryPage defaultView="procurement" />} />
              <Route path="/inventory" element={<ProcurementInventoryPage defaultView="inventory" />} />
              <Route path="/manufacturing" element={<ManufacturingQualityPage defaultView="manufacturing" />} />
              <Route path="/quality" element={<ManufacturingQualityPage defaultView="quality" />} />
              <Route path="/warehouses" element={<LogisticsPharmacyPage defaultTab="transfers" />} />
              <Route path="/distribution" element={<LogisticsPharmacyPage defaultTab="distribution" />} />
              <Route path="/pos" element={<LogisticsPharmacyPage defaultTab="pos" />} />
              <Route path="/prescriptions" element={<LogisticsPharmacyPage defaultTab="prescriptions" />} />
              <Route path="/finance" element={<FinanceHrPage defaultView="finance" />} />
              <Route path="/hr" element={<FinanceHrPage defaultView="hr" />} />
              <Route path="/ai" element={<AiReportsPage mode="ai" />} />
              <Route path="/reports" element={<AiReportsPage mode="reports" />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
