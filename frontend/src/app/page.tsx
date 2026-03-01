"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Cookies from "js-cookie";
import {
  ArrowRight,
  BookOpen,
  BrainCircuit,
  ClipboardList,
  Layers,
  GitBranch,
  Sparkles,
} from "lucide-react";
import { AnimatedBackground } from "@/components/animated-background";

const FEATURES = [
  {
    icon: Layers,
    title: "Smart Flashcards",
    desc: "Upload your course material and get AI-generated flashcards instantly.",
    grad: "from-indigo-500 to-indigo-400",
    glow: "hover:shadow-indigo-500/20",
    border: "hover:border-indigo-500/30",
  },
  {
    icon: BookOpen,
    title: "Course Summaries",
    desc: "Get concise, accurate summaries of any document or lecture notes.",
    grad: "from-violet-500 to-violet-400",
    glow: "hover:shadow-violet-500/20",
    border: "hover:border-violet-500/30",
  },
  {
    icon: ClipboardList,
    title: "Adaptive Exams",
    desc: "Take exams that adapt to your weak points and help you improve faster.",
    grad: "from-teal-500 to-teal-400",
    glow: "hover:shadow-teal-500/20",
    border: "hover:border-teal-500/30",
  },
  {
    icon: BrainCircuit,
    title: "AI Summaries",
    desc: "Chapter-by-chapter AI summaries with key points extracted automatically.",
    grad: "from-indigo-500 to-indigo-400",
    glow: "hover:shadow-indigo-500/20",
    border: "hover:border-indigo-500/30",
  },
  {
    icon: GitBranch,
    title: "Knowledge Graph",
    desc: "Visualise how concepts in your courses connect to each other.",
    grad: "from-violet-500 to-violet-400",
    glow: "hover:shadow-violet-500/20",
    border: "hover:border-violet-500/30",
  },
  {
    icon: Sparkles,
    title: "Semantic Search",
    desc: "Ask questions in natural language and find relevant passages instantly.",
    grad: "from-teal-500 to-teal-400",
    glow: "hover:shadow-teal-500/20",
    border: "hover:border-teal-500/30",
  },
];

