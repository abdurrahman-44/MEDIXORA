import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Landmark, RotateCcw, Users } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

export function FinanceHrPage({ defaultView = "finance" }: { defaultView?: "finance" | "hr" }) {
  const [view, setView] = useState<"finance" | "hr">(defaultView);
  const queryClient = useQueryClient();

  const pnlQuery = useQuery({ queryKey: ["finance", "pnl"], queryFn: erpApi.getProfitAndLoss, enabled: view === "finance" });
  const coaQuery = useQuery({ queryKey: ["finance", "coa"], queryFn: erpApi.listAccounts, enabled: view === "finance" });
  const jeQuery = useQuery({ queryKey: ["finance", "je"], queryFn: erpApi.listJournalEntries, enabled: view === "finance" });
  const hrQuery = useQuery({ queryKey: ["hr", "summary"], queryFn: erpApi.getHrSummary, enabled: view === "hr" });

  const reverseMutation = useMutation({
    mutationFn: erpApi.reverseJournalEntry,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["finance", "je"] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "pnl"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          {view === "finance" ? "Double-Entry Finance & Accounting" : "Human Resource Management"}
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Balanced decimal general ledger, controlled reversal entries, live P&amp;L statement, and HR workforce analytics.
        </p>
      </div>

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button size="sm" variant={view === "finance" ? "primary" : "secondary"} onClick={() => setView("finance")}>
          <Landmark className="h-3.5 w-3.5" /> Finance &amp; GL
        </Button>
        <Button size="sm" variant={view === "hr" ? "primary" : "secondary"} onClick={() => setView("hr")}>
          <Users className="h-3.5 w-3.5" /> Human Resources
        </Button>
      </div>

      {view === "finance" && (
        pnlQuery.isLoading ? <LoadingState label="Computing double-entry Profit & Loss..." /> : (
          <div className="space-y-6">
            {pnlQuery.data && (
              <div className="grid gap-4 sm:grid-cols-3">
                <Card>
                  <CardContent className="pt-5">
                    <p className="text-xs text-slate-400">Total Revenue</p>
                    <p className="mt-1 font-mono text-2xl font-bold text-emerald-300">
                      ${Number(pnlQuery.data.total_revenue).toLocaleString()}
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="pt-5">
                    <p className="text-xs text-slate-400">Total Expenses</p>
                    <p className="mt-1 font-mono text-2xl font-bold text-rose-300">
                      ${Number(pnlQuery.data.total_expenses).toLocaleString()}
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="pt-5">
                    <p className="text-xs text-slate-400">Net Profit (Decimal Ledger)</p>
                    <p className="mt-1 font-mono text-2xl font-bold text-teal-300">
                      ${Number(pnlQuery.data.net_profit).toLocaleString()}
                    </p>
                  </CardContent>
                </Card>
              </div>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Chart of Accounts</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {(coaQuery.data ?? []).map((a) => (
                    <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 px-3 py-2">
                      <div>
                        <span className="font-mono text-cyan-300">{a.account_code}</span>{" "}
                        <span className="text-slate-100">{a.name}</span>
                      </div>
                      <Badge variant="neutral">{a.account_type}</Badge>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Immutable Journal Entries</CardTitle>
                  <CardDescription>Corrections are posted via linked reversal entries only.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {(jeQuery.data ?? []).map((je) => (
                    <div key={String(je.id)} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                      <div>
                        <span className="font-mono text-cyan-300">{String(je.entry_number)}</span>
                        <p className="text-slate-400">{String(je.description)}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant={je.status === "REVERSED" ? "warning" : "success"}>{String(je.status)}</Badge>
                        {je.status === "POSTED" && !je.reverses_entry_id && (
                          <Button size="sm" variant="secondary" onClick={() => reverseMutation.mutate(String(je.id))}>
                            <RotateCcw className="h-3 w-3" /> Reverse
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>
          </div>
        )
      )}

      {view === "hr" && (
        hrQuery.isLoading ? <LoadingState label="Loading HR metrics..." /> : hrQuery.data && (
          <div className="grid gap-4 sm:grid-cols-3">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-slate-400">Active Enterprise Workforce</p>
                <p className="mt-1 font-mono text-2xl font-bold text-slate-100">{hrQuery.data.total_employees}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-slate-400">Pending Leave Requests</p>
                <p className="mt-1 font-mono text-2xl font-bold text-amber-300">{hrQuery.data.pending_leave_requests}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs text-slate-400">Payroll Disbursed</p>
                <p className="mt-1 font-mono text-2xl font-bold text-teal-300">
                  ${Number(hrQuery.data.total_payroll_disbursed).toLocaleString()}
                </p>
              </CardContent>
            </Card>
          </div>
        )
      )}
    </div>
  );
}
