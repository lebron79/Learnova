"use client";

import { CheckCircle2, Loader2, BrainCircuit, Sparkles, ClipboardList, Upload } from "lucide-react";

export type LoaderIcon = "flashcard" | "summary" | "questions" | "upload" | "exam";

interface IconConfig {
  el: React.ReactNode;
  bar: string;        // gradient classes for the progress bar
  pct: string;        // gradient classes for the % text
  glow: string;       // box-shadow color
  orb: string;        // background orb color (rgba)
}

const ICONS: Record<LoaderIcon, IconConfig> = {
  flashcard: {
    el:   <Sparkles className="h-6 w-6 text-white" />,
    bar:  "from-indigo-500 to-violet-500",
    pct:  "from-indigo-400 to-violet-400",
    glow: "rgba(99,102,241,0.5)",
    orb:  "rgba(99,102,241,0.12)",
  },
  summary: {
    el:   <BrainCircuit className="h-6 w-6 text-white" />,
    bar:  "from-teal-500 to-indigo-500",
    pct:  "from-teal-400 to-indigo-400",
    glow: "rgba(20,184,166,0.5)",
    orb:  "rgba(20,184,166,0.10)",
  },
  questions: {
    el:   <ClipboardList className="h-6 w-6 text-white" />,
    bar:  "from-violet-500 to-pink-500",
    pct:  "from-violet-400 to-pink-400",
    glow: "rgba(139,92,246,0.5)",
    orb:  "rgba(139,92,246,0.10)",
  },
  upload: {
    el:   <Upload className="h-6 w-6 text-white" />,
    bar:  "from-teal-500 to-indigo-500",
    pct:  "from-teal-400 to-indigo-400",
    glow: "rgba(14,165,233,0.5)",
    orb:  "rgba(14,165,233,0.10)",
  },
  exam: {
    el:   <ClipboardList className="h-6 w-6 text-white" />,
    bar:  "from-indigo-500 to-violet-500",
    pct:  "from-indigo-400 to-violet-400",
    glow: "rgba(99,102,241,0.5)",
    orb:  "rgba(99,102,241,0.12)",
  },
};

interface GenerationLoaderProps {
  title: string;
  /** Ordered list of stage labels — matches the labels you pass as `currentStep`. */
  stages: string[];
  /** The label of the stage currently running (from your step state). */
  currentStep: string;
  /** 0–100 */
  progress: number;
  icon?: LoaderIcon;
  hint?: string;
}

