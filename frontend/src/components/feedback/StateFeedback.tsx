import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function LoadingState({ label = "Loading enterprise data..." }: { label?: string }) {
  return (
    <Card>
      <CardContent className="space-y-4">
        <div className="flex items-center gap-3 text-xs text-slate-400">
          <span className="h-2 w-2 animate-ping rounded-full bg-teal-400" />
          <span>{label}</span>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
        <Skeleton className="h-44 w-full" />
      </CardContent>
    </Card>
  );
}

export function ErrorState({
  title = "Unable to reach MEDIXORA API",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Card className="border-rose-500/30">
      <CardContent className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-rose-300">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-rose-200">{title}</h3>
            <p className="mt-1 text-xs text-slate-400">{message}</p>
          </div>
        </div>
        {onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <Card>
      <CardContent className="flex flex-col items-center justify-center py-12 text-center">
        <div className="rounded-full border border-slate-700 bg-slate-800/70 p-3 text-slate-400">
          <Inbox className="h-6 w-6" />
        </div>
        <h3 className="mt-4 text-sm font-semibold text-slate-200">{title}</h3>
        <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
      </CardContent>
    </Card>
  );
}
