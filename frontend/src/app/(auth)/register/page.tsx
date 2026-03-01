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
import { AnimatedBackground } from "@/components/animated-background";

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
    <div className="relative min-h-screen flex items-center justify-center overflow-hidden bg-[#0d0d1a]">
      <AnimatedBackground />

      {/* Gradient meshes */}
      <div className="pointer-events-none absolute inset-0 z-[1]">
        <div className="absolute top-[-15%] right-[-10%] h-[500px] w-[500px] rounded-full bg-violet-600/20 blur-[120px]" />
        <div className="absolute bottom-[-15%] left-[-10%] h-[500px] w-[500px] rounded-full bg-indigo-600/20 blur-[120px]" />
      </div>

      {/* Glass card */}
      <div className="relative z-10 w-full max-w-md mx-4 my-8">
        <div className="rounded-3xl border border-white/10 backdrop-blur-2xl shadow-2xl shadow-black/40 p-8 sm:p-10" style={{ background: "rgba(255,255,255,0.05)" }}>

          {/* Logo */}
          <div className="flex flex-col items-center mb-7">
            <div className="relative mb-3">
              <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
                <BrainCircuit className="h-7 w-7 text-white" />
              </div>
              <div className="absolute inset-0 rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 blur-xl opacity-40 -z-10" />
            </div>
            <div className="text-xl font-extrabold tracking-tight text-white">
              Learn<span className="text-violet-400">ova</span>
            </div>
          </div>

          <div className="mb-6 text-center">
            <h2 className="text-xl font-bold text-white">Create your account</h2>
            <p className="text-sm text-white/50 mt-1">Start your AI-powered learning journey</p>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-red-500/20 text-red-300 text-sm px-4 py-3 text-center" style={{ background: "rgba(239,68,68,0.1)" }}>
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
            <div className="space-y-1.5">
              <Label htmlFor="full_name" className="text-white/60 text-xs font-semibold uppercase tracking-wider">Full Name</Label>
              <div className="relative">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30" />
                <Input id="full_name" placeholder="John Doe" className="pl-10 h-11 border-white/10 text-white placeholder:text-white/20 focus:border-indigo-500/50 rounded-xl" style={{ background: "rgba(255,255,255,0.07)" }} {...register("full_name")} />
              </div>
              {errors.full_name && <p className="text-red-400 text-xs mt-1">{errors.full_name.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="username" className="text-white/60 text-xs font-semibold uppercase tracking-wider">Username</Label>
              <div className="relative">
                <AtSign className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30" />
                <Input id="username" placeholder="johndoe" className="pl-10 h-11 border-white/10 text-white placeholder:text-white/20 focus:border-indigo-500/50 rounded-xl" style={{ background: "rgba(255,255,255,0.07)" }} {...register("username")} />
              </div>
              {errors.username && <p className="text-red-400 text-xs mt-1">{errors.username.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email" className="text-white/60 text-xs font-semibold uppercase tracking-wider">Email</Label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30" />
                <Input id="email" type="email" placeholder="you@example.com" className="pl-10 h-11 border-white/10 text-white placeholder:text-white/20 focus:border-indigo-500/50 rounded-xl" style={{ background: "rgba(255,255,255,0.07)" }} {...register("email")} />
              </div>
              {errors.email && <p className="text-red-400 text-xs mt-1">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password" className="text-white/60 text-xs font-semibold uppercase tracking-wider">Password</Label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30" />
                <Input id="password" type="password" placeholder="Min. 8 characters" className="pl-10 h-11 border-white/10 text-white placeholder:text-white/20 focus:border-indigo-500/50 rounded-xl" style={{ background: "rgba(255,255,255,0.07)" }} {...register("password")} />
              </div>
              {errors.password && <p className="text-red-400 text-xs mt-1">{errors.password.message}</p>}
            </div>

            <Button
              type="submit"
              className="w-full h-12 mt-1 rounded-xl font-semibold text-white bg-gradient-to-r from-indigo-500 to-violet-600 hover:from-indigo-400 hover:to-violet-500 shadow-lg shadow-indigo-500/25 hover:shadow-indigo-500/40 hover:-translate-y-0.5 transition-all flex items-center justify-center gap-2 border-0"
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
            <div className="flex-1 border-t border-white/10" />
            <span className="text-xs text-white/30">Already have an account?</span>
            <div className="flex-1 border-t border-white/10" />
          </div>

          <Link
            href="/login"
            className="flex items-center justify-center gap-2 w-full h-11 rounded-xl border border-white/10 text-white/60 hover:text-white hover:border-white/20 text-sm font-medium transition-all"
            style={{ background: "rgba(255,255,255,0.03)" }}
          >
            Sign in instead <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <p className="text-center text-xs text-white/20 mt-6">
          © {new Date().getFullYear()} Learnova — AI-powered education
        </p>
      </div>
    </div>
  );
}
