"use client";

import { useEffect, useRef } from "react";

// ── Icon SVG paths (education + AI themed) ─────────────────────────────────────
const ICONS = [
  // BookOpen
  "M2 6C2 4.9 2.9 4 4 4h6v16H4a2 2 0 0 1-2-2V6zm20 0v12a2 2 0 0 1-2 2h-6V4h6a2 2 0 0 1 2 2zM12 4v16",
  // GraduationCap
  "M22 10v6M2 10l10-5 10 5-10 5-10-5zm7 5v4a5 5 0 0 0 10 0v-4",
  // Brain (simplified)
  "M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z",
  // Sparkles
  "M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z",
  // FlaskConical
  "M14 2v6l3 12H7L10 8V2M6 2h12",
  // Atom
  "M10 12a2 2 0 1 0 4 0 2 2 0 0 0-4 0M4.93 4.93c-3.905 3.905-3.905 10.237 0 14.142M19.07 4.93c3.905 3.905 3.905 10.237 0 14.142M2 12h2M20 12h2M12 2v2M12 20v2",
  // Lightbulb
  "M15 14c.2-1 .7-1.7 1.5-2.5C17.6 10.3 18 9.2 18 8A6 6 0 0 0 6 8c0 1.2.4 2.2 1.5 3.5.8.8 1.3 1.5 1.5 2.5M9 18h6M10 22h4",
  // Layers
  "m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83zM2 12l8.58 3.91a2 2 0 0 0 1.66 0L21 12M2 17l8.58 3.91a2 2 0 0 0 1.66 0L21 17",
  // Calculator
  "M18 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2zM9 15v4M15 15v4M9 7v4M15 7v4M9 11h6M9 7h6",
  // Network/GitBranch
  "M6 3v12M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM15 6a9 9 0 0 1-9 9",
  // Cpu
  "M12 12H12.01M8 5H5a2 2 0 0 0-2 2v3M8 19H5a2 2 0 0 0-2-2v-3M16 5h3a2 2 0 0 1 2 2v3M16 19h3a2 2 0 0 0 2-2v-3M7 12h10M12 7v10",
  // Star
  "M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.123 2.123 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.123 2.123 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.122 2.122 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.122 2.122 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.122 2.122 0 0 0 1.597-1.16z",
];

interface FloatingIcon {
  id: number;
  x: number;
  y: number;
  size: number;
  opacity: number;
  duration: number;
  delay: number;
  pathIndex: number;
  driftX: number;
  driftY: number;
}

export function AnimatedBackground() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const iconsRef = useRef<FloatingIcon[]>([]);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number>(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    function resize() {
      if (!canvas) return;
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    }
    resize();
    window.addEventListener("resize", resize);

    // Seed icons deterministically-ish but randomised on mount
    iconsRef.current = Array.from({ length: 32 }, (_, i) => ({
      id: i,
      x: Math.random() * window.innerWidth,
      y: Math.random() * window.innerHeight,
      size: 14 + Math.random() * 22,
      opacity: 0.04 + Math.random() * 0.09,
      duration: 18000 + Math.random() * 20000,
      delay: Math.random() * 12000,
      pathIndex: i % ICONS.length,
      driftX: (Math.random() - 0.5) * 120,
      driftY: (Math.random() - 0.5) * 120,
    }));

    function drawIcon(ctx: CanvasRenderingContext2D, pathData: string, x: number, y: number, size: number, opacity: number) {
      ctx.save();
      ctx.globalAlpha = opacity;
      ctx.strokeStyle = "rgb(99,102,241)"; // indigo-500
      ctx.lineWidth = 1.5;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.translate(x, y);
      const scale = size / 24;
      ctx.scale(scale, scale);
      ctx.translate(-12, -12);
      const paths = pathData.split("M").filter(Boolean).map((p) => "M" + p);
      for (const seg of paths) {
        try {
          ctx.stroke(new Path2D(seg));
        } catch {
          /* skip malformed paths */
        }
      }
      ctx.restore();
    }

    // Particle dots
    const DOTS = Array.from({ length: 55 }, () => ({
      x: Math.random() * window.innerWidth,
      y: Math.random() * window.innerHeight,
      r: 1 + Math.random() * 2.5,
      opacity: 0.04 + Math.random() * 0.10,
      speed: 0.3 + Math.random() * 0.7,
      angle: Math.random() * Math.PI * 2,
    }));

    function tick(ts: number) {
      if (!canvas || !ctx) return;
      if (!startRef.current) startRef.current = ts;
      const elapsed = ts - startRef.current;
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      // Draw dots
      for (const dot of DOTS) {
        dot.x += Math.cos(dot.angle) * dot.speed * 0.4;
        dot.y += Math.sin(dot.angle) * dot.speed * 0.4;
        // wrap
        if (dot.x < 0) dot.x = canvas.width;
        if (dot.x > canvas.width) dot.x = 0;
        if (dot.y < 0) dot.y = canvas.height;
        if (dot.y > canvas.height) dot.y = 0;
        ctx.save();
        ctx.globalAlpha = dot.opacity;
        ctx.fillStyle = "rgb(139,92,246)"; // violet-500
        ctx.beginPath();
        ctx.arc(dot.x, dot.y, dot.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // Draw floating icons
      for (const icon of iconsRef.current) {
        const t = ((elapsed - icon.delay + icon.duration * 10) % icon.duration) / icon.duration;
        const ease = Math.sin(t * Math.PI * 2);
        const ix = icon.x + ease * icon.driftX;
        const iy = icon.y + Math.sin(t * Math.PI * 2 + 1) * icon.driftY;
        const pulseOpacity = icon.opacity + Math.sin(t * Math.PI * 4) * 0.02;
        drawIcon(ctx, ICONS[icon.pathIndex], ix, iy, icon.size, Math.max(0, pulseOpacity));
      }

      rafRef.current = requestAnimationFrame(tick);
    }

    rafRef.current = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener("resize", resize);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none fixed inset-0 z-0"
      aria-hidden="true"
    />
  );
}
