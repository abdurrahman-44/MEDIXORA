import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  Plus,
  Search,
  Shield,
  ShieldCheck,
  Users,
  Warehouse as WarehouseIcon,
} from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/feedback/StateFeedback";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { enterpriseApi } from "@/lib/api";

type AdminTab = "company" | "branches" | "warehouses" | "employees" | "rbac" | "audit";

export function EnterpriseAdminPage({
  defaultTab = "company",
}: {
  defaultTab?: AdminTab;
}) {
  const [activeTab, setActiveTab] = useState<AdminTab>(defaultTab);
  const [employeeSearch, setEmployeeSearch] = useState("");
  const [employeePage, setEmployeePage] = useState(1);
  const [auditActionFilter, setAuditActionFilter] = useState("");
  const [newBranch, setNewBranch] = useState({
    code: "",
    name: "",
    branch_type: "PHARMACY",
    city: "",
  });

  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const companyQuery = useQuery({
    queryKey: ["enterprise", "company"],
    queryFn: enterpriseApi.getCompany,
    enabled: activeTab === "company" && hasPermission("enterprise:company:read"),
  });

  const settingsQuery = useQuery({
    queryKey: ["enterprise", "settings"],
    queryFn: enterpriseApi.listSettings,
    enabled: activeTab === "company" && hasPermission("enterprise:company:read"),
  });

  const branchesQuery = useQuery({
    queryKey: ["enterprise", "branches"],
    queryFn: enterpriseApi.listBranches,
    enabled: activeTab === "branches" && hasPermission("enterprise:branch:read"),
  });

  const warehousesQuery = useQuery({
    queryKey: ["enterprise", "warehouses"],
    queryFn: enterpriseApi.listWarehouses,
    enabled: activeTab === "warehouses" && hasPermission("enterprise:warehouse:read"),
  });

  const departmentsQuery = useQuery({
    queryKey: ["enterprise", "departments"],
    queryFn: enterpriseApi.listDepartments,
    enabled: activeTab === "employees" && hasPermission("enterprise:department:read"),
  });

  const employeesQuery = useQuery({
    queryKey: ["enterprise", "employees", employeePage, employeeSearch],
    queryFn: () => enterpriseApi.listEmployees(employeePage, 15, employeeSearch),
    enabled: activeTab === "employees" && hasPermission("enterprise:employee:read"),
  });

  const rolesQuery = useQuery({
    queryKey: ["enterprise", "roles"],
    queryFn: enterpriseApi.listRoles,
    enabled: activeTab === "rbac" && hasPermission("enterprise:role:read"),
  });

  const usersQuery = useQuery({
    queryKey: ["enterprise", "users"],
    queryFn: () => enterpriseApi.listUsers(1, 25),
    enabled: activeTab === "rbac" && hasPermission("enterprise:user:read"),
  });

  const auditQuery = useQuery({
    queryKey: ["enterprise", "audit", auditActionFilter],
    queryFn: () => enterpriseApi.listAuditLogs(1, 30, auditActionFilter),
    enabled: activeTab === "audit" && hasPermission("audit:log:read"),
  });

  const createBranchMutation = useMutation({
    mutationFn: enterpriseApi.createBranch,
    onSuccess: () => {
      setNewBranch({ code: "", name: "", branch_type: "PHARMACY", city: "" });
      void queryClient.invalidateQueries({ queryKey: ["enterprise", "branches"] });
    },
  });

  const tabs: { id: AdminTab; label: string; icon: typeof Building2 }[] = [
    { id: "company", label: "Company & Settings", icon: Building2 },
    { id: "branches", label: "Branches", icon: Building2 },
    { id: "warehouses", label: "Warehouses", icon: WarehouseIcon },
    { id: "employees", label: "Departments & Staff", icon: Users },
    { id: "rbac", label: "Users & RBAC", icon: Shield },
    { id: "audit", label: "Audit Trail", icon: ShieldCheck },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">
          Enterprise Administration &amp; Access Governance
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Centralized company structure, branch/warehouse isolation, RBAC roles, and immutable audit logs.
        </p>
      </div>

      {/* Tab Bar */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${
                active
                  ? "bg-teal-500/15 text-teal-200 ring-1 ring-teal-500/40"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: Company & Settings */}
      {activeTab === "company" && (
        <div className="grid gap-6 lg:grid-cols-2">
          {companyQuery.isLoading ? (
            <LoadingState label="Loading company profile..." />
          ) : companyQuery.isError ? (
            <ErrorState
              message={(companyQuery.error as Error).message}
              onRetry={() => void companyQuery.refetch()}
            />
          ) : companyQuery.data ? (
            <Card>
              <CardHeader>
                <CardTitle>{companyQuery.data.name}</CardTitle>
                <CardDescription>{companyQuery.data.legal_name}</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-4 text-xs">
                <div>
                  <span className="text-slate-400">Company Code</span>
                  <p className="mt-1 font-mono text-slate-100">{companyQuery.data.code}</p>
                </div>
                <div>
                  <span className="text-slate-400">Currency / Timezone</span>
                  <p className="mt-1 font-mono text-slate-100">
                    {companyQuery.data.currency_code} · {companyQuery.data.timezone}
                  </p>
                </div>
                <div>
                  <span className="text-slate-400">Registration #</span>
                  <p className="mt-1 font-mono text-slate-200">
                    {companyQuery.data.registration_number || "—"}
                  </p>
                </div>
                <div>
                  <span className="text-slate-400">Tax ID</span>
                  <p className="mt-1 font-mono text-slate-200">
                    {companyQuery.data.tax_id || "—"}
                  </p>
                </div>
                <div className="col-span-2">
                  <span className="text-slate-400">Headquarters Address</span>
                  <p className="mt-1 text-slate-200">{companyQuery.data.address || "—"}</p>
                </div>
              </CardContent>
            </Card>
          ) : (
            <EmptyState
              title="Company Profile Restricted"
              description="Your assigned role does not include enterprise:company:read permission."
            />
          )}

          <Card>
            <CardHeader>
              <CardTitle>System &amp; Compliance Settings</CardTitle>
              <CardDescription>Live database-persisted enterprise controls.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {settingsQuery.isLoading ? (
                <LoadingState label="Loading settings..." />
              ) : settingsQuery.data && settingsQuery.data.length > 0 ? (
                settingsQuery.data.map((setting) => (
                  <div
                    key={setting.id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-navy-950/60 px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-mono text-cyan-300">{setting.setting_key}</p>
                      <p className="text-slate-400">{setting.description}</p>
                    </div>
                    <Badge variant="accent">{setting.category}</Badge>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-400">No system settings configured yet.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* TAB 2: Branches */}
      {activeTab === "branches" && (
        <div className="space-y-6">
          {hasPermission("enterprise:branch:write") && (
            <Card>
              <CardHeader>
                <CardTitle>Register New Branch</CardTitle>
              </CardHeader>
              <CardContent>
                <form
                  className="grid gap-3 sm:grid-cols-5"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!newBranch.code || !newBranch.name) return;
                    createBranchMutation.mutate(newBranch);
                  }}
                >
                  <input
                    placeholder="Code (e.g. PH-006)"
                    value={newBranch.code}
                    onChange={(e) => setNewBranch({ ...newBranch, code: e.target.value })}
                    className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-slate-100"
                    required
                  />
                  <input
                    placeholder="Branch Name"
                    value={newBranch.name}
                    onChange={(e) => setNewBranch({ ...newBranch, name: e.target.value })}
                    className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-slate-100 sm:col-span-2"
                    required
                  />
                  <select
                    value={newBranch.branch_type}
                    onChange={(e) => setNewBranch({ ...newBranch, branch_type: e.target.value })}
                    className="rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-slate-100"
                  >
                    <option value="PHARMACY">PHARMACY</option>
                    <option value="MANUFACTURING">MANUFACTURING</option>
                    <option value="HEAD_OFFICE">HEAD_OFFICE</option>
                  </select>
                  <Button type="submit" size="sm" disabled={createBranchMutation.isPending}>
                    <Plus className="h-3.5 w-3.5" />
                    Add Branch
                  </Button>
                </form>
                {createBranchMutation.isError && (
                  <p className="mt-2 text-xs text-rose-300">
                    {(createBranchMutation.error as Error).message}
                  </p>
                )}
              </CardContent>
            </Card>
          )}

          {branchesQuery.isLoading ? (
            <LoadingState label="Loading authorized branches..." />
          ) : branchesQuery.isError ? (
            <ErrorState
              message={(branchesQuery.error as Error).message}
              onRetry={() => void branchesQuery.refetch()}
            />
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-3">Code</th>
                        <th className="px-4 py-3">Branch Name</th>
                        <th className="px-4 py-3">Type</th>
                        <th className="px-4 py-3">License</th>
                        <th className="px-4 py-3">City</th>
                        <th className="px-4 py-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(branchesQuery.data ?? []).map((b) => (
                        <tr key={b.id} className="hover:bg-slate-800/30">
                          <td className="px-4 py-3 font-mono text-cyan-300">{b.code}</td>
                          <td className="px-4 py-3 font-medium text-slate-100">{b.name}</td>
                          <td className="px-4 py-3">
                            <Badge variant="accent">{b.branch_type}</Badge>
                          </td>
                          <td className="px-4 py-3 font-mono text-slate-300">
                            {b.license_number || "—"}
                          </td>
                          <td className="px-4 py-3 text-slate-300">{b.city || "—"}</td>
                          <td className="px-4 py-3">
                            <Badge variant={b.is_active ? "success" : "danger"}>
                              {b.is_active ? "Active" : "Inactive"}
                            </Badge>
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
      )}

      {/* TAB 3: Warehouses */}
      {activeTab === "warehouses" && (
        <Card>
          <CardHeader>
            <CardTitle>Authorized Warehouses</CardTitle>
            <CardDescription>
              Scoped automatically by your company or warehouse-level role assignment.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {warehousesQuery.isLoading ? (
              <div className="p-4">
                <LoadingState label="Loading warehouses..." />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                    <tr>
                      <th className="px-4 py-3">Code</th>
                      <th className="px-4 py-3">Warehouse Name</th>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Temperature Range</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(warehousesQuery.data ?? []).map((w) => (
                      <tr key={w.id} className="hover:bg-slate-800/30">
                        <td className="px-4 py-3 font-mono text-cyan-300">{w.code}</td>
                        <td className="px-4 py-3 font-medium text-slate-100">{w.name}</td>
                        <td className="px-4 py-3">
                          <Badge variant="accent">{w.warehouse_type}</Badge>
                        </td>
                        <td className="px-4 py-3 font-mono text-slate-300">
                          {w.temperature_controlled
                            ? `${w.min_temp_c ?? "?"}°C to ${w.max_temp_c ?? "?"}°C`
                            : "Ambient"}
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={w.is_active ? "success" : "danger"}>
                            {w.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* TAB 4: Departments & Employees */}
      {activeTab === "employees" && (
        <div className="space-y-6">
          <div className="flex flex-wrap gap-2">
            {(departmentsQuery.data ?? []).map((dept) => (
              <Badge key={dept.id} variant="neutral">
                <span className="font-mono text-cyan-300">{dept.code}</span> {dept.name}
              </Badge>
            ))}
          </div>

          <Card>
            <CardHeader className="flex-row items-center justify-between gap-4">
              <div>
                <CardTitle>Employee Directory</CardTitle>
                <CardDescription>
                  Total employees in authorized scope:{" "}
                  <span className="font-mono text-slate-200">
                    {employeesQuery.data?.meta.total_items ?? "—"}
                  </span>
                </CardDescription>
              </div>
              <div className="relative w-64">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  value={employeeSearch}
                  onChange={(e) => {
                    setEmployeeSearch(e.target.value);
                    setEmployeePage(1);
                  }}
                  placeholder="Search name, code, title..."
                  className="w-full rounded-lg border border-slate-700 bg-navy-950 py-1.5 pl-8 pr-3 text-xs text-slate-100"
                />
              </div>
            </CardHeader>
            <CardContent className="p-0">
              {employeesQuery.isLoading ? (
                <div className="p-4">
                  <LoadingState label="Loading employees..." />
                </div>
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                        <tr>
                          <th className="px-4 py-3">Code</th>
                          <th className="px-4 py-3">Name</th>
                          <th className="px-4 py-3">Job Title</th>
                          <th className="px-4 py-3">Email</th>
                          <th className="px-4 py-3">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {(employeesQuery.data?.items ?? []).map((emp) => (
                          <tr key={emp.id} className="hover:bg-slate-800/30">
                            <td className="px-4 py-3 font-mono text-cyan-300">
                              {emp.employee_code}
                            </td>
                            <td className="px-4 py-3 font-medium text-slate-100">
                              {emp.first_name} {emp.last_name}
                            </td>
                            <td className="px-4 py-3 text-slate-300">{emp.job_title}</td>
                            <td className="px-4 py-3 font-mono text-slate-400">{emp.email}</td>
                            <td className="px-4 py-3">
                              <Badge variant="success">{emp.employment_status}</Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {employeesQuery.data && employeesQuery.data.meta.total_pages > 1 && (
                    <div className="flex items-center justify-between border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
                      <span>
                        Page {employeesQuery.data.meta.page} of{" "}
                        {employeesQuery.data.meta.total_pages}
                      </span>
                      <div className="flex gap-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={employeePage <= 1}
                          onClick={() => setEmployeePage((p) => p - 1)}
                        >
                          Previous
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={employeePage >= employeesQuery.data.meta.total_pages}
                          onClick={() => setEmployeePage((p) => p + 1)}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* TAB 5: Users & RBAC Roles */}
      {activeTab === "rbac" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>RBAC Roles &amp; Scope Levels</CardTitle>
              <CardDescription>
                Company, branch, and warehouse-scoped role definitions.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(rolesQuery.data ?? []).map((role) => (
                <div
                  key={role.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-100">{role.name}</span>
                    <Badge variant="accent">{role.scope_level}</Badge>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-cyan-300">
                    {role.code} · {role.permission_codes.length} permissions
                  </p>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>System Users</CardTitle>
              <CardDescription>
                Authenticated accounts with Argon2 password protection.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(usersQuery.data?.items ?? []).map((acct) => (
                <div
                  key={acct.id}
                  className="rounded-lg border border-slate-800 bg-navy-950/60 p-3 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-100">{acct.full_name}</span>
                    <Badge variant={acct.is_active ? "success" : "danger"}>
                      {acct.is_active ? "Active" : "Disabled"}
                    </Badge>
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-400">{acct.email}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {acct.role_assignments.map((ra) => (
                      <Badge key={ra.id} variant="neutral">
                        {ra.role_code} ({ra.scope_level})
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {/* TAB 6: Immutable Audit Trail */}
      {activeTab === "audit" && (
        <Card>
          <CardHeader className="flex-row items-center justify-between gap-4">
            <div>
              <CardTitle>Immutable Enterprise Audit Log</CardTitle>
              <CardDescription>
                Append-only compliance ledger recording authentication, RBAC, and entity changes.
              </CardDescription>
            </div>
            <input
              value={auditActionFilter}
              onChange={(e) => setAuditActionFilter(e.target.value)}
              placeholder="Filter action (e.g. LOGIN, CREATE)"
              className="w-60 rounded-lg border border-slate-700 bg-navy-950 px-3 py-1.5 text-xs text-slate-100"
            />
          </CardHeader>
          <CardContent className="p-0">
            {auditQuery.isLoading ? (
              <div className="p-4">
                <LoadingState label="Loading immutable audit trail..." />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-navy-950/60 uppercase text-slate-400">
                    <tr>
                      <th className="px-4 py-3">Timestamp (UTC)</th>
                      <th className="px-4 py-3">Action</th>
                      <th className="px-4 py-3">Entity</th>
                      <th className="px-4 py-3">Actor</th>
                      <th className="px-4 py-3">Request ID</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(auditQuery.data?.items ?? []).map((log) => (
                      <tr key={log.id} className="hover:bg-slate-800/30">
                        <td className="px-4 py-3 font-mono text-slate-400">
                          {new Date(log.created_at).toISOString()}
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant="accent">{log.action}</Badge>
                        </td>
                        <td className="px-4 py-3 font-mono text-slate-200">
                          {log.entity_type}
                        </td>
                        <td className="px-4 py-3 text-slate-300">
                          {log.actor_email || "system"}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                          {log.request_id || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
