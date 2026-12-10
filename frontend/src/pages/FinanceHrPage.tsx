import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Landmark, Plus, RotateCcw, Users } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

export function FinanceHrPage({ defaultView = "finance" }: { defaultView?: "finance" | "hr" }) {
  const [view, setView] = useState<"finance" | "hr">(defaultView);
  const [showJeForm, setShowJeForm] = useState(false);
  const [jeForm, setJeForm] = useState({
    entry_number: `JE-${Date.now().toString().slice(-6)}`,
    description: "",
    debit_account_id: "",
    credit_account_id: "",
    amount: 500,
  });
  const queryClient = useQueryClient();

  const pnlQuery = useQuery({ queryKey: ["finance", "pnl"], queryFn: erpApi.getProfitAndLoss, enabled: view === "finance" });
  const coaQuery = useQuery({ queryKey: ["finance", "coa"], queryFn: erpApi.listAccounts, enabled: view === "finance" });
  const jeQuery = useQuery({ queryKey: ["finance", "je"], queryFn: erpApi.listJournalEntries, enabled: view === "finance" });
  const hrQuery = useQuery({ queryKey: ["hr", "summary"], queryFn: erpApi.getHrSummary, enabled: view === "hr" });

  const postJeMutation = useMutation({
    mutationFn: erpApi.postJournalEntry,
    onSuccess: () => {
      setShowJeForm(false);
      setJeForm((p) => ({ ...p, entry_number: `JE-${Date.now().toString().slice(-6)}`, description: "" }));
      void queryClient.invalidateQueries({ queryKey: ["finance", "je"] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "pnl"] });
    },
  });

  const reverseMutation = useMutation({
    mutationFn: erpApi.reverseJournalEntry,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["finance", "je"] });
      void queryClient.invalidateQueries({ queryKey: ["finance", "pnl"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            {view === "finance" ? "Double-Entry Finance & Accounting" : "Human Resource Management"}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Balanced decimal general ledger, controlled reversal entries, live P&amp;L statement, and HR workforce analytics.
          </p>
        </div>
        {view === "finance" && (
          <Button size="sm" onClick={() => setShowJeForm((v) => !v)}>
            <Plus className="h-3.5 w-3.5" /> {showJeForm ? "Close Composer" : "Post Journal Entry"}
          </Button>
        )}
      </div>

      <div className="flex gap-2 border-b border-slate-800 pb-3">
        <Button size="sm" variant={view === "finance" ? "primary" : "secondary"} onClick={() => setView("finance")}>
          <Landmark className="h-3.5 w-3.5" /> Finance &amp; GL
        </Button>
        <Button size="sm" variant={view === "hr" ? "primary" : "secondary"} onClick={() => setView("hr")}>
          <Users className="h-3.5 w-3.5" /> Human Resources
        </Button>
      </div>

      {view === "finance" && showJeForm && (
        <Card className="border-teal-500/30">
          <CardHeader>
            <CardTitle>Double-Entry Journal Composer</CardTitle>
            <CardDescription>Enforces balanced Decimal debits = credits; posted entries are immutable and corrected only via reversals.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-5"
              onSubmit={(e) => {
                e.preventDefault();
                const amt = Number(jeForm.amount);
                postJeMutation.mutate({
                  entry_number: jeForm.entry_number,
                  entry_date: new Date().toISOString().slice(0, 10),
                  description: jeForm.description,
                  lines: [
                    { account_id: jeForm.debit_account_id, debit_amount: amt, credit_amount: 0, memo: "Debit leg" },
                    { account_id: jeForm.credit_account_id, debit_amount: 0, credit_amount: amt, memo: "Credit leg" },
                  ],
                });
              }}
            >
              <input value={jeForm.entry_number} onChange={(e) => setJeForm({ ...jeForm, entry_number: e.target.value })} placeholder="Entry #" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <input value={jeForm.description} onChange={(e) => setJeForm({ ...jeForm, description: e.target.value })} placeholder="Description" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <select value={jeForm.debit_account_id} onChange={(e) => setJeForm({ ...jeForm, debit_account_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Debit Account...</option>
                {(coaQuery.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.account_code} — {a.name}</option>)}
              </select>
              <select value={jeForm.credit_account_id} onChange={(e) => setJeForm({ ...jeForm, credit_account_id: e.target.value })} className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required>
                <option value="">Credit Account...</option>
                {(coaQuery.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.account_code} — {a.name}</option>)}
              </select>
              <input type="number" min="0.01" step="0.01" value={jeForm.amount} onChange={(e) => setJeForm({ ...jeForm, amount: Number(e.target.value) })} placeholder="Amount ($)" className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs" required />
              <div className="sm:col-span-5 flex items-center justify-between">
                {postJeMutation.isError ? <span className="text-xs text-rose-300">{(postJeMutation.error as Error).message}</span> : <Badge variant="success">Balanced: DR ${jeForm.amount} == CR ${jeForm.amount}</Badge>}
                <Button type="submit" size="sm" disabled={postJeMutation.isPending}>Post Balanced Entry</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {view === "finance" && (
        pnlQuery.isLoading ? <LoadingState label="Computing double-entry Profit & Loss..." /> : (
          <div className="space-y-6">
            {pnlQuery.data && (
              <div className="grid gap-4 sm:grid-cols-3">
                <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Total Revenue</p><p className="mt-1 font-mono text-2xl font-bold text-emerald-300">${Number(pnlQuery.data.total_revenue).toLocaleString()}</p></CardContent></Card>
                <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Total Expenses</p><p className="mt-1 font-mono text-2xl font-bold text-rose-300">${Number(pnlQuery.data.total_expenses).toLocaleString()}</p></CardContent></Card>
                <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Net Profit (Decimal Ledger)</p><p className="mt-1 font-mono text-2xl font-bold text-teal-300">${Number(pnlQuery.data.net_profit).toLocaleString()}</p></CardContent></Card>
              </div>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader><CardTitle>Chart of Accounts</CardTitle></CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {(coaQuery.data ?? []).map((a) => (
                    <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 px-3 py-2">
                      <div><span className="font-mono text-cyan-300">{a.account_code}</span> <span className="text-slate-100">{a.name}</span></div>
                      <Badge variant="neutral">{a.account_type}</Badge>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <Card>
                <CardHeader><CardTitle>Immutable Journal Entries</CardTitle><CardDescription>Corrections are posted via linked reversal entries only.</CardDescription></CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {(jeQuery.data ?? []).map((je) => (
                    <div key={String(je.id)} className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 p-3">
                      <div><span className="font-mono text-cyan-300">{String(je.entry_number)}</span><p className="text-slate-400">{String(je.description)}</p></div>
                      <div className="flex items-center gap-2">
                        <Badge variant={je.status === "REVERSED" ? "warning" : "success"}>{String(je.status)}</Badge>
                        {je.status === "POSTED" && !je.reverses_entry_id && (
                          <Button size="sm" variant="secondary" onClick={() => reverseMutation.mutate(String(je.id))}><RotateCcw className="h-3 w-3" /> Reverse</Button>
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
            <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Active Enterprise Workforce</p><p className="mt-1 font-mono text-2xl font-bold text-slate-100">{hrQuery.data.total_employees}</p></CardContent></Card>
            <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Pending Leave Requests</p><p className="mt-1 font-mono text-2xl font-bold text-amber-300">{hrQuery.data.pending_leave_requests}</p></CardContent></Card>
            <Card><CardContent className="pt-5"><p className="text-xs text-slate-400">Payroll Disbursed</p><p className="mt-1 font-mono text-2xl font-bold text-teal-300">${Number(hrQuery.data.total_payroll_disbursed).toLocaleString()}</p></CardContent></Card>
          </div>
        )
      )}
    </div>
  );
}
