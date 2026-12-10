import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, Plus, ShoppingCart, Truck, Warehouse } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { enterpriseApi, erpApi, productsApi } from "@/lib/api";

type OpsTab = "transfers" | "distribution" | "pos" | "prescriptions";

export function LogisticsPharmacyPage({ defaultTab = "pos" }: { defaultTab?: OpsTab }) {
  const [tab, setTab] = useState<OpsTab>(defaultTab);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [posForm, setPosForm] = useState({
    branch_id: "",
    product_id: "",
    quantity: 5,
    payment_method: "CARD",
    prescription_id: "",
  });

  const [rxForm, setRxForm] = useState({
    branch_id: "",
    prescription_number: `RX-${Date.now().toString().slice(-6)}`,
    patient_reference_code: "DEMO-PAT-1001",
    prescriber_name: "Dr. Demo Clinician",
    prescriber_license: "MD-DEMO-4401",
    product_id: "",
    quantity_prescribed: 20,
  });

  const queryClient = useQueryClient();

  const branchesQuery = useQuery({ queryKey: ["enterprise", "branches"], queryFn: enterpriseApi.listBranches });
  const productsQuery = useQuery({ queryKey: ["products", "pos-list"], queryFn: () => productsApi.listProducts({ productType: "FINISHED_MEDICINE", pageSize: 50 }) });
  const transfersQuery = useQuery({ queryKey: ["logistics", "transfers"], queryFn: erpApi.listTransfers, enabled: tab === "transfers" });
  const distQuery = useQuery({ queryKey: ["logistics", "dist"], queryFn: erpApi.listDistributionOrders, enabled: tab === "distribution" });
  const salesQuery = useQuery({ queryKey: ["pos", "sales"], queryFn: erpApi.listSales, enabled: tab === "pos" });
  const rxQuery = useQuery({ queryKey: ["rx", "list"], queryFn: erpApi.listPrescriptions });

  const checkoutMutation = useMutation({
    mutationFn: erpApi.checkoutPosSale,
    onSuccess: (res) => {
      setFeedback(`Invoice ${String(res.invoice_number)} completed ($${String(res.total_amount)}) with atomic FEFO stock deduction.`);
      void queryClient.invalidateQueries({ queryKey: ["pos", "sales"] });
      void queryClient.invalidateQueries({ queryKey: ["inventory", "balances"] });
    },
    onError: (e: Error) => setFeedback(`Checkout blocked: ${e.message}`),
  });

  const registerRxMutation = useMutation({
    mutationFn: erpApi.registerPrescription,
    onSuccess: () => {
      setFeedback("Prescription registered in PENDING_REVIEW awaiting pharmacist sign-off.");
      setRxForm((p) => ({ ...p, prescription_number: `RX-${Date.now().toString().slice(-6)}` }));
      void queryClient.invalidateQueries({ queryKey: ["rx", "list"] });
    },
    onError: (e: Error) => setFeedback(e.message),
  });

  const reviewRxMutation = useMutation({
    mutationFn: ({ id, approved }: { id: string; approved: boolean }) =>
      erpApi.reviewPrescription(id, { approved, review_notes: approved ? "Verified by licensed pharmacist." : "Rejected during review." }),
    onSuccess: () => {
      setFeedback("Prescription review recorded.");
      void queryClient.invalidateQueries({ queryKey: ["rx", "list"] });
    },
    onError: (e: Error) => setFeedback(e.message),
  });

  const pharmacyBranches = (branchesQuery.data ?? []).filter((b) => b.branch_type === "PHARMACY");
  const approvedRxList = (rxQuery.data ?? []).filter((r) => r.status === "APPROVED");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          Logistics, Distribution, Pharmacy POS &amp; Prescriptions
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          FEFO inter-warehouse transfers, tracked branch shipments, pharmacist-controlled dispensing, and retail POS checkout.
        </p>
      </div>

      {feedback && (
        <div className="rounded-lg border border-teal-500/30 bg-teal-500/10 px-4 py-2 text-xs text-teal-200">
          {feedback}
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        <Button size="sm" variant={tab === "pos" ? "primary" : "secondary"} onClick={() => setTab("pos")}>
          <ShoppingCart className="h-3.5 w-3.5" /> Pharmacy POS Terminal
        </Button>
        <Button size="sm" variant={tab === "prescriptions" ? "primary" : "secondary"} onClick={() => setTab("prescriptions")}>
          <FileText className="h-3.5 w-3.5" /> Prescriptions
        </Button>
        <Button size="sm" variant={tab === "transfers" ? "primary" : "secondary"} onClick={() => setTab("transfers")}>
          <Warehouse className="h-3.5 w-3.5" /> Warehouse Transfers
        </Button>
        <Button size="sm" variant={tab === "distribution" ? "primary" : "secondary"} onClick={() => setTab("distribution")}>
          <Truck className="h-3.5 w-3.5" /> Distribution &amp; POD
        </Button>
      </div>

      {tab === "pos" && (
        <div className="space-y-6">
          <Card className="border-teal-500/30">
            <CardHeader>
              <CardTitle>Live Pharmacy POS Checkout (Workflow D)</CardTitle>
              <CardDescription>Automatically enforces FEFO allocation and blocks Rx/Controlled medicines without an approved prescription.</CardDescription>
            </CardHeader>
            <CardContent>
              <form
                className="grid gap-3 sm:grid-cols-5"
                onSubmit={(e) => {
                  e.preventDefault();
                  checkoutMutation.mutate({
                    branch_id: posForm.branch_id,
                    invoice_number: `INV-${Date.now().toString().slice(-6)}`,
                    prescription_id: posForm.prescription_id || null,
                    payment_method: posForm.payment_method,
                    items: [{ product_id: posForm.product_id, quantity: Number(posForm.quantity) }],
                  });
                }}
              >
                <select value={posForm.branch_id} onChange={(e) => setPosForm({ ...posForm, branch_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                  <option value="">Pharmacy Branch...</option>
                  {pharmacyBranches.map((b) => <option key={b.id} value={b.id}>{b.code} — {b.name}</option>)}
                </select>
                <select value={posForm.product_id} onChange={(e) => setPosForm({ ...posForm, product_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                  <option value="">Select Medicine...</option>
                  {(productsQuery.data?.items ?? []).map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.brand_name} {p.requires_prescription ? "(Rx)" : ""}</option>)}
                </select>
                <input type="number" min="1" value={posForm.quantity} onChange={(e) => setPosForm({ ...posForm, quantity: Number(e.target.value) })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
                <select value={posForm.prescription_id} onChange={(e) => setPosForm({ ...posForm, prescription_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs">
                  <option value="">No Prescription (OTC)</option>
                  {approvedRxList.map((r) => <option key={String(r.id)} value={String(r.id)}>Rx {String(r.prescription_number)}</option>)}
                </select>
                <Button type="submit" size="sm" disabled={checkoutMutation.isPending}>
                  <ShoppingCart className="h-3.5 w-3.5" /> Complete Sale
                </Button>
              </form>
            </CardContent>
          </Card>

          {salesQuery.isLoading ? <LoadingState label="Loading pharmacy POS invoices..." /> : (
            <Card>
              <CardHeader><CardTitle>Completed POS Invoices</CardTitle></CardHeader>
              <CardContent className="p-0 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                    <tr><th className="px-4 py-3">Invoice #</th><th className="px-4 py-3">Subtotal</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Status</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(salesQuery.data ?? []).map((s) => (
                      <tr key={String(s.id)}>
                        <td className="px-4 py-3 font-mono text-cyan-300">{String(s.invoice_number)}</td>
                        <td className="px-4 py-3 font-mono">${String(s.subtotal_amount)}</td>
                        <td className="px-4 py-3 font-mono text-emerald-300">${String(s.total_amount)}</td>
                        <td className="px-4 py-3"><Badge variant="success">{String(s.status)}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {tab === "prescriptions" && (
        <div className="space-y-6">
          <Card className="border-teal-500/30">
            <CardHeader><CardTitle>Register Prescription for Pharmacist Review</CardTitle></CardHeader>
            <CardContent>
              <form
                className="grid gap-3 sm:grid-cols-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  registerRxMutation.mutate({
                    branch_id: rxForm.branch_id,
                    prescription_number: rxForm.prescription_number,
                    patient_reference_code: rxForm.patient_reference_code,
                    prescriber_name: rxForm.prescriber_name,
                    prescriber_license: rxForm.prescriber_license,
                    items: [{ product_id: rxForm.product_id, quantity_prescribed: Number(rxForm.quantity_prescribed) }],
                  });
                }}
              >
                <select value={rxForm.branch_id} onChange={(e) => setRxForm({ ...rxForm, branch_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                  <option value="">Pharmacy Branch...</option>
                  {pharmacyBranches.map((b) => <option key={b.id} value={b.id}>{b.code} — {b.name}</option>)}
                </select>
                <select value={rxForm.product_id} onChange={(e) => setRxForm({ ...rxForm, product_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                  <option value="">Prescribed Medicine...</option>
                  {(productsQuery.data?.items ?? []).map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.brand_name}</option>)}
                </select>
                <input type="number" min="1" value={rxForm.quantity_prescribed} onChange={(e) => setRxForm({ ...rxForm, quantity_prescribed: Number(e.target.value) })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
                <Button type="submit" size="sm" disabled={registerRxMutation.isPending}><Plus className="h-3.5 w-3.5" /> Register Rx</Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Pharmacist Prescription Queue</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(rxQuery.data ?? []).length === 0 ? <p className="text-slate-400">No prescriptions queued.</p> :
                (rxQuery.data ?? []).map((rx) => (
                  <div key={String(rx.id)} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                    <div><span className="font-mono text-cyan-300">{String(rx.prescription_number)}</span> <span className="ml-2 text-slate-300">{String(rx.prescriber_name)}</span></div>
                    <div className="flex items-center gap-2">
                      <Badge variant={rx.status === "APPROVED" || rx.status === "DISPENSED" ? "success" : "warning"}>{String(rx.status)}</Badge>
                      {rx.status === "PENDING_REVIEW" && (
                        <Button size="sm" onClick={() => reviewRxMutation.mutate({ id: String(rx.id), approved: true })}>
                          <CheckCircle2 className="h-3.5 w-3.5" /> Pharmacist Approve
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "transfers" && (
        transfersQuery.isLoading ? <LoadingState label="Loading warehouse transfers..." /> : (
          <Card>
            <CardHeader><CardTitle>Inter-Warehouse Transfers (Workflow C)</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(transfersQuery.data ?? []).length === 0 ? <p className="text-slate-400">No inter-warehouse transfers yet.</p> :
                (transfersQuery.data ?? []).map((t) => (
                  <div key={String(t.id)} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                    <span className="font-mono text-cyan-300">{String(t.transfer_number)}</span>
                    <Badge variant="accent">{String(t.status)}</Badge>
                  </div>
                ))}
            </CardContent>
          </Card>
        )
      )}

      {tab === "distribution" && (
        distQuery.isLoading ? <LoadingState label="Loading distribution shipments..." /> : (
          <Card>
            <CardHeader><CardTitle>Branch Distribution &amp; Shipments</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(distQuery.data ?? []).length === 0 ? <p className="text-slate-400">No distribution orders yet.</p> :
                (distQuery.data ?? []).map((d) => (
                  <div key={String(d.id)} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                    <span className="font-mono text-cyan-300">{String(d.order_number)}</span>
                    <Badge variant="success">{String(d.status)}</Badge>
                  </div>
                ))}
            </CardContent>
          </Card>
        )
      )}
    </div>
  );
}
