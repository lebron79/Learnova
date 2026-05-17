"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Cookies from "js-cookie";
import { BrainCircuit, Loader2, User, AtSign, Mail, Lock, ArrowRight } from "lucide-react";

import { authApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { studyPanelClass, studyPrimaryButtonClass, studySecondaryButtonClass } from "@/components/study-shell";
import { cn } from "@/lib/utils";

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  username: z
    .string()
    .min(3, "Username must be at least 3 characters")
    .max(50)
    .regex(/^[a-zA-Z0-9_-]+$/, "Only letters, numbers, _ and - are allowed"),
  email: z.string().email("Invalid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type RegisterFormData = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormData>({ resolver: zodResolver(registerSchema) });

  async function onSubmit(data: RegisterFormData) {
    setError(null);
    try {
      await authApi.register(data);
      const loginRes = await authApi.login({ email: data.email, password: data.password });
      Cookies.set("access_token", loginRes.data.access_token, { expires: 1 });
      Cookies.set("refresh_token", loginRes.data.refresh_token, { expires: 7 });
      router.push("/dashboard");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail ?? "An error occurred. Please try again.");
    }
  }

  return (
    <div className="relative min-h-screen flex flex-col items-center justify-center overflow-hidden text-study-cream py-8">
      {/* Glass card */}
      <div className="relative z-10 w-full max-w-md mx-4 my-8">
        <div className={cn("rounded-3xl p-8 sm:p-10 shadow-2xl shadow-black/40", studyPanelClass())}>

          {/* Logo */}
          <div className="flex flex-col items-center mb-7">
            <div className="relative mb-3">
              <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-teal-400 to-emerald-600 flex items-center justify-center border border-white/10 shadow-lg shadow-teal-500/25">
                <BrainCircuit className="h-7 w-7 text-study-ink" />
              </div>
              <div className="absolute inset-0 rounded-2xl bg-gradient-to-br from-teal-400 to-emerald-600 blur-xl opacity-35 -z-10" />
            </div>
            <div className="text-xl font-study-display font-extrabold tracking-tight text-study-cream">
              Learn<span className="text-study-plum">ova</span>
            </div>
          </div>

          <div className="mb-6 text-center">
            <h2 className="text-xl font-study-display font-bold text-study-cream">Create your account</h2>
            <p className="text-sm text-study-cream-muted mt-1">Start your AI-powered learning journey</p>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-red-500/20 text-red-300 text-sm px-4 py-3 text-center" style={{ background: "rgba(239,68,68,0.1)" }}>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
            <div className="space-y-1.5">
              <Label htmlFor="full_name" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">Full Name</Label>
              <div className="relative">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input id="full_name" placeholder="John Doe" className="pl-10 h-11 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50" {...register("full_name")} />
              </div>
              {errors.full_name && <p className="text-red-400 text-xs mt-1">{errors.full_name.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="username" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">Username</Label>
              <div className="relative">
                <AtSign className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input id="username" placeholder="johndoe" className="pl-10 h-11 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50" {...register("username")} />
              </div>
              {errors.username && <p className="text-red-400 text-xs mt-1">{errors.username.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">Email</Label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input id="email" type="email" placeholder="you@example.com" className="pl-10 h-11 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50" {...register("email")} />
              </div>
              {errors.email && <p className="text-red-400 text-xs mt-1">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password" className="text-study-cream-muted text-xs font-semibold uppercase tracking-wider">Password</Label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-study-cream-muted" />
                <Input id="password" type="password" placeholder="Min. 8 characters" className="pl-10 h-11 rounded-xl border-study-border bg-study-paper/90 text-study-cream placeholder:text-study-cream-muted/50 focus-visible:ring-study-sage/30 focus-visible:border-study-sage/50" {...register("password")} />
              </div>
              {errors.password && <p className="text-red-400 text-xs mt-1">{errors.password.message}</p>}
            </div>

            <Button
              type="submit"
              className={cn(studyPrimaryButtonClass(isSubmitting), "w-full h-12 mt-1 border-0 shadow-lg")}
              disabled={isSubmitting}
            >
              {isSubmitting ? (
                <><Loader2 className="h-4 w-4 animate-spin" />Creating account…</>
              ) : (
                <>Create Account <ArrowRight className="h-4 w-4" /></>
              )}
            </Button>
          </form>

          <div className="relative my-5 flex items-center gap-3">
            <div className="flex-1 border-t border-study-border" />
            <span className="text-xs text-study-cream-muted">Already have an account?</span>
            <div className="flex-1 border-t border-study-border" />
          </div>

          <Link href="/login" className={cn(studySecondaryButtonClass(), "w-full h-11 justify-center text-sm")}>
            Sign in instead <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <p className="relative z-10 text-center text-xs text-study-cream-muted/80 mt-6">
          © {new Date().getFullYear()} Learnova — AI-powered education
        </p>
      </div>
    </div>
  );
}