export default function HomePage() {
  const [isLoggedIn, setIsLoggedIn] = useState(false);

  useEffect(() => {
    const syncAuthState = () => {
      setIsLoggedIn(Boolean(Cookies.get("access_token")));
    };

    syncAuthState();
    window.addEventListener("focus", syncAuthState);
    return () => window.removeEventListener("focus", syncAuthState);
  }, []);

  return (
    <div className="min-h-screen relative" style={{ background: "#0a0a18" }}>
      <AnimatedBackground />

      {/* Mesh blobs */}
      <div className="pointer-events-none fixed inset-0 z-[1] overflow-hidden">
        <div className="absolute top-[-15%] right-[-10%] h-[600px] w-[600px] rounded-full bg-indigo-600/15 blur-[140px]" />
        <div className="absolute bottom-[-10%] left-[-8%] h-[500px] w-[500px] rounded-full bg-violet-600/15 blur-[140px]" />
        <div className="absolute top-[55%] left-[40%] h-[400px] w-[400px] rounded-full bg-teal-600/10 blur-[120px]" />
      </div>

      {/* Dot grid */}
      <div
        className="pointer-events-none fixed inset-0 z-[1]"
        style={{
          backgroundImage: "radial-gradient(rgba(255,255,255,0.04) 1px, transparent 1px)",
          backgroundSize: "40px 40px",
        }}
      />

      {/* ── Nav ── */}
      <nav
        className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl"
        style={{ background: "rgba(10,10,24,0.7)" }}
      >
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
              <BrainCircuit className="h-4.5 w-4.5 text-white" />
            </div>
            <span className="font-bold text-xl tracking-tight text-white">
              Learn<span className="text-violet-400">ova</span>
            </span>
          </div>
          <div className="flex items-center gap-3">
            {isLoggedIn ? (
              <>
                <span
                  className="text-sm font-medium text-teal-300 px-3 py-1.5 rounded-xl border border-teal-500/30 inline-flex items-center gap-2"
                  style={{ background: "rgba(20,184,166,0.10)" }}
                >
                  <span className="h-2 w-2 rounded-full bg-teal-400" />
                  Logged in
                </span>
                <Link
                  href="/dashboard"
                  className="text-sm font-semibold text-white px-4 py-2 rounded-xl transition-all hover:-translate-y-0.5 hover:shadow-xl hover:shadow-indigo-500/30"
                  style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
                >
                  Open Dashboard
                </Link>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  className="text-sm font-medium text-white/60 hover:text-white/90 px-4 py-2 rounded-xl border border-white/10 hover:border-white/20 transition-all"
                  style={{ background: "rgba(255,255,255,0.04)" }}
                >
                  Sign In
                </Link>
                <Link
                  href="/register"
                  className="text-sm font-semibold text-white px-4 py-2 rounded-xl transition-all hover:-translate-y-0.5 hover:shadow-xl hover:shadow-indigo-500/30"
                  style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
                >
                  Get Started
                </Link>
              </>
            )}
          </div>
        </div>
      </nav>

      <main className="relative z-10">

        {/* ── Hero ── */}
        <section className="max-w-4xl mx-auto px-4 pt-28 pb-24 text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-teal-500/30 mb-8"
            style={{ background: "rgba(20,184,166,0.08)" }}>
            <Sparkles className="h-3.5 w-3.5 text-teal-400" />
            <span className="text-xs font-semibold text-teal-400 uppercase tracking-widest">AI-Powered Learning</span>
          </div>

          <h1 className="text-5xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight text-white leading-[1.1] mb-6">
            Study smarter with{" "}
            <span className="bg-gradient-to-r from-indigo-400 via-violet-400 to-teal-400 bg-clip-text text-transparent">
              Learnova
            </span>
          </h1>

          <p className="text-lg sm:text-xl text-white/50 max-w-2xl mx-auto mb-10 leading-relaxed">
            Upload your courses and let AI create personalised flashcards,
            chapter summaries, and adaptive exams — built to accelerate your learning.
          </p>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/register"
              className="flex items-center gap-2 px-8 py-3.5 rounded-2xl font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-500/30 text-base"
              style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
            >
              Start for Free
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="flex items-center gap-2 px-8 py-3.5 rounded-2xl font-semibold text-white/70 hover:text-white border border-white/10 hover:border-white/20 transition-all text-base"
              style={{ background: "rgba(255,255,255,0.04)" }}
            >
              Sign In
            </Link>
          </div>
        </section>

        {/* ── Features ── */}
        <section className="max-w-6xl mx-auto px-4 pb-32">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
              Everything you need to{" "}
              <span className="bg-gradient-to-r from-indigo-400 to-violet-400 bg-clip-text text-transparent">
                ace your studies
              </span>
            </h2>
            <p className="text-white/40 mt-3 text-base max-w-xl mx-auto">
              Six powerful AI tools, all in one workspace.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className={`group rounded-2xl border border-white/10 ${f.border} p-6 transition-all duration-200 hover:-translate-y-1 hover:shadow-2xl ${f.glow} backdrop-blur-xl`}
                style={{ background: "rgba(255,255,255,0.04)" }}
              >
                <div className={`h-11 w-11 rounded-xl bg-gradient-to-br ${f.grad} flex items-center justify-center mb-4 shadow-lg group-hover:scale-110 transition-transform`}>
                  <f.icon className="h-5 w-5 text-white" />
                </div>
                <h3 className="text-base font-semibold text-white/90 mb-1.5">{f.title}</h3>
                <p className="text-sm text-white/40 leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ── CTA banner ── */}
        <section className="max-w-6xl mx-auto px-4 pb-24">
          <div
            className="relative overflow-hidden rounded-3xl border border-white/10 p-10 sm:p-14 text-center"
            style={{ background: "rgba(255,255,255,0.04)", backdropFilter: "blur(24px)" }}
          >
            <div className="absolute inset-0 bg-gradient-to-br from-indigo-600/20 via-violet-600/10 to-teal-600/10 rounded-3xl" />
            <div className="absolute -top-20 -right-20 h-64 w-64 rounded-full bg-indigo-500/20 blur-3xl" />
            <div className="absolute -bottom-20 -left-20 h-64 w-64 rounded-full bg-violet-500/15 blur-3xl" />
            <div className="relative z-10">
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight mb-4">
                Ready to learn faster?
              </h2>
              <p className="text-white/50 text-lg mb-8 max-w-xl mx-auto">
                Join students already using Learnova to turn their PDFs into powerful study tools.
              </p>
              <Link
                href="/register"
                className="inline-flex items-center gap-2 px-8 py-3.5 rounded-2xl font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-500/30 text-base"
                style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
              >
                Create Free Account
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </section>

        {/* ── Footer ── */}
        <footer className="border-t border-white/8 py-8">
          <div className="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <div className="h-6 w-6 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center">
                <BrainCircuit className="h-3.5 w-3.5 text-white" />
              </div>
              <span className="font-bold text-sm text-white/70">
                Learn<span className="text-violet-400">ova</span>
              </span>
            </div>
            <p className="text-xs text-white/30">© 2026 Learnova. AI-Powered Education.</p>
          </div>
        </footer>

      </main>
    </div>
  );
}

