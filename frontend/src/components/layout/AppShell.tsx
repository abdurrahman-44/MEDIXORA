import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { LogOut, Menu, ShieldCheck, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NAVIGATION_SECTIONS } from "@/config/navigation";
import { useAuth } from "@/context/AuthContext";
import { systemApi } from "@/lib/api";
import { cn } from "@/lib/utils";

export function AppShell() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const healthQuery = useQuery({
    queryKey: ["system", "health"],
    queryFn: systemApi.getHealth,
    retry: 1,
    refetchInterval: 30_000,
  });

  const handleLogout = async () => {
    await logout(false);
    navigate("/login", { replace: true });
  };

  const apiBadge = healthQuery.isLoading ? (
    <Badge variant="neutral">API Checking...</Badge>
  ) : healthQuery.isError ? (
    <Badge variant="danger">API Offline</Badge>
  ) : (
    <Badge variant="success">
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
      API Online · v{healthQuery.data?.version}
    </Badge>
  );

  const scopeLabel = user?.has_company_scope
    ? "Company-Wide Scope"
    : user?.allowed_warehouse_ids.length
      ? `Warehouse Scope (${user.allowed_warehouse_ids.length})`
      : `Branch Scope (${user?.allowed_branch_ids.length ?? 0})`;

  const sidebarNav = (
    <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4" aria-label="Primary Navigation">
      {NAVIGATION_SECTIONS.map((section) => (
        <div key={section.title}>
          <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            {section.title}
          </p>
          <ul className="mt-2 space-y-1">
            {section.items.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.id}>
                  <NavLink
                    to={item.path}
                    end={item.path === "/"}
                    onClick={() => setMobileMenuOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "group flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors",
                        isActive
                          ? "bg-teal-500/15 text-teal-200 ring-1 ring-teal-500/30"
                          : "text-slate-300 hover:bg-slate-800/60 hover:text-slate-100"
                      )
                    }
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className="h-4 w-4 shrink-0 text-teal-400/80" />
                      <span className="truncate">{item.label}</span>
                    </span>
                    <span className="font-mono text-[10px] text-slate-500">
                      P{item.phase}
                    </span>
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-navy-950 text-slate-100">
      <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-800/80 bg-navy-900/90 lg:flex">
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-5">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-teal-400 to-cyan-500 font-bold text-navy-950">
              M
            </div>
            <div>
              <div className="text-sm font-bold tracking-wide text-slate-100">
                MEDIXORA
              </div>
              <div className="text-[11px] text-slate-400">Pharmaceutical ERP</div>
            </div>
          </Link>
        </div>
        {sidebarNav}
        <div className="border-t border-slate-800/80 p-4">
          <div className="rounded-lg border border-slate-800 bg-navy-950/70 p-3 text-xs">
            <div className="flex items-center gap-2 font-medium text-teal-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              {scopeLabel}
            </div>
            <p className="mt-1 truncate text-[11px] text-slate-400">
              {user?.full_name} · {user?.roles.join(", ") || "Standard User"}
            </p>
          </div>
        </div>
      </aside>

      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 flex-col border-r border-slate-800 bg-navy-900">
            <div className="flex h-16 items-center justify-between border-b border-slate-800 px-5">
              <span className="text-sm font-bold tracking-wide text-slate-100">
                MEDIXORA
              </span>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            {sidebarNav}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-800/80 bg-navy-900/80 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Open navigation menu"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </Button>
            <div>
              <p className="text-xs font-medium text-slate-400">
                Enterprise Command Workspace
              </p>
              <p className="text-sm font-semibold text-slate-100">
                MEDIXORA Pharmaceutical ERP
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {apiBadge}
            <Badge variant="accent" className="hidden md:inline-flex">
              v1.0 · All 15 Modules
            </Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void handleLogout()}
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
