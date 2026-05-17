"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Cookies from "js-cookie";
import { cn } from "@/lib/utils";
import {
  ArrowRight,
  BookOpen,
  BrainCircuit,
  ClipboardList,
  Layers,
  GitBranch,
  Sparkles,
} from "lucide-react";
import { studyPanelClass, studyPrimaryButtonClass, studySecondaryButtonClass } from "@/components/study-shell";

const FEATURES = [
  {
    icon: Layers,
    title: "Smart Flashcards",
    desc: "Upload your course material and get AI-generated flashcards instantly.",
    grad: "from-teal-400 to-emerald-500",
    glow: "hover:shadow-teal-500/20",
    border: "hover:border-teal-500/35",
  },
  {
    icon: BookOpen,
    title: "Course Summaries",
    desc: "Get concise, accurate summaries of any document or lecture notes.",
    grad: "from-study-plum to-violet-500",
    glow: "hover:shadow-violet-500/15",
    border: "hover:border-study-plum/35",
  },
  {
    icon: ClipboardList,
    title: "Adaptive Exams",
    desc: "Take exams that adapt to your weak points and help you improve faster.",
    grad: "from-amber-500 to-orange-500",
    glow: "hover:shadow-amber-500/20",
    border: "hover:border-amber-500/40",
  },
  {
    icon: BrainCircuit,
    title: "AI Summaries",
    desc: "Chapter-by-chapter AI summaries with key points extracted automatically.",
    grad: "from-teal-500 to-cyan-500",
    glow: "hover:shadow-cyan-500/15",
    border: "hover:border-cyan-500/30",
  },
  {
    icon: GitBranch,
    title: "Knowledge Graph",
    desc: "Visualise how concepts in your courses connect to each other.",
    grad: "from-study-plum to-indigo-500",
    glow: "hover:shadow-indigo-500/15",
    border: "hover:border-indigo-500/30",
  },
  {
    icon: Sparkles,
    title: "Semantic Search",
    desc: "Ask questions in natural language and find relevant passages instantly.",
    grad: "from-emerald-400 to-teal-500",
    glow: "hover:shadow-emerald-500/20",
    border: "hover:border-emerald-500/30",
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
    <>
      <nav className="sticky top-0 z-30 border-b border-study-border/80 backdrop-blur-2xl study-header-surface">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-teal-400 to-emerald-600 flex items-center justify-center border border-white/10 shadow-lg shadow-teal-500/20">
              <BrainCircuit className="h-4 w-4 text-study-ink" />
            </div>
            <span className="font-study-display font-bold text-xl tracking-tight text-study-cream">
              Learn<span className="text-study-plum">ova</span>
            </span>
          </div>
          <div className="flex items-center gap-3">
            {isLoggedIn ? (
              <>
                <span className="text-sm font-medium text-teal-100 px-3 py-1.5 rounded-xl border border-teal-400/35 inline-flex items-center gap-2 bg-teal-500/15">
                  <span className="h-2 w-2 rounded-full bg-teal-400 shadow-[0_0_10px_rgba(45,212,191,0.65)]" />
                  Logged in
                </span>
                <Link href="/dashboard" className={cn("text-sm", studyPrimaryButtonClass())}>
                  Open Dashboard
                </Link>
              </>
            ) : (
              <>
                <Link href="/login" className={cn("text-sm", studySecondaryButtonClass())}>
                  Sign In
                </Link>
                <Link href="/register" className={cn("text-sm", studyPrimaryButtonClass())}>
                  Get Started
                </Link>
              </>
            )}
          </div>
        </div>
      </nav>

      <main className="relative z-10">
        <section className="max-w-4xl mx-auto px-4 pt-28 pb-24 text-center">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-study-sage/35 mb-8 bg-study-sage/10">
            <Sparkles className="h-3.5 w-3.5 text-study-sage" />
            <span className="text-xs font-semibold text-study-sage uppercase tracking-widest">AI-Powered Learning</span>
          </div>

          <h1 className="text-5xl sm:text-6xl lg:text-7xl font-study-display font-extrabold tracking-tight text-study-cream leading-[1.1] mb-6">
            Study smarter with{" "}
            <span className="bg-gradient-to-r from-teal-300/95 via-study-plum to-amber-200/90 bg-clip-text text-transparent">
              Learnova
            </span>
          </h1>

          <p className="text-lg sm:text-xl text-study-cream-muted max-w-2xl mx-auto mb-10 leading-relaxed">
            Upload your courses and let AI create personalised flashcards,
            chapter summaries, and adaptive exams — built to accelerate your learning.
          </p>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/register"
              className={cn(studyPrimaryButtonClass(), "gap-2 px-8 py-3.5 rounded-2xl text-base")}
            >
              Start for Free
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className={cn(studySecondaryButtonClass(), "gap-2 px-8 py-3.5 rounded-2xl text-base")}
            >
              Sign In
            </Link>
          </div>
        </section>

        <section className="max-w-6xl mx-auto px-4 pb-32">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-3xl font-study-display font-bold text-study-cream tracking-tight">
              Everything you need to{" "}
              <span className="bg-gradient-to-r from-teal-300 to-study-plum bg-clip-text text-transparent">
                ace your studies
              </span>
            </h2>
            <p className="text-study-cream-muted mt-3 text-base max-w-xl mx-auto">
              Six powerful AI tools, all in one workspace.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className={`group rounded-2xl p-6 transition-all duration-200 hover:-translate-y-1 hover:shadow-2xl ${f.glow} ${f.border} backdrop-blur-xl ${studyPanelClass()}`}
              >
                <div className={`h-11 w-11 rounded-xl bg-gradient-to-br ${f.grad} flex items-center justify-center mb-4 shadow-lg border border-white/10 group-hover:scale-110 transition-transform`}>
                  <f.icon className="h-5 w-5 text-study-ink" />
                </div>
                <h3 className="text-base font-semibold text-study-cream mb-1.5 font-study-display">{f.title}</h3>
                <p className="text-sm text-study-cream-muted leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="max-w-6xl mx-auto px-4 pb-24">
          <div className={`relative overflow-hidden rounded-3xl p-10 sm:p-14 text-center ${studyPanelClass()}`}>
            <div className="absolute inset-0 bg-gradient-to-br from-teal-500/12 via-study-plum/10 to-amber-500/8 rounded-3xl pointer-events-none" />
            <div className="absolute -top-20 -right-20 h-64 w-64 rounded-full bg-teal-500/15 blur-3xl pointer-events-none" />
            <div className="absolute -bottom-20 -left-20 h-64 w-64 rounded-full bg-study-plum/12 blur-3xl pointer-events-none" />
            <div className="relative z-10">
              <h2 className="text-3xl sm:text-4xl font-study-display font-extrabold text-study-cream tracking-tight mb-4">
                Ready to learn faster?
              </h2>
              <p className="text-study-cream-muted text-lg mb-8 max-w-xl mx-auto">
                Join students already using Learnova to turn their PDFs into powerful study tools.
              </p>
              <Link
                href="/register"
                className={cn(studyPrimaryButtonClass(), "inline-flex gap-2 px-8 py-3.5 rounded-2xl text-base")}
              >
                Create Free Account
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </section>

        <footer className="border-t border-study-border/80 py-8">
          <div className="max-w-6xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <div className="h-6 w-6 rounded-lg bg-gradient-to-br from-teal-400 to-emerald-600 flex items-center justify-center border border-white/10">
                <BrainCircuit className="h-3.5 w-3.5 text-study-ink" />
              </div>
              <span className="font-study-display font-bold text-sm text-study-cream-muted">
                Learn<span className="text-study-plum">ova</span>
              </span>
            </div>
            <p className="text-xs text-study-cream-muted/70">© 2026 Learnova. AI-Powered Education.</p>
          </div>
        </footer>
      </main>
    </>
  );
}
