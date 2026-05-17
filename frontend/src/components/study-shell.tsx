"use client";

import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import Link from "next/link";
import { AnimatedBackground } from "@/components/animated-background";

/** Soft tech canvas: muted teal–violet aurora + icons + faint grid */
export function StudyChrome() {
  return (
    <>
      <div
        className="pointer-events-none fixed inset-0 z-0 bg-[radial-gradient(ellipse_90%_60%_at_50%_-8%,rgba(94,234,212,0.1),transparent_55%),radial-gradient(ellipse_50%_45%_at_100%_20%,rgba(196,181,253,0.09),transparent_50%),radial-gradient(ellipse_45%_40%_at_0%_88%,rgba(251,191,36,0.04),transparent_48%),linear-gradient(168deg,#070b14_0%,#0d1424_45%,#121a2e_100%)]"
        aria-hidden
      />
      <AnimatedBackground />
      <div
        className="pointer-events-none fixed inset-0 z-[1] opacity-[0.28]"
        style={{
          backgroundImage:
            "radial-gradient(circle at 22% 28%, rgba(94,234,212,0.06) 0%, transparent 48%), radial-gradient(circle at 78% 72%, rgba(196,181,253,0.05) 0%, transparent 44%)",
        }}
        aria-hidden
      />
      <div
        className="pointer-events-none fixed inset-0 z-[2] opacity-[0.12]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.028)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.018)_1px,transparent_1px)",
          backgroundSize: "48px 48px, 48px 48px",
        }}
        aria-hidden
      />
    </>
  );
}

type StudyTopBarProps = {
  backHref: string;
  backLabel?: string;
  title: string;
  subtitle?: string;
  icon?: LucideIcon;
  right?: ReactNode;
};

export function StudyTopBar({
  backHref,
  backLabel = "Back",
  title,
  subtitle,
  icon: Icon,
  right,
}: StudyTopBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-study-border/80 backdrop-blur-2xl study-header-surface">
      <div className="w-full px-4 sm:px-6 lg:px-8 h-[3.35rem] flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <Link
            href={backHref}
            className="shrink-0 text-[13px] text-study-cream-muted hover:text-study-sage transition-colors flex items-center gap-1.5"
          >
            <span aria-hidden className="text-study-sage/80">←</span>
            {backLabel}
          </Link>
          <span className="text-study-border h-4 w-px shrink-0 hidden sm:block" aria-hidden />
          <div className="flex items-center gap-2 min-w-0">
            {Icon && (
              <span className="hidden sm:flex h-8 w-8 rounded-lg bg-study-sage/10 border border-study-sage/25 items-center justify-center shrink-0">
                <Icon className="h-4 w-4 text-study-sage" aria-hidden />
              </span>
            )}
            <div className="min-w-0">
              <h1 className="font-study-display text-[1.05rem] sm:text-lg font-semibold text-study-cream tracking-tight truncate">
                {title}
              </h1>
              {subtitle && (
                <p className="text-[11px] sm:text-xs text-study-cream-muted truncate hidden sm:block">
                  {subtitle}
                </p>
              )}
            </div>
          </div>
        </div>
        {right && <div className="shrink-0 flex items-center gap-2">{right}</div>}
      </div>
    </header>
  );
}

/** Primary CTA — teal → emerald */
export function studyPrimaryButtonClass(disabled?: boolean): string {
  return [
    "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-slate-950 transition-all",
    "bg-gradient-to-br from-teal-400/95 to-emerald-500/95 shadow-lg shadow-teal-500/20",
    "border border-white/15 hover:brightness-110 hover:shadow-emerald-500/25 hover:-translate-y-0.5",
    disabled ? "opacity-50 pointer-events-none" : "",
  ].join(" ");
}

/** Secondary / ghost on dark paper — readable gray, not washed out */
export function studySecondaryButtonClass(): string {
  return [
    "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium",
    "text-slate-200 border border-white/15 bg-white/[0.06] hover:bg-white/10 hover:text-white hover:border-teal-400/35",
    "transition-all",
  ].join(" ");
}

/** Card panel on dark background */
export function studyPanelClass(): string {
  return [
    "rounded-2xl border border-study-border backdrop-blur-xl",
    "bg-study-surface/90 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]",
  ].join(" ");
}
