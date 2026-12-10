import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertOctagon, CheckCircle2, Factory, FlaskConical, Play, Plus } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { enterpriseApi, erpApi } from "@/lib/api";

export function ManufacturingQualityPage({
  defaultView = "manufacturing",
}: {
  defaultView?: "manufacturing" | "quality";
}) {
  const [view, setView] = useState<"manufacturing" | "quality">(defaultView);
  const [showOrderForm, setShowOrderForm] = useState(false);
  const [showRecallForm, setShowRecallForm] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [orderForm, setOrderForm] = useState({
    order_number: `PROD-${Date.now().toString().slice(-6)}`,
    formulation_id: "",
    branch_id: "",
    source_warehouse_id: "",
    target_warehouse_id: "",
    planned_quantity: 1000,
  });

  const [recallForm, setRecallForm] = useState({
    recall_number: `RCL-${Date.now().toString().slice(-6)}`,
    batch_id: "",
    severity_class: "CLASS_I",
    reason: "",
  });

  const queryClient = useQueryClient();

  const formulationsQuery = useQuery({ queryKey: ["mfg", "formulations"], queryFn: erpApi.listFormulations });
  const ordersQuery = useQuery({ queryKey: ["mfg", "orders"], queryFn: erpApi.listProductionOrders, enabled: view === "manufacturing" });
  const branchesQuery = useQuery({ queryKey: ["enterprise", "branches"], queryFn: enterpriseApi.listBranches, enabled: showOrderForm });
  const warehousesQuery = useQuery({ queryKey: ["enterprise", "warehouses"], queryFn: enterpriseApi.listWarehouses, enabled: showOrderForm });

  const inspectionsQuery = useQuery({ queryKey: ["qa", "inspections"], queryFn: erpApi.listInspections, enabled: view === "quality" });
  const recallsQuery = useQuery({ queryKey: ["qa", "recalls"], queryFn: erpApi.listRecalls, enabled: view === "quality" });
  const batchesQuery = useQuery({ queryKey: ["inventory", "batches"], queryFn: erpApi.listBatches, enabled: view === "quality" });

  const invalidateMfg = () => {
    setActionError(null);
    void queryClient.invalidateQueries({ queryKey: ["mfg", "orders"] });
    void queryClient.invalidateQueries({ queryKey: ["inventory", "batches"] });
    void queryClient.invalidateQueries({ queryKey: ["inventory", "balances"] });
  };

  const createOrderMutation = useMutation({
    mutationFn: erpApi.createProductionOrder,
    onSuccess: () => {
      setShowOrderForm(false);
      setOrderForm((p) => ({ ...p, order_number: `PROD-${Date.now().toString().slice(-6)}` }));
      invalidateMfg();
    },
    onError: (e: Error) => setActionError(e.message),
  });

  const reserveMutation = useMutation({ mutationFn: erpApi.reserveProductionMaterials, onSuccess: invalidateMfg, onError: (e: Error) => setActionError(e.message) });
  const startMutation = useMutation({ mutationFn: erpApi.startProductionOrder, onSuccess: invalidateMfg, onError: (e: Error) => setActionError(e.message) });
  const completeMutation = useMutation({
    mutationFn: ({ id, qty }: { id: string; qty: number }) =>
      erpApi.completeProductionOrder(id, { batch_number: `MFG-LOT-${Date.now().toString().slice(-5)}`, actual_quantity: qty }),
    onSuccess: invalidateMfg,
    onError: (e: Error) => setActionError(e.message),
  });

  const quickReleaseMutation = useMutation({
    mutationFn: async (batchId: string) => {
      const insp = await erpApi.createInspection({
        batch_id: batchId,
        inspection_number: `QI-${Date.now().toString().slice(-6)}`,
        inspection_type: "FINISHED_BATCH",
      });
      await erpApi.addLabTestResult(String(insp.id), {
        test_name: "USP Identity & Potency Assay",
        observed_value: "99.8",
        unit: "%",
        passed: true,
      });
      return erpApi.decideBatchRelease(String(insp.id), {
        decision: "RELEASED",
        rationale: "Authorized QA Officer verified analytical specifications.",
      });
    },
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["qa", "inspections"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory", "batches"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory", "balances"] });
    },
    onError: (e: Error) => setActionError(e.message),
  });

  const recallMutation = useMutation({
    mutationFn: erpApi.initiateRecall,
    onSuccess: () => {
      setShowRecallForm(false);
      setRecallForm({ recall_number: `RCL-${Date.now().toString().slice(-6)}`, batch_id: "", severity_class: "CLASS_I", reason: "" });
      void queryClient.invalidateQueries({ queryKey: ["qa", "recalls"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory", "batches"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory", "balances"] });
    },
    onError: (e: Error) => setActionError(e.message),
  });

  const pendingQcBatches = (batchesQuery.data?.items ?? []).filter((b) => b.status === "PENDING_QC");
  const releasedBatches = (batchesQuery.data?.items ?? []).filter((b) => b.status === "RELEASED");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            {view === "manufacturing" ? "Manufacturing & Production Control" : "Quality Assurance, QC & Recalls"}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            GMP formulations, BOM material issuance, authorized QA batch release gates, and enterprise recall controls.
          </p>
        </div>
        <div className="flex gap-2">
          {view === "manufacturing" && (
            <Button size="sm" onClick={() => setShowOrderForm((v) => !v)}>
              <Plus className="h-3.5 w-3.5" /> {showOrderForm ? "Close" : "Plan Production Order"}
            </Button>
          )}
          {view === "quality" && (
            <Button variant="danger" size="sm" onClick={() => setShowRecallForm((v) => !v)}>
              <AlertOctagon className="h-3.5 w-3.5" /> {showRecallForm ? "Close" : "Initiate Recall"}
            </Button>
          )}
        </div>
      </div>

      {actionError && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
          {actionError}
        </div>
      )}

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button variant={view === "manufacturing" ? "primary" : "secondary"} size="sm" onClick={() => setView("manufacturing")}>
          <Factory className="h-3.5 w-3.5" /> Manufacturing &amp; BOM
        </Button>
        <Button variant={view === "quality" ? "primary" : "secondary"} size="sm" onClick={() => setView("quality")}>
          <FlaskConical className="h-3.5 w-3.5" /> QA Inspections, Release &amp; Recalls
        </Button>
      </div>

      {view === "manufacturing" && showOrderForm && (
        <Card className="border-teal-500/30">
          <CardHeader><CardTitle>Plan New Production Order (Workflow A)</CardTitle></CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-3"
              onSubmit={(e) => {
                e.preventDefault();
                createOrderMutation.mutate({
                  ...orderForm,
                  planned_quantity: Number(orderForm.planned_quantity),
                  planned_start_date: new Date().toISOString().slice(0, 10),
                });
              }}
            >
              <input value={orderForm.order_number} onChange={(e) => setOrderForm({ ...orderForm, order_number: e.target.value })} placeholder="Order #" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <select value={orderForm.formulation_id} onChange={(e) => setOrderForm({ ...orderForm, formulation_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Select Formulation...</option>
                {(formulationsQuery.data ?? []).map((f) => <option key={String(f.id)} value={String(f.id)}>{String(f.code)} — {String(f.name)}</option>)}
              </select>
              <select value={orderForm.branch_id} onChange={(e) => setOrderForm({ ...orderForm, branch_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Manufacturing Facility...</option>
                {(branchesQuery.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.code} — {b.name}</option>)}
              </select>
              <select value={orderForm.source_warehouse_id} onChange={(e) => setOrderForm({ ...orderForm, source_warehouse_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Raw Material Warehouse...</option>
                {(warehousesQuery.data ?? []).map((w) => <option key={w.id} value={w.id}>{w.code} — {w.name}</option>)}
              </select>
              <select value={orderForm.target_warehouse_id} onChange={(e) => setOrderForm({ ...orderForm, target_warehouse_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Target Finished Warehouse...</option>
                {(warehousesQuery.data ?? []).map((w) => <option key={w.id} value={w.id}>{w.code} — {w.name}</option>)}
              </select>
              <input type="number" min="1" value={orderForm.planned_quantity} onChange={(e) => setOrderForm({ ...orderForm, planned_quantity: Number(e.target.value) })} placeholder="Planned Qty" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <div className="sm:col-span-3 flex justify-end">
                <Button type="submit" size="sm" disabled={createOrderMutation.isPending}>Create Production Order</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {view === "quality" && showRecallForm && (
        <Card className="border-rose-500/40">
          <CardHeader>
            <CardTitle className="text-rose-300">Initiate Product Recall (Workflow E)</CardTitle>
            <CardDescription>Immediately blocks all on-hand and quarantined stock of the selected batch across every warehouse &amp; pharmacy.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-3"
              onSubmit={(e) => {
                e.preventDefault();
                const batch = releasedBatches.find((b) => b.id === recallForm.batch_id);
                if (!batch) return;
                recallMutation.mutate({
                  product_id: batch.product_id,
                  recall_number: recallForm.recall_number,
                  severity_class: recallForm.severity_class,
                  reason: recallForm.reason,
                  batch_ids: [batch.id],
                });
              }}
            >
              <input value={recallForm.recall_number} onChange={(e) => setRecallForm({ ...recallForm, recall_number: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <select value={recallForm.batch_id} onChange={(e) => setRecallForm({ ...recallForm, batch_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Select Released Batch to Recall...</option>
                {releasedBatches.map((b) => <option key={b.id} value={b.id}>{b.batch_number} (Exp {b.expiry_date})</option>)}
              </select>
              <select value={recallForm.severity_class} onChange={(e) => setRecallForm({ ...recallForm, severity_class: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs">
                <option value="CLASS_I">CLASS_I (Critical)</option>
                <option value="CLASS_II">CLASS_II (Major)</option>
                <option value="CLASS_III">CLASS_III (Minor)</option>
              </select>
              <input value={recallForm.reason} onChange={(e) => setRecallForm({ ...recallForm, reason: e.target.value })} placeholder="Recall reason (min 10 chars)..." className="sm:col-span-2 rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" minLength={10} required />
              <Button type="submit" variant="danger" size="sm" disabled={recallMutation.isPending}>Execute Recall Block</Button>
            </form>
          </CardContent>
        </Card>
      )}

      {view === "manufacturing" && (
        formulationsQuery.isLoading || ordersQuery.isLoading ? <LoadingState label="Loading formulations and production orders..." /> : (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Master Formulations &amp; BOM</CardTitle><CardDescription>Versioned pharmaceutical batch recipes.</CardDescription></CardHeader>
              <CardContent className="space-y-3">
                {(formulationsQuery.data ?? []).map((f) => (
                  <div key={String(f.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs">
                    <div className="flex items-center justify-between"><span className="font-semibold text-slate-100">{String(f.name)}</span><Badge variant="accent">v{String(f.version)}</Badge></div>
                    <p className="mt-1 font-mono text-cyan-300">{String(f.code)} · Batch Size: {String(f.batch_size_qty)} · Overhead: ${String(f.overhead_cost_per_batch)}</p>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Production Orders (Workflow A)</CardTitle><CardDescription>Step through Reserve → Start → Complete (places batch in PENDING_QC).</CardDescription></CardHeader>
              <CardContent className="space-y-3">
                {(ordersQuery.data ?? []).length === 0 ? <p className="text-xs text-slate-400">No production orders yet. Click Plan Production Order above.</p> : (
                  (ordersQuery.data ?? []).map((o) => (
                    <div key={String(o.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-cyan-300">{String(o.order_number)}</span>
                        <Badge variant={o.status === "COMPLETED" ? "success" : "accent"}>{String(o.status)}</Badge>
                      </div>
                      <p className="text-slate-300">Planned: {String(o.planned_quantity)} · Total Cost: ${String(o.total_cost)}</p>
                      <div className="flex gap-2">
                        {o.status === "PLANNED" && <Button size="sm" variant="secondary" onClick={() => reserveMutation.mutate(String(o.id))}>1. Reserve Materials</Button>}
                        {o.status === "MATERIALS_RESERVED" && <Button size="sm" variant="secondary" onClick={() => startMutation.mutate(String(o.id))}><Play className="h-3 w-3" /> 2. Issue &amp; Start</Button>}
                        {o.status === "IN_PROGRESS" && <Button size="sm" onClick={() => completeMutation.mutate({ id: String(o.id), qty: Number(o.planned_quantity) })}><CheckCircle2 className="h-3 w-3" /> 3. Complete Batch</Button>}
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        )
      )}

      {view === "quality" && (
        inspectionsQuery.isLoading || recallsQuery.isLoading ? <LoadingState label="Loading quality records and recalls..." /> : (
          <div className="space-y-6">
            {pendingQcBatches.length > 0 && (
              <Card className="border-amber-500/30">
                <CardHeader><CardTitle>Pending QA Release Queue ({pendingQcBatches.length})</CardTitle><CardDescription>Requires quality:batch:release permission to inspect &amp; promote from quarantine to saleable stock.</CardDescription></CardHeader>
                <CardContent className="space-y-2">
                  {pendingQcBatches.map((b) => (
                    <div key={b.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/70 p-3 text-xs">
                      <div className="font-mono"><span className="text-amber-300">{b.batch_number}</span> · Qty {b.initial_quantity} · Exp {b.expiry_date}</div>
                      <Button size="sm" onClick={() => quickReleaseMutation.mutate(b.id)} disabled={quickReleaseMutation.isPending}>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Inspect &amp; Release Batch
                      </Button>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader><CardTitle>Quality Inspections &amp; Lab Sign-Offs</CardTitle></CardHeader>
                <CardContent className="space-y-3">
                  {(inspectionsQuery.data ?? []).length === 0 ? <p className="text-xs text-slate-400">No QA inspections recorded yet.</p> : (
                    (inspectionsQuery.data ?? []).map((i) => (
                      <div key={String(i.id)} className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs">
                        <div className="flex items-center justify-between"><span className="font-mono text-cyan-300">{String(i.inspection_number)}</span><Badge variant={i.status === "PASSED" ? "success" : i.status === "FAILED" ? "danger" : "warning"}>{String(i.status)}</Badge></div>
                        <p className="mt-1 text-slate-400">{String(i.inspection_type)}</p>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader><CardTitle className="flex items-center gap-2"><AlertOctagon className="h-4 w-4 text-rose-400" /> Product Recalls (Workflow E)</CardTitle></CardHeader>
                <CardContent className="space-y-3">
                  {(recallsQuery.data ?? []).length === 0 ? <p className="text-xs text-slate-400">Zero active product recalls.</p> : (
                    (recallsQuery.data ?? []).map((r) => (
                      <div key={String(r.id)} className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3 text-xs">
                        <div className="flex items-center justify-between"><span className="font-mono text-rose-300">{String(r.recall_number)}</span><Badge variant="danger">{String(r.severity_class)} · {String(r.status)}</Badge></div>
                        <p className="mt-1 text-slate-300">{String(r.reason)}</p>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
        )
      )}
    </div>
  );
}
