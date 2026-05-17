"use client";

import type { ElementType, ReactNode } from "react";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  BarChart3,
  BookOpen,
  ClipboardList,
  FileText,
  GraduationCap,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Network,
  Search,
  ShieldCheck,
  Trophy,
  Upload,
  User as UserIcon,
  HelpCircle,
} from "lucide-react";
import { StudyChrome, studyPanelClass, studyPrimaryButtonClass } from "@/components/study-shell";
import { authApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { User } from "@/types";

export { studyPrimaryButtonClass };

/** Full-width main column padding — use on every dashboard page `<main>`. */
export const learningMainClass =
  "relative z-10 w-full flex-1 px-4 sm:px-6 lg:px-8 xl:px-10 py-6 lg:py-8";

type NavItem = {
  href: string;
  label: string;
  icon: ElementType;
  adminOnly?: boolean;
};

type NavGroup = {
  title: string;
  items: NavItem[];
};

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [{ href: "/dashboard", label: "Home", icon: LayoutDashboard }],
  },
  {
    title: "Course library",
    items: [{ href: "/upload", label: "My documents", icon: Upload }],
  },
  {
    title: "Study",
    items: [
      { href: "/summary", label: "Summaries", icon: FileText },
      { href: "/flashcards", label: "Flashcards", icon: Layers },
      { href: "/questions", label: "Question bank", icon: HelpCircle },
      { href: "/search", label: "Library search", icon: Search },
      { href: "/concepts", label: "Concept map", icon: Network },
    ],
  },
  {
    title: "Assessment",
    items: [{ href: "/exams", label: "Exams", icon: ClipboardList }],
  },
  {
    title: "Progress",
    items: [
      { href: "/performance", label: "Performance", icon: BarChart3 },
      { href: "/leaderboards", label: "Leaderboards", icon: Trophy },
    ],
  },
  {
    title: "Account",
    items: [
      { href: "/profile", label: "Profile", icon: UserIcon },
      { href: "/admin", label: "Admin console", icon: ShieldCheck, adminOnly: true },
    ],
  },
];

function isNavActive(pathname: string, href: string): boolean {
  if (pathname === href) return true;
  if (href === "/dashboard") return false;
  return pathname.startsWith(href);
}

/** Same canvas as marketing — unified brand background */
export function LearningChrome() {
  return <StudyChrome />;
}

function SidebarLink({
  href,
  label,
  icon: Icon,
  active,
}: {
  href: string;
  label: string;
  icon: ElementType;
  active: boolean;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
        active
          ? "bg-gradient-to-r from-teal-500/25 to-study-plum/20 text-study-cream border border-teal-400/30 shadow-sm shadow-teal-500/10"
          : "text-study-cream-muted hover:bg-study-paper hover:text-study-cream border border-transparent",
      )}
    >
      <Icon
        className={cn("h-4 w-4 shrink-0", active ? "text-study-sage" : "text-study-cream-muted/70")}
        strokeWidth={2}
      />
      <span className="truncate">{label}</span>
    </Link>
  );
}

