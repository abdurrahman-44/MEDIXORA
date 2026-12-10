import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Play, ShieldAlert, Sparkles } from "lucide-react";

import { LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { erpApi } from "@/lib/api";

export function AiReportsPage({ mode = "ai" }: { mode?: "ai" | "reports" }) {
  const queryClient = useQueryClient();

  const predsQuery = useQuery({
    queryKey: ["ai", "predictions"],
    queryFn: erpApi.listAiPredictions,
  });

  const runAiMutation = useMutation({
    mutationFn: erpApi.runAiAnalytics,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["ai", "predictions"] }),
  });

  const execBrief = (predsQuery.data ?? []).find((p) => p.prediction_type === "EXECUTIVE_SUMMARY");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            {mode === "ai" ? "AI Predictive Intelligence (Advisory)" : "Enterprise Reports & Exports"}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Demand forecasting, expiry risk, stockout alerts, statistical anomaly detection, supplier analytics &amp; exports.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => runAiMutation.mutate()} disabled={runAiMutation.isPending}>
            <Play className="h-3.5 w-3.5" />
            {runAiMutation.isPending ? "Running Models..." : "Run AI Analytics Suite"}
          </Button>
          <a
            href="/api/v1/reports/export/inventory.csv"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-700 bg-navy-800 px-3 text-xs font-medium text-slate-100 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Inventory CSV
          </a>
          <a
            href="/api/v1/reports/export/executive-report.pdf"
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-teal-500 px-3 text-xs font-semibold text-navy-950 hover:bg-teal-400"
          >
            <Download className="h-3.5 w-3.5" /> Executive PDF
          </a>
        </div>
      </div>

      {/* Mandatory Advisory Safety Banner */}
      <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <strong>Advisory-Only Boundary:</strong> AI modules never release pharmaceutical batches, approve prescriptions, authorize financial payments, or execute regulatory actions. Every prediction is logged with model version and input features for human review.
        </div>
      </div>

      {execBrief && (
        <Card className="border-teal-500/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-teal-400" />
              AI Executive Brief (Verified DB Metrics)
            </CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-slate-200">
            {String(execBrief.output.summary)}
          </CardContent>
        </Card>
      )}

      {predsQuery.isLoading ? (
        <LoadingState label="Loading persisted AI predictions..." />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Persisted Predictions &amp; Risk Signals</CardTitle>
            <CardDescription>
              Click <strong>Run AI Analytics Suite</strong> to train &amp; score latest live PostgreSQL data.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Model Output</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Risk</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(predsQuery.data ?? []).slice(0, 30).map((p) => (
                  <tr key={p.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-mono text-cyan-300">{p.prediction_type}</td>
                    <td className="px-4 py-3 text-slate-300">{p.entity_type}</td>
                    <td className="px-4 py-3">
                      <Badge
                        variant={
                          p.risk_level === "HIGH"
                            ? "danger"
                            : p.risk_level === "MEDIUM"
                              ? "warning"
                              : p.risk_level === "LOW"
                                ? "success"
                                : "accent"
                        }
                      >
                        {p.risk_level}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">
                      {(Number(p.confidence_score) * 100).toFixed(0)}%
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-400 max-w-md truncate">
                      {JSON.stringify(p.output)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
