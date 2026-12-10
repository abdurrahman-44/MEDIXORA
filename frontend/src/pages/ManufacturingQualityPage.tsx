import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertOctagon, Factory, FlaskConical } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

export function ManufacturingQualityPage({
  defaultView = "manufacturing",
}: {
  defaultView?: "manufacturing" | "quality";
}) {
  const [view, setView] = useState<"manufacturing" | "quality">(defaultView);

  const formulationsQuery = useQuery({
    queryKey: ["mfg", "formulations"],
    queryFn: erpApi.listFormulations,
    enabled: view === "manufacturing",
  });
  const ordersQuery = useQuery({
    queryKey: ["mfg", "orders"],
    queryFn: erpApi.listProductionOrders,
    enabled: view === "manufacturing",
  });
  const inspectionsQuery = useQuery({
    queryKey: ["qa", "inspections"],
    queryFn: erpApi.listInspections,
    enabled: view === "quality",
  });
  const recallsQuery = useQuery({
    queryKey: ["qa", "recalls"],
    queryFn: erpApi.listRecalls,
    enabled: view === "quality",
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          {view === "manufacturing" ? "Manufacturing & Production Control" : "Quality Assurance, QC & Recalls"}
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          GMP formulations, BOM material issuance, authorized QA batch release gates, and enterprise recall controls.
        </p>
      </div>

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button
          variant={view === "manufacturing" ? "primary" : "secondary"}
          size="sm"
          onClick={() => setView("manufacturing")}
        >
          <Factory className="h-3.5 w-3.5" />
          Manufacturing &amp; BOM
        </Button>
        <Button
          variant={view === "quality" ? "primary" : "secondary"}
          size="sm"
          onClick={() => setView("quality")}
        >
          <FlaskConical className="h-3.5 w-3.5" />
          QA Inspections &amp; Recalls
        </Button>
      </div>

      {view === "manufacturing" && (
        formulationsQuery.isLoading || ordersQuery.isLoading ? (
          <LoadingState label="Loading formulations and production orders..." />
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Master Formulations &amp; BOM</CardTitle>
                <CardDescription>Versioned pharmaceutical batch recipes.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {(formulationsQuery.data ?? []).map((f) => (
                  <div key={String(f.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-100">{String(f.name)}</span>
                      <Badge variant="accent">v{String(f.version)}</Badge>
                    </div>
                    <p className="mt-1 font-mono text-cyan-300">
                      {String(f.code)} · Batch Size: {String(f.batch_size_qty)} · Overhead: ${String(f.overhead_cost_per_batch)}
                    </p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Production Orders (Workflow A)</CardTitle>
                <CardDescription>Completed batches enter PENDING_QC quarantine automatically.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {(ordersQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-slate-400">No production orders recorded yet.</p>
                ) : (
                  (ordersQuery.data ?? []).map((o) => (
                    <div key={String(o.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-cyan-300">{String(o.order_number)}</span>
                        <Badge variant={o.status === "COMPLETED" ? "success" : "accent"}>{String(o.status)}</Badge>
                      </div>
                      <p className="mt-1 text-slate-300">
                        Planned: {String(o.planned_quantity)} · Total Cost: ${String(o.total_cost)}
                      </p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        )
      )}

      {view === "quality" && (
        inspectionsQuery.isLoading || recallsQuery.isLoading ? (
          <LoadingState label="Loading quality records and recalls..." />
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Quality Inspections &amp; Lab Sign-Offs</CardTitle>
                <CardDescription>Only authorized QA Release Officers can promote batches to saleable stock.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {(inspectionsQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-slate-400">No QA inspections recorded yet.</p>
                ) : (
                  (inspectionsQuery.data ?? []).map((i) => (
                    <div key={String(i.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-cyan-300">{String(i.inspection_number)}</span>
                        <Badge variant={i.status === "PASSED" ? "success" : i.status === "FAILED" ? "danger" : "warning"}>
                          {String(i.status)}
                        </Badge>
                      </div>
                      <p className="mt-1 text-slate-400">{String(i.inspection_type)}</p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <AlertOctagon className="h-4 w-4 text-rose-400" />
                  Product Recalls (Workflow E)
                </CardTitle>
                <CardDescription>Immediate enterprise inventory blocking and reconciliation.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {(recallsQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-slate-400">Zero active product recalls.</p>
                ) : (
                  (recallsQuery.data ?? []).map((r) => (
                    <div key={String(r.id)} className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-rose-300">{String(r.recall_number)}</span>
                        <Badge variant="danger">{String(r.severity_class)} · {String(r.status)}</Badge>
                      </div>
                      <p className="mt-1 text-slate-300">{String(r.reason)}</p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        )
      )}
    </div>
  );
}
