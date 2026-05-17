import { LearningChrome, LearningPlatformShell } from "@/components/learning-shell";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen relative w-full text-study-cream font-study-sans">
      <LearningChrome />
      <LearningPlatformShell>{children}</LearningPlatformShell>
    </div>
  );
}