export function LearningPlatformShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    authApi
      .me()
      .then((res) => setUser(res.data))
      .catch(() => {
        if (!pathname.startsWith("/login")) router.push("/login");
      });
  }, [pathname, router]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [pathname]);

  function handleLogout() {
    Cookies.remove("access_token");
    Cookies.remove("refresh_token");
    router.push("/login");
  }

  const visibleGroups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.adminOnly || user?.is_superuser),
  })).filter((g) => g.items.length > 0);

  const pageTitle =
    NAV_GROUPS.flatMap((g) => g.items).find((item) => isNavActive(pathname, item.href))?.label ?? "Learnova";

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 border-b border-study-border px-4 py-4">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-teal-400 to-emerald-600 text-study-ink shadow-lg shadow-teal-500/20 border border-white/10">
          <GraduationCap className="h-5 w-5" strokeWidth={2} />
        </div>
        <div className="min-w-0">
          <p className="font-study-display text-lg font-bold leading-tight text-study-cream">
            Learn<span className="text-study-plum">ova</span>
          </p>
          <p className="text-[11px] font-medium uppercase tracking-wider text-study-cream-muted">Learning workspace</p>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6" aria-label="Course navigation">
        {visibleGroups.map((group) => (
          <div key={group.title}>
            <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.14em] text-study-cream-muted">{group.title}</p>
            <ul className="space-y-0.5">
              {group.items.map((item) => (
                <li key={item.href}>
                  <SidebarLink
                    href={item.href}
                    label={item.label}
                    icon={item.icon}
                    active={isNavActive(pathname, item.href)}
                  />
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-study-border p-3">
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-study-cream-muted hover:bg-study-paper hover:text-study-cream transition-colors"
        >
          <LogOut className="h-4 w-4 shrink-0" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="relative z-10 flex min-h-screen w-full text-study-cream">
      <aside className="hidden lg:flex lg:w-64 xl:w-72 shrink-0 border-r border-study-border bg-study-surface/95 backdrop-blur-xl flex-col fixed inset-y-0 left-0 z-40">
        {sidebar}
      </aside>

      {mobileNavOpen && (
        <button
          type="button"
          className="fixed inset-0 z-40 bg-study-ink/60 lg:hidden"
          aria-label="Close menu"
          onClick={() => setMobileNavOpen(false)}
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 w-[min(100vw,18rem)] border-r border-study-border bg-study-surface/95 backdrop-blur-xl flex flex-col transition-transform duration-200 lg:hidden",
          mobileNavOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        {sidebar}
      </aside>

      <div className="flex min-h-screen flex-1 flex-col w-full lg:pl-64 xl:pl-72">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-4 border-b border-study-border study-header-surface px-4 sm:px-6 backdrop-blur-md">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden inline-flex h-9 w-9 items-center justify-center rounded-lg border border-study-border text-study-cream-muted hover:bg-study-paper"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-study-cream-muted hidden sm:block">
                Learnova
              </p>
              <h1 className="font-study-display text-lg font-semibold text-study-cream truncate">{pageTitle}</h1>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <Link
              href="/upload"
              className="hidden sm:inline-flex items-center gap-2 rounded-lg border border-study-border bg-study-paper px-3 py-2 text-sm font-medium text-study-cream-muted hover:bg-study-paper"
            >
              <BookOpen className="h-4 w-4 text-study-sage" />
              Add PDF
            </Link>
            <Link
              href="/profile"
              className="inline-flex items-center gap-2 rounded-lg border border-study-border px-2.5 py-1.5 hover:bg-study-paper"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-md bg-study-sage-dim text-study-sage overflow-hidden border border-study-sage/25">
                {user?.avatar_url ? (
                  <img src={user.avatar_url} alt="" className="h-full w-full object-cover" />
                ) : (
                  <UserIcon className="h-4 w-4" />
                )}
              </span>
              <span className="hidden md:block text-sm font-medium text-study-cream max-w-[140px] truncate">
                {user?.username ?? "Account"}
              </span>
            </Link>
          </div>
        </header>

        <div className="flex-1 w-full">{children}</div>
      </div>
    </div>
  );
}

type LearningPageHeaderProps = {
  title: string;
  description?: string;
  actions?: ReactNode;
  toolbar?: ReactNode;
};

export const SELECTED_COURSE_STORAGE_KEY = "learnova:selectedCourseId";

export function getStoredCourseId(): string {
  if (typeof window === "undefined") return "";
  return sessionStorage.getItem(SELECTED_COURSE_STORAGE_KEY) ?? "";
}

export function storeCourseId(id: string): void {
  if (typeof window === "undefined" || !id) return;
  sessionStorage.setItem(SELECTED_COURSE_STORAGE_KEY, id);
}

export function resolveInitialCourseId(documents: { id: string }[]): string {
  const stored = getStoredCourseId();
  if (stored && documents.some((d) => d.id === stored)) return stored;
  return "";
}

type CourseDocumentSelectProps = {
  documents: { id: string; original_filename: string }[];
  value: string;
  onChange: (id: string) => void;
  placeholder?: string;
};

export function CourseDocumentSelect({
  documents,
  value,
  onChange,
  placeholder = "Choose a course…",
}: CourseDocumentSelectProps) {
  return (
    <>
      <span className="text-xs font-semibold uppercase tracking-wide text-study-cream-muted shrink-0">
        Course
      </span>
      <BookOpen className="h-4 w-4 text-study-sage shrink-0" aria-hidden />
      <select
        className="learning-select flex-1 min-w-[12rem] max-w-full"
        value={value}
        onChange={(e) => {
          const next = e.target.value;
          onChange(next);
          if (next) storeCourseId(next);
        }}
        aria-label="Select course"
      >
        <option value="">{placeholder}</option>
        {documents.map((d) => (
          <option key={d.id} value={d.id}>
            {d.original_filename}
          </option>
        ))}
      </select>
    </>
  );
}

export function LearningPageHeader({ title, description, actions, toolbar }: LearningPageHeaderProps) {
  return (
    <div className="mb-6 lg:mb-8 space-y-4">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <h2 className="font-study-display text-2xl sm:text-3xl font-semibold text-study-cream tracking-tight">{title}</h2>
          {description && <p className="mt-1.5 text-sm sm:text-base text-study-cream-muted max-w-3xl">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
      </div>
      {toolbar && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-study-border bg-study-surface/95 backdrop-blur-xl px-4 py-3 shadow-sm">
          {toolbar}
        </div>
      )}
    </div>
  );
}

/** Glass panel — matches landing feature cards */
export function learningPanelClass(): string {
  return studyPanelClass();
}
