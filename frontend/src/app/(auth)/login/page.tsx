"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Cookies from "js-cookie";
import { BrainCircuit, Loader2, Mail, Lock, Eye, EyeOff, ArrowRight } from "lucide-react";
import { studyPanelClass, studyPrimaryButtonClass, studySecondaryButtonClass } from "@/components/study-shell";
import { cn } from "@/lib/utils";

import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const loginSchema = z.object({
  email: z.string().email("Invalid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginFormData = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormData>({ resolver: zodResolver(loginSchema) });

  async function onSubmit(data: LoginFormData) {
    setError(null);
    try {
      const res = await authApi.login(data);
      Cookies.set("access_token", res.data.access_token, { expires: 1 });
      Cookies.set("refresh_token", res.data.refresh_token, { expires: 7 });
      router.push("/dashboard");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail ?? "Invalid email or password. Please try again.");
    }
  }

  return (
    <div className="relative min-h-screen flex flex-col items-center justify-center overflow-hidden text-study-cream">
      {/* Glass card */}
      <div className="relative z-10 w-full max-w-md mx-4">
        <div className={cn("rounded-3xl p-8 sm:p-10 shadow-2xl shadow-black/40", studyPanelClass())}>

          {/* Logo */}
          <div className="flex flex-col items-center mb-8">
            <div className="relative mb-4">
              <div className="h-16 w-16 rounded-2xl bg-gradient-to-br from-teal-400 to-emerald-600 flex items-center justify-center border border-white/10 shadow-lg shadow-teal-500/25">
                <BrainCircuit className="h-8 w-8 text-study-ink" />
              </div>
              <div className="absolute inset-0 rounded-2xl bg-gradient-to-br from-teal-400 to-emerald-600 blur-xl opacity-35 -z-10" />
            </div>
            <div className="text-2xl font-study-display font-extrabold tracking-tight text-study-cream">
              Learn<span className="text-study-plum">ova</span>
            </div>
            <p className="text-xs text-study-cream-muted mt-1 tracking-wider uppercase">AI-powered education</p>
          </div>

          {/* Heading */}
          <div className="mb-6 text-center">
            <h2 className="text-xl font-study-display font-bold text-study-cream">Welcome back</h2>
            <p className="text-sm text-study-cream-muted mt-1">Sign in to continue your learning journey</p>
          </div>

          {/* Error banner */}
          {error && (
            <div className="mb-5 rounded-xl border border-red-500/20 text-red-300 text-sm px-4 py-3 text-center" style={{ background: "rgba(239,68,68,0.1)" }}>
              {error}
            </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="email" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">
                Email
              </Label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input
                  id="email"
                  type="email"
                  placeholder="you@example.com"
                  autoComplete="email"
                  className="pl-10 h-12 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50"
                  {...register("email")}
                />
              </div>
              {errors.email && <p className="text-red-400 text-xs mt-1">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">
                Password
              </Label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  placeholder="••••••••"
                  autoComplete="current-password"
                  className="pl-10 pr-11 h-12 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((p) => !p)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-study-cream-muted hover:text-study-cream transition-colors"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && <p className="text-red-400 text-xs mt-1">{errors.password.message}</p>}
            </div>

            <Button
              type="submit"
              className={cn(studyPrimaryButtonClass(isSubmitting), "w-full h-12 mt-2 border-0 shadow-lg")}
              disabled={isSubmitting}
            >
              {isSubmitting ? (
                <><Loader2 className="h-4 w-4 animate-spin" />Signing in…</>
              ) : (
                <>Sign In <ArrowRight className="h-4 w-4" /></>
              )}
            </Button>
          </form>

          {/* Divider */}
          <div className="relative my-6 flex items-center gap-3">
            <div className="flex-1 border-t border-study-border" />
            <span className="text-xs text-study-cream-muted">New to Learnova?</span>
            <div className="flex-1 border-t border-study-border" />
          </div>

          {/* Register link */}
          <Link
            href="/register"
            className={cn(studySecondaryButtonClass(), "w-full h-11 justify-center text-sm")}
          >
            Create a free account <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <p className="relative z-10 text-center text-xs text-study-cream-muted/80 mt-6">
          © {new Date().getFullYear()} Learnova — AI-powered education
        </p>
      </div>
    </div>
  );
}
