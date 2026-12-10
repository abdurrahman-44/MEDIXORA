import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileText, ShoppingCart, Truck, Warehouse } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

type OpsTab = "transfers" | "distribution" | "pos" | "prescriptions";

export function LogisticsPharmacyPage({ defaultTab = "pos" }: { defaultTab?: OpsTab }) {
  const [tab, setTab] = useState<OpsTab>(defaultTab);

  const transfersQuery = useQuery({ queryKey: ["logistics", "transfers"], queryFn: erpApi.listTransfers, enabled: tab === "transfers" });
  const distQuery = useQuery({ queryKey: ["logistics", "dist"], queryFn: erpApi.listDistributionOrders, enabled: tab === "distribution" });
  const salesQuery = useQuery({ queryKey: ["pos", "sales"], queryFn: erpApi.listSales, enabled: tab === "pos" });
  const rxQuery = useQuery({ queryKey: ["rx", "list"], queryFn: erpApi.listPrescriptions, enabled: tab === "prescriptions" });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          Logistics, Distribution, Pharmacy POS &amp; Prescriptions
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          FEFO inter-warehouse transfers, tracked branch shipments, pharmacist-controlled dispensing, and retail POS.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        <Button size="sm" variant={tab === "transfers" ? "primary" : "secondary"} onClick={() => setTab("transfers")}>
          <Warehouse className="h-3.5 w-3.5" /> Warehouse Transfers
        </Button>
        <Button size="sm" variant={tab === "distribution" ? "primary" : "secondary"} onClick={() => setTab("distribution")}>
          <Truck className="h-3.5 w-3.5" /> Distribution &amp; POD
        </Button>
        <Button size="sm" variant={tab === "pos" ? "primary" : "secondary"} onClick={() => setTab("pos")}>
          <ShoppingCart className="h-3.5 w-3.5" /> Pharmacy POS Sales
        </Button>
        <Button size="sm" variant={tab === "prescriptions" ? "primary" : "secondary"} onClick={() => setTab("prescriptions")}>
          <FileText className="h-3.5 w-3.5" /> Prescriptions
        </Button>
      </div>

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

      {tab === "pos" && (
        salesQuery.isLoading ? <LoadingState label="Loading pharmacy POS invoices..." /> : (
          <Card>
            <CardHeader>
              <CardTitle>Pharmacy POS Invoices (Workflow D)</CardTitle>
              <CardDescription>Every sale deducts FEFO-allocated batch stock transactionally.</CardDescription>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Invoice #</th>
                    <th className="px-4 py-3">Subtotal</th>
                    <th className="px-4 py-3">Total</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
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
        )
      )}

      {tab === "prescriptions" && (
        rxQuery.isLoading ? <LoadingState label="Loading prescriptions..." /> : (
          <Card>
            <CardHeader>
              <CardTitle>Pharmacist Prescription Queue</CardTitle>
              <CardDescription>Dispensing authorization remains strictly under licensed pharmacist control.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {(rxQuery.data ?? []).length === 0 ? <p className="text-slate-400">No prescriptions queued.</p> :
                (rxQuery.data ?? []).map((rx) => (
                  <div key={String(rx.id)} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                    <div>
                      <span className="font-mono text-cyan-300">{String(rx.prescription_number)}</span>
                      <span className="ml-2 text-slate-300">Prescriber: {String(rx.prescriber_name)}</span>
                    </div>
                    <Badge variant={rx.status === "APPROVED" || rx.status === "DISPENSED" ? "success" : "warning"}>
                      {String(rx.status)}
                    </Badge>
                  </div>
                ))}
            </CardContent>
          </Card>
        )
      )}
    </div>
  );
}
