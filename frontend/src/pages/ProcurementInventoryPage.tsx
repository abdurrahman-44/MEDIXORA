import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, ClipboardCheck, Download, Plus } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { enterpriseApi, erpApi, productsApi, suppliersApi } from "@/lib/api";

export function ProcurementInventoryPage({
  defaultView = "inventory",
}: {
  defaultView?: "inventory" | "procurement";
}) {
  const [view, setView] = useState<"inventory" | "procurement">(defaultView);
  const [showPoForm, setShowPoForm] = useState(false);
  const [poForm, setPoForm] = useState({
    po_number: `PO-${Date.now().toString().slice(-6)}`,
    supplier_id: "",
    destination_warehouse_id: "",
    product_id: "",
    quantity_ordered: 100,
    unit_price: 12.5,
  });
  const queryClient = useQueryClient();

  const valuationQuery = useQuery({ queryKey: ["inventory", "valuation"], queryFn: erpApi.getValuation });
  const balancesQuery = useQuery({ queryKey: ["inventory", "balances"], queryFn: erpApi.listBalances, enabled: view === "inventory" });
  const posQuery = useQuery({ queryKey: ["procurement", "pos"], queryFn: erpApi.listPurchaseOrders, enabled: view === "procurement" });
  const suppliersQuery = useQuery({
    queryKey: ["suppliers", "verified"],
    queryFn: () => suppliersApi.listSuppliers({ verificationStatus: "VERIFIED", pageSize: 50 }),
    enabled: showPoForm,
  });
  const warehousesQuery = useQuery({ queryKey: ["enterprise", "warehouses"], queryFn: enterpriseApi.listWarehouses, enabled: showPoForm });
  const productsQuery = useQuery({ queryKey: ["products", "po-list"], queryFn: () => productsApi.listProducts({ pageSize: 50 }), enabled: showPoForm });

  const createPoMutation = useMutation({
    mutationFn: erpApi.createPurchaseOrder,
    onSuccess: () => {
      setShowPoForm(false);
      setPoForm((p) => ({ ...p, po_number: `PO-${Date.now().toString().slice(-6)}` }));
      void queryClient.invalidateQueries({ queryKey: ["procurement", "pos"] });
    },
  });

  const approvePoMutation = useMutation({
    mutationFn: erpApi.approvePurchaseOrder,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["procurement", "pos"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            {view === "inventory" ? "Inventory, Batches & FEFO Ledger" : "Procurement & Goods Receiving"}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Batch-level stock balances, immutable transaction ledger, stock valuation, and PO approval lifecycle.
          </p>
        </div>
        <div className="flex gap-2">
          {view === "procurement" && (
            <Button size="sm" onClick={() => setShowPoForm((v) => !v)}>
              <Plus className="h-3.5 w-3.5" />
              {showPoForm ? "Close PO Form" : "New Purchase Order"}
            </Button>
          )}
          <Button variant="secondary" size="sm" onClick={() => void erpApi.downloadInventoryCsv()}>
            <Download className="h-3.5 w-3.5" />
            Export Inventory CSV
          </Button>
        </div>
      </div>

      {valuationQuery.data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Saleable On-Hand Value</p><p className="mt-1 font-mono text-xl font-bold text-teal-300">${Number(valuationQuery.data.total_on_hand_value).toLocaleString()}</p></CardContent></Card>
          <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Quarantined Value (Pending QC)</p><p className="mt-1 font-mono text-xl font-bold text-amber-300">${Number(valuationQuery.data.total_quarantine_value).toLocaleString()}</p></CardContent></Card>
          <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Expiring Within 90 Days</p><p className="mt-1 font-mono text-xl font-bold text-rose-300">{valuationQuery.data.expiring_within_90_days_batches} Batches</p></CardContent></Card>
          <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Below Reorder Threshold</p><p className="mt-1 font-mono text-xl font-bold text-slate-100">{valuationQuery.data.below_reorder_products} Products</p></CardContent></Card>
        </div>
      )}

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button variant={view === "inventory" ? "primary" : "secondary"} size="sm" onClick={() => setView("inventory")}>
          <Boxes className="h-3.5 w-3.5" /> Batch Inventory Balances
        </Button>
        <Button variant={view === "procurement" ? "primary" : "secondary"} size="sm" onClick={() => setView("procurement")}>
          <ClipboardCheck className="h-3.5 w-3.5" /> Purchase Orders
        </Button>
      </div>

      {view === "procurement" && showPoForm && (
        <Card className="border-teal-500/30">
          <CardHeader>
            <CardTitle>Create Verified-Supplier Purchase Order</CardTitle>
            <CardDescription>Only VERIFIED suppliers are eligible; PO starts in PENDING_APPROVAL.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-3"
              onSubmit={(e) => {
                e.preventDefault();
                createPoMutation.mutate({
                  po_number: poForm.po_number,
                  supplier_id: poForm.supplier_id,
                  destination_warehouse_id: poForm.destination_warehouse_id,
                  order_date: new Date().toISOString().slice(0, 10),
                  items: [{ product_id: poForm.product_id, quantity_ordered: Number(poForm.quantity_ordered), unit_price: Number(poForm.unit_price) }],
                });
              }}
            >
              <input value={poForm.po_number} onChange={(e) => setPoForm({ ...poForm, po_number: e.target.value })} placeholder="PO Number" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <select value={poForm.supplier_id} onChange={(e) => setPoForm({ ...poForm, supplier_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Select Verified Supplier...</option>
                {(suppliersQuery.data?.items ?? []).map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name}</option>)}
              </select>
              <select value={poForm.destination_warehouse_id} onChange={(e) => setPoForm({ ...poForm, destination_warehouse_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Select Warehouse...</option>
                {(warehousesQuery.data ?? []).map((w) => <option key={w.id} value={w.id}>{w.code} — {w.name}</option>)}
              </select>
              <select value={poForm.product_id} onChange={(e) => setPoForm({ ...poForm, product_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Select Product...</option>
                {(productsQuery.data?.items ?? []).map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.brand_name}</option>)}
              </select>
              <input type="number" min="1" step="1" value={poForm.quantity_ordered} onChange={(e) => setPoForm({ ...poForm, quantity_ordered: Number(e.target.value) })} placeholder="Quantity" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <input type="number" min="0" step="0.01" value={poForm.unit_price} onChange={(e) => setPoForm({ ...poForm, unit_price: Number(e.target.value) })} placeholder="Unit Price ($)" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <div className="sm:col-span-3 flex items-center justify-between">
                {createPoMutation.isError ? <span className="text-xs text-rose-300">{(createPoMutation.error as Error).message}</span> : <span />}
                <Button type="submit" size="sm" disabled={createPoMutation.isPending}>Submit PO for Approval</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {view === "inventory" && (
        balancesQuery.isLoading ? <LoadingState label="Loading batch-level inventory balances..." /> :
        balancesQuery.isError ? <ErrorState message={(balancesQuery.error as Error).message} onRetry={() => void balancesQuery.refetch()} /> : (
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">SKU / Product</th>
                    <th className="px-4 py-3">Batch / Expiry</th>
                    <th className="px-4 py-3">Location</th>
                    <th className="px-4 py-3">On-Hand</th>
                    <th className="px-4 py-3">Quarantined</th>
                    <th className="px-4 py-3">QA Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(balancesQuery.data ?? []).map((b) => (
                    <tr key={b.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3"><div className="font-mono text-cyan-300">{b.product_sku}</div><div className="text-slate-200">{b.product_name}</div></td>
                      <td className="px-4 py-3 font-mono"><div className="text-slate-100">{b.batch_number}</div><div className="text-[11px] text-slate-400">Exp: {b.expiry_date}</div></td>
                      <td className="px-4 py-3"><Badge variant="neutral">{b.location_type}</Badge></td>
                      <td className="px-4 py-3 font-mono text-teal-300">{b.quantity_on_hand}</td>
                      <td className="px-4 py-3 font-mono text-amber-300">{b.quantity_quarantined}</td>
                      <td className="px-4 py-3"><Badge variant={b.batch_status === "RELEASED" ? "success" : b.batch_status === "RECALLED" ? "danger" : "warning"}>{b.batch_status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      )}

      {view === "procurement" && (
        posQuery.isLoading ? <LoadingState label="Loading purchase orders..." /> : (
          <Card>
            <CardHeader>
              <CardTitle>Purchase Orders</CardTitle>
              <CardDescription>Verified-supplier purchase orders with mandatory approval gate.</CardDescription>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                  <tr><th className="px-4 py-3">PO Number</th><th className="px-4 py-3">Order Date</th><th className="px-4 py-3">Total</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Action</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(posQuery.data ?? []).map((po) => (
                    <tr key={String(po.id)}>
                      <td className="px-4 py-3 font-mono text-cyan-300">{String(po.po_number)}</td>
                      <td className="px-4 py-3 text-slate-300">{String(po.order_date)}</td>
                      <td className="px-4 py-3 font-mono text-slate-100">${String(po.total_amount)}</td>
                      <td className="px-4 py-3"><Badge variant={po.status === "APPROVED" || po.status === "RECEIVED" ? "success" : "warning"}>{String(po.status)}</Badge></td>
                      <td className="px-4 py-3">
                        {po.status === "PENDING_APPROVAL" && (
                          <Button size="sm" onClick={() => approvePoMutation.mutate(String(po.id))}>Approve PO</Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      )}
    </div>
  );
}
