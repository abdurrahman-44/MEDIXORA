import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, ClipboardCheck, Download } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

export function ProcurementInventoryPage({
  defaultView = "inventory",
}: {
  defaultView?: "inventory" | "procurement";
}) {
  const [view, setView] = useState<"inventory" | "procurement">(defaultView);
  const queryClient = useQueryClient();

  const valuationQuery = useQuery({
    queryKey: ["inventory", "valuation"],
    queryFn: erpApi.getValuation,
  });

  const balancesQuery = useQuery({
    queryKey: ["inventory", "balances"],
    queryFn: erpApi.listBalances,
    enabled: view === "inventory",
  });

  const posQuery = useQuery({
    queryKey: ["procurement", "pos"],
    queryFn: erpApi.listPurchaseOrders,
    enabled: view === "procurement",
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
        <a
          href="/api/v1/reports/export/inventory.csv"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-700 bg-navy-800 px-3 text-xs font-medium text-slate-100 hover:bg-slate-800"
        >
          <Download className="h-3.5 w-3.5" />
          Export Inventory CSV
        </a>
      </div>

      {/* Valuation Summary */}
      {valuationQuery.data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs text-slate-400">Saleable On-Hand Value</p>
              <p className="mt-1 font-mono text-xl font-bold text-teal-300">
                ${Number(valuationQuery.data.total_on_hand_value).toLocaleString()}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs text-slate-400">Quarantined Value (Pending QC)</p>
              <p className="mt-1 font-mono text-xl font-bold text-amber-300">
                ${Number(valuationQuery.data.total_quarantine_value).toLocaleString()}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs text-slate-400">Expiring Within 90 Days</p>
              <p className="mt-1 font-mono text-xl font-bold text-rose-300">
                {valuationQuery.data.expiring_within_90_days_batches} Batches
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs text-slate-400">Below Reorder Threshold</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-100">
                {valuationQuery.data.below_reorder_products} Products
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button
          variant={view === "inventory" ? "primary" : "secondary"}
          size="sm"
          onClick={() => setView("inventory")}
        >
          <Boxes className="h-3.5 w-3.5" />
          Batch Inventory Balances
        </Button>
        <Button
          variant={view === "procurement" ? "primary" : "secondary"}
          size="sm"
          onClick={() => setView("procurement")}
        >
          <ClipboardCheck className="h-3.5 w-3.5" />
          Purchase Orders
        </Button>
      </div>

      {view === "inventory" && (
        balancesQuery.isLoading ? (
          <LoadingState label="Loading batch-level inventory balances..." />
        ) : balancesQuery.isError ? (
          <ErrorState message={(balancesQuery.error as Error).message} onRetry={() => void balancesQuery.refetch()} />
        ) : (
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
                      <td className="px-4 py-3">
                        <div className="font-mono text-cyan-300">{b.product_sku}</div>
                        <div className="text-slate-200">{b.product_name}</div>
                      </td>
                      <td className="px-4 py-3 font-mono">
                        <div className="text-slate-100">{b.batch_number}</div>
                        <div className="text-[11px] text-slate-400">Exp: {b.expiry_date}</div>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="neutral">{b.location_type}</Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-teal-300">{b.quantity_on_hand}</td>
                      <td className="px-4 py-3 font-mono text-amber-300">{b.quantity_quarantined}</td>
                      <td className="px-4 py-3">
                        <Badge variant={b.batch_status === "RELEASED" ? "success" : b.batch_status === "RECALLED" ? "danger" : "warning"}>
                          {b.batch_status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      )}

      {view === "procurement" && (
        posQuery.isLoading ? (
          <LoadingState label="Loading purchase orders..." />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>Purchase Orders</CardTitle>
              <CardDescription>Verified-supplier purchase orders with mandatory approval gate.</CardDescription>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">PO Number</th>
                    <th className="px-4 py-3">Order Date</th>
                    <th className="px-4 py-3">Total</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(posQuery.data ?? []).map((po) => (
                    <tr key={String(po.id)}>
                      <td className="px-4 py-3 font-mono text-cyan-300">{String(po.po_number)}</td>
                      <td className="px-4 py-3 text-slate-300">{String(po.order_date)}</td>
                      <td className="px-4 py-3 font-mono text-slate-100">${String(po.total_amount)}</td>
                      <td className="px-4 py-3">
                        <Badge variant={po.status === "APPROVED" || po.status === "RECEIVED" ? "success" : "warning"}>
                          {String(po.status)}
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        {po.status === "PENDING_APPROVAL" && (
                          <Button size="sm" onClick={() => approvePoMutation.mutate(String(po.id))}>
                            Approve PO
                          </Button>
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
