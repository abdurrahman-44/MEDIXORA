import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Plus, Search, ShieldCheck } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { suppliersApi } from "@/lib/api";

export function SuppliersPage() {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [verifyTargetId, setVerifyTargetId] = useState<string | null>(null);
  const [newSupplier, setNewSupplier] = useState({
    code: "",
    name: "",
    legal_name: "",
    supplier_type: "RAW_MATERIAL",
    license_number: "",
    city: "",
    payment_terms_days: 30,
  });
  const [verifForm, setVerifForm] = useState({
    verification_type: "GMP_CERTIFICATE",
    certificate_number: "",
    issuing_authority: "",
    outcome: "PASSED",
    findings: "",
  });

  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const suppliersQuery = useQuery({
    queryKey: ["suppliers", "list", statusFilter, search],
    queryFn: () =>
      suppliersApi.listSuppliers({
        page: 1,
        pageSize: 30,
        verificationStatus: statusFilter,
        search,
      }),
  });

  const createMutation = useMutation({
    mutationFn: suppliersApi.createSupplier,
    onSuccess: () => {
      setShowCreate(false);
      setNewSupplier({
        code: "",
        name: "",
        legal_name: "",
        supplier_type: "RAW_MATERIAL",
        license_number: "",
        city: "",
        payment_terms_days: 30,
      });
      void queryClient.invalidateQueries({ queryKey: ["suppliers", "list"] });
    },
  });

  const verifyMutation = useMutation({
    mutationFn: ({ id }: { id: string }) => suppliersApi.recordVerification(id, verifForm),
    onSuccess: () => {
      setVerifyTargetId(null);
      setVerifForm({
        verification_type: "GMP_CERTIFICATE",
        certificate_number: "",
        issuing_authority: "",
        outcome: "PASSED",
        findings: "",
      });
      void queryClient.invalidateQueries({ queryKey: ["suppliers", "list"] });
    },
  });

  const statusBadgeVariant = (st: string) => {
    if (st === "VERIFIED") return "success";
    if (st === "PENDING") return "warning";
    return "danger";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">
            Supplier Registry &amp; GMP Verification
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Approved raw material, packaging, and pharmaceutical vendors with immutable compliance verification records.
          </p>
        </div>
        {hasPermission("procurement:supplier:write") && (
          <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
            <Plus className="h-4 w-4" />
            {showCreate ? "Close Form" : "Register Supplier"}
          </Button>
        )}
      </div>

      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Register Candidate Supplier</CardTitle>
            <CardDescription>
              New suppliers start in PENDING status until a GMP/License verification is recorded.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-3"
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate(newSupplier);
              }}
            >
              <input
                placeholder="Supplier Code (e.g. SUP-API-09)"
                value={newSupplier.code}
                onChange={(e) => setNewSupplier({ ...newSupplier, code: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              />
              <input
                placeholder="Trading Name"
                value={newSupplier.name}
                onChange={(e) => setNewSupplier({ ...newSupplier, name: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              />
              <input
                placeholder="Legal Entity Name"
                value={newSupplier.legal_name}
                onChange={(e) => setNewSupplier({ ...newSupplier, legal_name: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
                required
              />
              <select
                value={newSupplier.supplier_type}
                onChange={(e) => setNewSupplier({ ...newSupplier, supplier_type: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              >
                <option value="RAW_MATERIAL">RAW_MATERIAL</option>
                <option value="PACKAGING">PACKAGING</option>
                <option value="FINISHED_GOODS">FINISHED_GOODS</option>
                <option value="LOGISTICS">LOGISTICS</option>
              </select>
              <input
                placeholder="License / GMP Number"
                value={newSupplier.license_number}
                onChange={(e) => setNewSupplier({ ...newSupplier, license_number: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              />
              <div className="flex justify-end">
                <Button type="submit" size="sm" disabled={createMutation.isPending}>
                  {createMutation.isPending ? "Registering..." : "Create Supplier"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Search & Filter */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search supplier code, name, license, city..."
            className="w-full rounded-lg border border-slate-700 bg-navy-900 py-2 pl-8 pr-3 text-xs text-slate-100"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-navy-900 px-3 py-2 text-xs text-slate-100"
        >
          <option value="">All Verification States</option>
          <option value="VERIFIED">VERIFIED</option>
          <option value="PENDING">PENDING</option>
          <option value="SUSPENDED">SUSPENDED</option>
          <option value="REJECTED">REJECTED</option>
        </select>
      </div>

      {/* Verification Recording Panel */}
      {verifyTargetId && (
        <Card className="border-teal-500/40">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-teal-400" />
              Record Immutable Supplier Compliance Verification
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-3 sm:grid-cols-4"
              onSubmit={(e) => {
                e.preventDefault();
                verifyMutation.mutate({ id: verifyTargetId });
              }}
            >
              <select
                value={verifForm.verification_type}
                onChange={(e) => setVerifForm({ ...verifForm, verification_type: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              >
                <option value="GMP_CERTIFICATE">GMP_CERTIFICATE</option>
                <option value="WHOLESALE_LICENSE">WHOLESALE_LICENSE</option>
                <option value="QUALITY_AUDIT">QUALITY_AUDIT</option>
                <option value="ISO_CERTIFICATION">ISO_CERTIFICATION</option>
              </select>
              <input
                placeholder="Certificate Number"
                value={verifForm.certificate_number}
                onChange={(e) => setVerifForm({ ...verifForm, certificate_number: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              />
              <select
                value={verifForm.outcome}
                onChange={(e) => setVerifForm({ ...verifForm, outcome: e.target.value })}
                className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs"
              >
                <option value="PASSED">PASSED (Marks VERIFIED)</option>
                <option value="CONDITIONAL">CONDITIONAL</option>
                <option value="FAILED">FAILED (Marks REJECTED/SUSPENDED)</option>
              </select>
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={verifyMutation.isPending}>
                  Submit
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setVerifyTargetId(null)}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {suppliersQuery.isLoading ? (
        <LoadingState label="Loading supplier profiles..." />
      ) : suppliersQuery.isError ? (
        <ErrorState
          message={(suppliersQuery.error as Error).message}
          onRetry={() => void suppliersQuery.refetch()}
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Code</th>
                    <th className="px-4 py-3">Supplier</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">License / Terms</th>
                    <th className="px-4 py-3">Verification</th>
                    <th className="px-4 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(suppliersQuery.data?.items ?? []).map((sup) => (
                    <tr key={sup.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-3 font-mono text-cyan-300">{sup.code}</td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-100">{sup.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {sup.city || "—"} {sup.country ? `· ${sup.country}` : ""}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="neutral">{sup.supplier_type}</Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-300">
                        <div>{sup.license_number || "—"}</div>
                        <div className="text-[11px] text-slate-500">
                          Net {sup.payment_terms_days}d · {sup.currency_code}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={statusBadgeVariant(sup.verification_status)}>
                          {sup.verification_status === "VERIFIED" && (
                            <CheckCircle2 className="h-3 w-3" />
                          )}
                          {sup.verification_status}
                        </Badge>
                        <div className="mt-1 text-[11px] text-slate-500">
                          {sup.verifications.length} record(s)
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        {hasPermission("procurement:supplier:write") && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => setVerifyTargetId(sup.id)}
                          >
                            Verify
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
