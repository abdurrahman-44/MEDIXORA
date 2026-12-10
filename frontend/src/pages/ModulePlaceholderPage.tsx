import { Link } from "react-router-dom";
import { ArrowLeft, CalendarClock } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { NavItem } from "@/config/navigation";

export function ModulePlaceholderPage({ item }: { item: NavItem }) {
  const Icon = item.icon;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 p-2.5 text-teal-300">
            <Icon className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-slate-100">
                {item.label}
              </h1>
              <Badge variant="accent">Phase {item.phase}</Badge>
            </div>
            <p className="mt-0.5 text-sm text-slate-400">{item.description}</p>
          </div>
        </div>
        <Button asChild variant="secondary" size="sm">
          <Link to="/">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to System Overview
          </Link>
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-cyan-400" />
            Scheduled for Phase {item.phase} Implementation
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm text-slate-300">
          <p>
            This workspace is reserved for the <strong>{item.label}</strong> module. In
            accordance with MEDIXORA engineering standards, no placeholder metrics or simulated
            data are displayed before its PostgreSQL schema, Alembic migrations, RBAC policies,
            and REST endpoints are implemented in Phase {item.phase}.
          </p>
          <p className="text-xs text-slate-400">
            Backend namespace provisioned at{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-cyan-300">
              backend/app/modules/{item.id}
            </code>
            .
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