export function GenerationLoader({
  title,
  stages,
  currentStep,
  progress,
  icon = "flashcard",
  hint,
}: GenerationLoaderProps) {
  const cfg = ICONS[icon];
  const isDone = progress >= 100;

  // Find the index of the currently active stage.
  // -1 means either not started yet or done (progress drives that).
  const activeIdx = isDone ? stages.length : stages.findIndex((s) => s === currentStep);

  return (
    <div
      className="relative rounded-2xl border border-white/10 backdrop-blur-xl overflow-hidden"
      style={{ background: "rgba(10,10,24,0.7)" }}
    >
      {/* Ambient background orb */}
      <div
        className="pointer-events-none absolute -top-10 -right-10 h-48 w-48 rounded-full blur-3xl opacity-60"
        style={{ background: cfg.orb }}
      />

      <div className="relative p-6 space-y-5">

        {/* ── Header ─────────────────────────────────────────────────────── */}
        <div className="flex items-center gap-4">
          {/* Icon */}
          <div
            className="h-12 w-12 rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg"
            style={{
              background: `linear-gradient(135deg, ${cfg.glow.replace("0.5", "0.9")}, ${cfg.glow.replace("0.5", "0.6")})`,
              boxShadow: `0 4px 20px ${cfg.glow}`,
            }}
          >
            {cfg.el}
          </div>

          {/* Title + current step */}
          <div className="flex-1 min-w-0">
            <p className="text-white font-semibold text-base">{title}</p>
            <p className="text-white/40 text-xs mt-0.5 truncate">
              {isDone ? "Complete" : currentStep}
            </p>
          </div>

          {/* Percentage */}
          <div className="text-right flex-shrink-0">
            <p
              className="text-3xl font-extrabold tabular-nums bg-clip-text text-transparent"
              style={{
                backgroundImage: `linear-gradient(135deg, var(--tw-gradient-stops))`,
              }}
            >
              <span
                style={{
                  background: `linear-gradient(135deg, ${cfg.glow.replace("0.5", "1")}, ${cfg.glow.replace("0.5", "0.7")})`,
                  WebkitBackgroundClip: "text",
                  WebkitTextFillColor: "transparent",
                }}
              >
                {Math.round(progress)}%
              </span>
            </p>
          </div>
        </div>

        {/* ── Progress bar ───────────────────────────────────────────────── */}
        <div
          className="relative h-2.5 w-full rounded-full overflow-hidden"
          style={{ background: "rgba(255,255,255,0.07)" }}
        >
          {/* Filled track */}
          <div
            className={`absolute left-0 top-0 h-full rounded-full bg-gradient-to-r ${cfg.bar} transition-all duration-500`}
            style={{ width: `${progress}%` }}
          />
          {/* Shimmer sweep */}
          {!isDone && (
            <div
              className="absolute top-0 h-full w-16 rounded-full"
              style={{
                left: `calc(${progress}% - 2rem)`,
                background:
                  "linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.25) 50%, transparent 100%)",
                animation: "loaderSweep 1.8s ease-in-out infinite",
              }}
            />
          )}
        </div>

        {/* ── Stage checklist ────────────────────────────────────────────── */}
        <div className="space-y-3">
          {stages.map((stage, i) => {
            const done    = isDone || activeIdx > i;
            const current = !isDone && activeIdx === i;
            const pending = !isDone && activeIdx < i;

            return (
              <div
                key={stage}
                className="flex items-center gap-3 text-sm transition-all duration-300"
                style={{ opacity: pending ? 0.3 : 1 }}
              >
                {/* Status icon */}
                <div className="w-5 h-5 flex items-center justify-center flex-shrink-0">
                  {done ? (
                    <CheckCircle2 className="w-4 h-4 text-teal-400" />
                  ) : current ? (
                    <Loader2 className="w-4 h-4 animate-spin text-indigo-400" />
                  ) : (
                    <div className="w-2 h-2 rounded-full bg-white/25" />
                  )}
                </div>

                {/* Label */}
                <span
                  className={
                    done
                      ? "text-white/50 line-through decoration-white/20"
                      : current
                      ? "text-white font-medium"
                      : "text-white/40"
                  }
                >
                  {stage}
                </span>

                {/* Pulsing dots for active step */}
                {current && (
                  <span className="ml-auto flex items-center gap-1">
                    {[0, 150, 300].map((delay) => (
                      <span
                        key={delay}
                        className="block w-1.5 h-1.5 rounded-full"
                        style={{
                          background: cfg.glow.replace("0.5", "0.9"),
                          animation: `pulse 1.2s ease-in-out ${delay}ms infinite`,
                        }}
                      />
                    ))}
                  </span>
                )}
              </div>
            );
          })}
        </div>

        {/* ── Footer hint ────────────────────────────────────────────────── */}
        {!isDone && (
          <p className="text-xs text-white/20 text-center pt-1">
            {hint ?? "AI is working — usually takes 15–60 seconds"}
          </p>
        )}
      </div>

      {/* Keyframe injections */}
      <style>{`
        @keyframes loaderSweep {
          0%   { opacity: 0; transform: translateX(-100%); }
          20%  { opacity: 1; }
          80%  { opacity: 1; }
          100% { opacity: 0; transform: translateX(300%); }
        }
        @keyframes pulse {
          0%, 100% { transform: scale(0.7); opacity: 0.4; }
          50%       { transform: scale(1);   opacity: 1;   }
        }
      `}</style>
    </div>
  );
}
