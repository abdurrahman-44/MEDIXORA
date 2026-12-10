import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Boxes, Building2, CheckCircle2, Download, FlaskConical, RefreshCw, TrendingUp } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi, systemApi } from "@/lib/api";

export function SystemOverviewPage() {
  const queryClient = useQueryClient();

  const summaryQuery = useQuery({
    queryKey: ["reports", "executive-summary"],
    queryFn: erpApi.getExecutiveSummary,
  });

  const infoQuery = useQuery({
    queryKey: ["system", "info"],
    queryFn: systemApi.getSystemInfo,
  });

  const notificationsQuery = useQuery({
    queryKey: ["notifications", "list"],
    queryFn: erpApi.listNotifications,
  });

  const scanAlertsMutation = useMutation({
    mutationFn: erpApi.generateAlerts,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["notifications", "list"] }),
  });

  if (summaryQuery.isLoading || infoQuery.isLoading) {
    return <LoadingState label="Aggregating live PostgreSQL enterprise metrics..." />;
  }

  if (summaryQuery.isError) {
    return (
      <ErrorState
        message={(summaryQuery.error as Error).message}
        onRetry={() => void summaryQuery.refetch()}
      />
    );
  }

  const s = summaryQuery.data;
  if (!s) return null;

  const chartData = [
    { name: "Branches", value: s.organization.branches },
    { name: "Warehouses", value: s.organization.warehouses },
    { name: "Products", value: s.catalog_and_supply.products },
    { name: "Suppliers", value: s.catalog_and_supply.verified_suppliers },
    { name: "Released Lots", value: s.manufacturing_and_quality.batches_released },
    { name: "Pending QC", value: s.manufacturing_and_quality.batches_pending_qc },
    { name: "POS Sales", value: s.inventory_and_sales.pos_sales_count },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            Executive Command Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Real-time PostgreSQL operational metrics across all 15 integrated MEDIXORA modules.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => scanAlertsMutation.mutate()}
            disabled={scanAlertsMutation.isPending}
          >
            <Bell className="h-3.5 w-3.5" />
            Scan Alerts
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void summaryQuery.refetch()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
          <a
            href="/api/v1/reports/export/executive-report.pdf"
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-teal-500 px-3 text-xs font-semibold text-navy-950 hover:bg-teal-400"
          >
            <Download className="h-3.5 w-3.5" />
            Executive PDF
          </a>
        </div>
      </div>

      {/* Live KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-2">
            <CardTitle className="text-xs uppercase text-slate-400">Enterprise Footprint</CardTitle>
            <Building2 className="h-4 w-4 text-teal-400" />
          </CardHeader>
          <CardContent className="pt-0">
            <div className="font-mono text-2xl font-bold text-slate-100">
              {s.organization.branches} Sites · {s.organization.warehouses} WH
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {s.organization.employees} active employees
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-2">
            <CardTitle className="text-xs uppercase text-slate-400">On-Hand Inventory</CardTitle>
            <Boxes className="h-4 w-4 text-cyan-400" />
          </CardHeader>
          <CardContent className="pt-0">
            <div className="font-mono text-2xl font-bold text-slate-100">
              {Number(s.inventory_and_sales.total_on_hand_units).toLocaleString()}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {s.catalog_and_supply.products} SKUs · {s.catalog_and_supply.verified_suppliers} verified vendors
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-2">
            <CardTitle className="text-xs uppercase text-slate-400">Quality &amp; Batch Control</CardTitle>
            <FlaskConical className="h-4 w-4 text-teal-400" />
          </CardHeader>
          <CardContent className="pt-0">
            <div className="flex items-center gap-2">
              <span className="font-mono text-2xl font-bold text-slate-100">
                {s.manufacturing_and_quality.batches_released} Released
              </span>
              {s.manufacturing_and_quality.active_recalls > 0 && (
                <Badge variant="danger">{s.manufacturing_and_quality.active_recalls} Recall</Badge>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {s.manufacturing_and_quality.batches_pending_qc} quarantined pending QA
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between border-b-0 pb-2">
            <CardTitle className="text-xs uppercase text-slate-400">Pharmacy POS Revenue</CardTitle>
            <TrendingUp className="h-4 w-4 text-emerald-400" />
          </CardHeader>
          <CardContent className="pt-0">
            <div className="font-mono text-2xl font-bold text-emerald-300">
              ${Number(s.inventory_and_sales.pos_revenue_total).toLocaleString()}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {s.inventory_and_sales.pos_sales_count} completed POS invoices
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Charts + Live Notifications */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Live Operational Volume by Domain</CardTitle>
            <CardDescription>Computed directly from PostgreSQL relational tables.</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0b1222",
                    borderColor: "#1e293b",
                    color: "#f8fafc",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="value" fill="#14b8a6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Operational Alerts</CardTitle>
            <CardDescription>Expiry warnings, QA queue, and recall notices.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 max-h-72 overflow-y-auto">
            {(notificationsQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-slate-400">
                No alerts generated yet. Click <strong>Scan Alerts</strong> to evaluate live batch expiry &amp; QA queues.
              </p>
            ) : (
              (notificationsQuery.data ?? []).slice(0, 8).map((n) => (
                <div
                  key={n.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/70 p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-100">{n.title}</span>
                    <Badge variant={n.severity === "WARNING" ? "warning" : "accent"}>
                      {n.category}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{n.message}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      {/* Active Modules Registry */}
      {infoQuery.data && (
        <Card>
          <CardHeader>
            <CardTitle>Enterprise Platform Modules (15 / 15 Active)</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {infoQuery.data.modules.map((m) => (
              <div
                key={m.code}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 px-3 py-2 text-xs"
              >
                <span className="truncate text-slate-200">{m.name}</span>
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" />
                  Live
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
