import { useState } from "react";
import { useForm } from "react-hook-form";
import { useLocation, useNavigate } from "react-router-dom";
import { zodResolver } from "@hookform/resolvers/zod";
import { Lock, ShieldCheck } from "lucide-react";
import { z } from "zod";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { ApiClientError } from "@/lib/api";

const loginSchema = z.object({
  identifier: z.string().min(3, "Enter your enterprise email or username"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [serverError, setServerError] = useState<string | null>(null);

  const from =
    (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || "/";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      await login(values.identifier, values.password);
      navigate(from, { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
      } else {
        setServerError("Unable to reach authentication service. Ensure FastAPI is running.");
      }
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-teal-400 to-cyan-500 text-lg font-bold text-navy-950 shadow-glass">
            M
          </div>
          <h1 className="mt-4 text-2xl font-bold tracking-tight text-slate-100">
            MEDIXORA Enterprise ERP
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Pharmaceutical Manufacturing, Supply Chain, QA &amp; Pharmacy Platform
          </p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Sign In to Workspace</CardTitle>
              <Badge variant="accent">
                <ShieldCheck className="h-3 w-3" />
                Argon2 + JWT
              </Badge>
            </div>
            <CardDescription>
              Access is enforced by company, branch, and warehouse RBAC policies.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              {serverError && (
                <div
                  role="alert"
                  className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
                >
                  {serverError}
                </div>
              )}

              <div>
                <label
                  htmlFor="identifier"
                  className="block text-xs font-medium text-slate-300"
                >
                  Email or Username
                </label>
                <input
                  id="identifier"
                  type="text"
                  autoComplete="username"
                  placeholder="admin@medixora-demo.example"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-navy-950/90 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-teal-400 focus:outline-none focus:ring-1 focus:ring-teal-400"
                  {...register("identifier")}
                />
                {errors.identifier && (
                  <p className="mt-1 text-xs text-rose-300">{errors.identifier.message}</p>
                )}
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="block text-xs font-medium text-slate-300"
                >
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  className="mt-1.5 w-full rounded-lg border border-slate-700 bg-navy-950/90 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-teal-400 focus:outline-none focus:ring-1 focus:ring-teal-400"
                  {...register("password")}
                />
                {errors.password && (
                  <p className="mt-1 text-xs text-rose-300">{errors.password.message}</p>
                )}
              </div>

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                <Lock className="h-4 w-4" />
                {isSubmitting ? "Authenticating..." : "Sign In"}
              </Button>
            </form>

            <div className="mt-5 rounded-lg border border-slate-800 bg-navy-950/70 p-3 text-xs text-slate-400">
              <p className="font-medium text-slate-300">Local Development Seed</p>
              <p className="mt-1">
                Seed fictional demo accounts locally via{" "}
                <code className="font-mono text-cyan-300">
                  python -m app.seeds.seed_phase2
                </code>{" "}
                (disabled in production).
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
