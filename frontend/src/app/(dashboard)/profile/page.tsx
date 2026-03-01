"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  ArrowLeft,
  BrainCircuit,
  BookOpen,
  Check,
  GraduationCap,
  Loader2,
  LogOut,
  Mail,
  Pencil,
  User as UserIcon,
} from "lucide-react";
import { AnimatedBackground } from "@/components/animated-background";
import { authApi } from "@/lib/api";
import { User } from "@/types";

const STUDY_LEVELS = [
  "High School",
  "Bachelor",
  "Master",
  "PhD",
  "Professional",
  "Self-learning",
] as const;

const AVATAR_STYLES = [
  "adventurer",
  "avataaars",
  "bottts",
  "fun-emoji",
  "identicon",
  "micah",
  "lorelei",
  "personas",
] as const;

function buildAvatarOptions(username: string): string[] {
  const seed = encodeURIComponent(username || "learner");
  return AVATAR_STYLES.map(
    (style) => `https://api.dicebear.com/9.x/${style}/svg?seed=${seed}`,
  );
}

// ── Input wrapper ──────────────────────────────────────────────────────────────

function GlassInput({
  id,
  label,
  icon: Icon,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & {
  id: string;
  label: string;
  icon: React.ElementType;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-xs font-semibold text-white/50 uppercase tracking-widest mb-1.5">
        {label}
      </label>
      <div className="relative">
        <Icon className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30 pointer-events-none" />
        <input
          id={id}
          className="w-full pl-10 pr-4 py-3 rounded-xl border border-white/10 text-white text-sm placeholder-white/25 outline-none focus:border-indigo-500/60 focus:ring-1 focus:ring-indigo-500/30 transition-all"
          style={{ background: "rgba(255,255,255,0.06)" }}
          {...props}
        />
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [pageLoading, setPageLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // form state
  const [fullName, setFullName] = useState("");
  const [age, setAge] = useState("");
  const [specialite, setSpecialite] = useState("");
  const [studyLevel, setStudyLevel] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");

  const avatarOptions = useMemo(() => buildAvatarOptions(user?.username ?? "learner"), [user?.username]);

  useEffect(() => {
    authApi
      .me()
      .then((res) => {
        const u = res.data as User;
        setUser(u);
        setFullName(u.full_name ?? "");
        setAge(u.age != null ? String(u.age) : "");
        setSpecialite(u.specialite ?? "");
        setStudyLevel(u.study_level ?? "");
        const options = buildAvatarOptions(u.username);
        setAvatarUrl(u.avatar_url ?? options[0]);
      })
      .catch(() => router.push("/login"))
      .finally(() => setPageLoading(false));
  }, [router]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const res = await authApi.updateProfile({
        full_name: fullName || null,
        age: age ? parseInt(age, 10) : null,
        specialite: specialite || null,
        study_level: studyLevel || null,
        avatar_url: avatarUrl || null,
      });
      setUser(res.data as User);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(msg ?? "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  }

  function handleLogout() {
    Cookies.remove("access_token");
    Cookies.remove("refresh_token");
    router.push("/login");
  }

  if (pageLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: "#0a0a18" }}>
        <Loader2 className="h-8 w-8 animate-spin text-indigo-400" />
      </div>
    );
  }

  return (
    <div className="min-h-screen relative" style={{ background: "#0a0a18" }}>
      <AnimatedBackground />

      {/* Mesh blobs */}
      <div className="pointer-events-none fixed inset-0 z-[1] overflow-hidden">
        <div className="absolute top-[-20%] right-[-10%] h-[600px] w-[600px] rounded-full bg-indigo-600/15 blur-[140px]" />
        <div className="absolute bottom-[-15%] left-[-8%] h-[500px] w-[500px] rounded-full bg-violet-600/15 blur-[140px]" />
      </div>

      {/* Dot grid */}
      <div
        className="pointer-events-none fixed inset-0 z-[1]"
        style={{
          backgroundImage: "radial-gradient(rgba(255,255,255,0.04) 1px, transparent 1px)",
          backgroundSize: "40px 40px",
        }}
      />

      {/* Header */}
      <header
        className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl"
        style={{ background: "rgba(10,10,24,0.7)" }}
      >
        <div className="max-w-3xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => router.push("/dashboard")}
              className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 transition-colors"
            >
              <ArrowLeft className="h-4 w-4" />
              <span className="hidden sm:inline">Dashboard</span>
            </button>
            <span className="text-white/20">|</span>
            <div className="flex items-center gap-2">
              <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center">
                <BrainCircuit className="h-4 w-4 text-white" />
              </div>
              <span className="font-bold text-base text-white">
                Learn<span className="text-violet-400">ova</span>
              </span>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 px-3 py-1.5 rounded-xl border border-white/10 hover:border-white/20 transition-all"
            style={{ background: "rgba(255,255,255,0.04)" }}
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </header>

      <main className="relative z-10 max-w-3xl mx-auto px-4 sm:px-6 py-10 space-y-8">

        {/* Page title */}
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
            <Pencil className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white tracking-tight">Edit Profile</h1>
            <p className="text-sm text-white/40">Update your personal details</p>
          </div>
        </div>

        {/* Read-only info card */}
        <div
          className="rounded-2xl border border-white/10 p-5 grid grid-cols-1 sm:grid-cols-2 gap-4"
          style={{ background: "rgba(255,255,255,0.04)", backdropFilter: "blur(20px)" }}
        >
          <div className="flex items-center gap-3 sm:col-span-2">
            <div className="h-14 w-14 rounded-full border border-white/15 overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
              {avatarUrl ? (
                <img src={avatarUrl} alt="Profile avatar" className="h-full w-full object-cover" />
              ) : (
                <div className="h-full w-full flex items-center justify-center"><UserIcon className="h-6 w-6 text-white/35" /></div>
              )}
            </div>
            <div>
              <p className="text-xs text-white/30 uppercase tracking-widest">Profile Photo</p>
              <p className="text-sm font-semibold text-white/80">Avatar icon selected</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <UserIcon className="h-4 w-4 text-white/30 shrink-0" />
            <div>
              <p className="text-xs text-white/30 uppercase tracking-widest">Username</p>
              <p className="text-sm font-semibold text-white/80">{user?.username}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Mail className="h-4 w-4 text-white/30 shrink-0" />
            <div>
              <p className="text-xs text-white/30 uppercase tracking-widest">Email</p>
              <p className="text-sm font-semibold text-white/80">{user?.email}</p>
            </div>
          </div>
        </div>

        {/* Editable form */}
        <form
          onSubmit={handleSave}
          className="rounded-2xl border border-white/10 p-6 sm:p-8 space-y-6"
          style={{ background: "rgba(255,255,255,0.04)", backdropFilter: "blur(20px)" }}
        >
          <div>
            <label className="block text-xs font-semibold text-white/50 uppercase tracking-widest mb-2.5">
              Choose Avatar
            </label>
            <div className="grid grid-cols-4 sm:grid-cols-8 gap-2">
              {avatarOptions.map((url) => {
                const selected = avatarUrl === url;
                return (
                  <button
                    key={url}
                    type="button"
                    onClick={() => setAvatarUrl(url)}
                    className={`rounded-xl border p-1.5 transition-all ${selected ? "border-indigo-400 ring-1 ring-indigo-500/50" : "border-white/10 hover:border-white/25"}`}
                    style={{ background: "rgba(255,255,255,0.04)" }}
                  >
                    <img src={url} alt="Avatar option" className="h-12 w-12 sm:h-14 sm:w-14 rounded-lg" />
                  </button>
                );
              })}
            </div>
            <p className="text-xs text-white/35 mt-2">Select one of the online icon avatars and click Save Changes.</p>
          </div>

          <GlassInput
            id="full_name"
            label="Full Name"
            icon={UserIcon}
            placeholder="e.g. Yassine Benali"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />

          <GlassInput
            id="age"
            label="Age"
            icon={UserIcon}
            type="number"
            min={5}
            max={120}
            placeholder="e.g. 22"
            value={age}
            onChange={(e) => setAge(e.target.value)}
          />

          <GlassInput
            id="specialite"
            label="Field / Speciality"
            icon={BookOpen}
            placeholder="e.g. Computer Science, Medicine, Law…"
            value={specialite}
            onChange={(e) => setSpecialite(e.target.value)}
          />

          {/* Study level — custom styled select */}
          <div>
            <label htmlFor="study_level" className="block text-xs font-semibold text-white/50 uppercase tracking-widest mb-1.5">
              Study Level
            </label>
            <div className="relative">
              <GraduationCap className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30 pointer-events-none" />
              <select
                id="study_level"
                value={studyLevel}
                onChange={(e) => setStudyLevel(e.target.value)}
                className="w-full pl-10 pr-4 py-3 rounded-xl border border-white/10 text-sm text-white outline-none focus:border-indigo-500/60 focus:ring-1 focus:ring-indigo-500/30 appearance-none transition-all"
                style={{ background: "rgba(255,255,255,0.06)" }}
              >
                <option value="" style={{ background: "#0a0a18" }}>— Select level —</option>
                {STUDY_LEVELS.map((l) => (
                  <option key={l} value={l} style={{ background: "#0a0a18" }}>{l}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Error */}
          {error && (
            <p className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-xl px-4 py-2.5">
              {error}
            </p>
          )}

          {/* Save button */}
          <button
            type="submit"
            disabled={saving}
            className="w-full flex items-center justify-center gap-2 py-3 rounded-xl font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-500/30 disabled:opacity-60 disabled:cursor-not-allowed disabled:hover:translate-y-0"
            style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
          >
            {saving ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : saved ? (
              <>
                <Check className="h-4 w-4" />
                Saved!
              </>
            ) : (
              "Save Changes"
            )}
          </button>
        </form>
      </main>
    </div>
  );
}
