"use client";
// app/dashboard/page.tsx
import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, type Document, type User, type Organization } from "@/lib/api";
import DocumentUploadZone from "@/components/DocumentUploadZone";
import RiskBadge from "@/components/RiskBadge";

// ── Skeleton ────────────────────────────────────────────────
function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} style={{ borderRadius: "2px" }} />;
}

// ── Status badge ────────────────────────────────────────────
function StatusBadge({ status }: { status: Document["status"] }) {
  const map = {
    queued: { color: "text-slate-400 border-slate-600", label: "QUEUED" },
    processing: { color: "text-amber border-amber/40", label: "PROCESSING" },
    completed: { color: "text-emerald border-emerald/40", label: "ANALYZED" },
    failed: { color: "text-crimson border-crimson/40", label: "FAILED" },
    pending: { color: "text-slate-500 border-slate-700", label: "PENDING" },
    archived: { color: "text-slate-500 border-slate-700", label: "ARCHIVED" },
  };
  const cfg = map[status] ?? map.pending;
  return (
    <span className={`font-mono text-[10px] tracking-widest border px-1.5 py-0.5 ${cfg.color}`} style={{ borderRadius: "2px" }}>
      {cfg.label}
    </span>
  );
}

// ── Risk score bar ──────────────────────────────────────────
function MiniRiskBar({ score }: { score: number | null }) {
  if (score === null) return <span className="font-mono text-[10px] text-slate-600">—</span>;
  const color = score <= 33 ? "#10B981" : score <= 66 ? "#F59E0B" : "#C41E3A";
  return (
    <div className="flex items-center gap-2">
      <div className="w-20 h-1.5 bg-slate-700" style={{ borderRadius: "1px" }}>
        <div className="h-full" style={{ width: `${score}%`, backgroundColor: color, borderRadius: "1px" }} />
      </div>
      <span className="font-mono text-[10px]" style={{ color }}>{score.toFixed(0)}</span>
    </div>
  );
}

// ── Sidebar nav link ─────────────────────────────────────────
function NavLink({ href, label, icon }: { href: string; label: string; icon: string }) {
  return (
    <Link
      href={href}
      className="flex items-center gap-3 px-4 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 transition-colors border-l-2 border-transparent hover:border-crimson"
    >
      <span className="text-base">{icon}</span>
      <span className="font-mono text-xs tracking-wider uppercase">{label}</span>
    </Link>
  );
}

// ── Metric card ─────────────────────────────────────────────
function MetricCard({ label, value, sub, color }: { label: string; value: string | number; sub?: string; color?: string }) {
  return (
    <div className="bg-slate-900 border border-slate-700 px-5 py-4" style={{ borderRadius: "2px" }}>
      <p className="font-mono text-[10px] text-slate-500 uppercase tracking-widest mb-2">{label}</p>
      <p className="font-syne text-3xl font-bold" style={{ color: color ?? "#E2E5EF" }}>{value}</p>
      {sub && <p className="font-mono text-[10px] text-slate-600 mt-1">{sub}</p>}
    </div>
  );
}

// ── Main component ──────────────────────────────────────────
export default function DashboardPage() {
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [profileLoading, setProfileLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setProfileLoading(true);
    setError(null);

    void Promise.allSettled([api.getMe(), api.getMyOrg()]).then(([userResult, orgResult]) => {
      if (userResult.status === "fulfilled") setUser(userResult.value);
      if (orgResult.status === "fulfilled") setOrg(orgResult.value);
      setProfileLoading(false);
    });

    try {
      const docs = await api.listDocuments();
      setDocuments(docs);
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to load documents.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  const handleUploadComplete = useCallback((docId: string) => {
    // Refresh list after upload
    api.listDocuments().then(setDocuments).catch(() => {});
  }, []);

  // Computed metrics
  const totalDocs = documents.length;
  const highRiskDocs = documents.filter(
    (d) => d.overall_risk_score !== null && d.overall_risk_score >= 67
  ).length;
  const avgRisk =
    documents.filter((d) => d.overall_risk_score !== null).length > 0
      ? documents
          .filter((d) => d.overall_risk_score !== null)
          .reduce((sum, d) => sum + (d.overall_risk_score ?? 0), 0) /
        documents.filter((d) => d.overall_risk_score !== null).length
      : null;

  const avgRiskColor =
    avgRisk === null ? "#5A607A" : avgRisk <= 33 ? "#10B981" : avgRisk <= 66 ? "#F59E0B" : "#C41E3A";

  return (
    <div className="flex flex-col min-h-screen bg-obsidian">
      {/* ── Top nav ─────────────────────────────────────────── */}
      <header className="h-12 bg-slate-900 border-b border-slate-700 flex items-center justify-between px-6 shrink-0 z-10">
        <div className="flex items-center gap-4">
          <span className="font-syne font-bold text-sm tracking-widest text-slate-100">
            LEX<span className="text-crimson">GUARD</span>
          </span>
          <div className="h-4 w-px bg-slate-700" />
          {/* Org switcher */}
          {profileLoading ? (
            <Skeleton className="w-32 h-4" />
          ) : (
            <button className="flex items-center gap-2 font-mono text-xs text-slate-400 hover:text-slate-200 transition-colors">
              <span className="w-1.5 h-1.5 bg-emerald rounded-none inline-block" />
              {org?.name ?? "Unknown Org"}
              <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="square" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>
          )}
        </div>
        <div className="flex items-center gap-4">
          <Link href="/admin" className="font-mono text-[10px] text-slate-500 hover:text-slate-300 tracking-widest uppercase">Admin</Link>
          <div className="w-7 h-7 bg-slate-700 border border-slate-600 flex items-center justify-center" style={{ borderRadius: "2px" }}>
            {profileLoading ? (
              <Skeleton className="w-5 h-5" />
            ) : (
              <span className="font-mono text-[10px] font-bold text-slate-300">
                {user?.full_name?.charAt(0).toUpperCase() ?? "?"}
              </span>
            )}
          </div>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* ── Left sidebar ──────────────────────────────────── */}
        <aside className="w-52 bg-slate-900 border-r border-slate-700 shrink-0 flex flex-col
          hidden md:flex">
          <div className="flex-1 py-4 space-y-0.5">
            <NavLink href="/dashboard" label="My Documents" icon="▤" />
            <NavLink href="/benchmarks" label="Benchmarks" icon="⊞" />
            <NavLink href="/policy-rules" label="Policy Rules" icon="⊟" />
            <NavLink href="/audit" label="Audit Trail" icon="◎" />
          </div>
          {/* User info */}
          <div className="border-t border-slate-700 px-4 py-3">
            {profileLoading ? (
              <Skeleton className="w-full h-8" />
            ) : (
              <div>
                <p className="font-mono text-[10px] text-slate-400 truncate">{user?.email}</p>
                <p className="font-mono text-[10px] text-slate-600 uppercase tracking-widest">{user?.role}</p>
              </div>
            )}
          </div>
        </aside>

        {/* ── Main content ──────────────────────────────────── */}
        <main className="flex-1 overflow-auto p-6 space-y-6">
          {/* Page header */}
          <div className="flex items-center justify-between">
            <div>
              <h1 className="font-syne text-xl font-bold text-slate-100">Executive Dashboard</h1>
              <p className="font-mono text-[10px] text-slate-500 mt-0.5 tracking-wider">CONTRACT RISK INTELLIGENCE CENTER</p>
            </div>
            <button
              onClick={() => setShowUpload(!showUpload)}
              className="flex items-center gap-2 bg-crimson hover:bg-crimson-600 text-white font-mono text-xs tracking-widest px-4 py-2 transition-colors"
              style={{ borderRadius: "2px" }}
            >
              <span>+</span> UPLOAD DOCUMENT
            </button>
          </div>

          {/* Upload zone */}
          {showUpload && (
            <div className="border border-slate-700 p-4 bg-slate-900/50 animate-fade-in" style={{ borderRadius: "2px" }}>
              <div className="flex justify-between items-center mb-3">
                <span className="font-mono text-xs text-slate-400 tracking-widest uppercase">New Document Upload</span>
                <button onClick={() => setShowUpload(false)} className="font-mono text-[10px] text-slate-500 hover:text-slate-300">✕ CLOSE</button>
              </div>
              <DocumentUploadZone onUploadComplete={handleUploadComplete} />
            </div>
          )}

          {/* Error banner */}
          {error && (
            <div className="border border-crimson/40 bg-crimson/10 px-4 py-3 flex items-center justify-between" style={{ borderRadius: "2px" }}>
              <div className="flex items-center gap-3">
                <span className="text-crimson text-lg">⚠</span>
                <div>
                  <p className="font-mono text-xs text-crimson tracking-wider uppercase">Backend Unreachable</p>
                  <p className="font-mono text-[10px] text-slate-400 mt-0.5">{error}</p>
                </div>
              </div>
              <button
                onClick={fetchData}
                className="font-mono text-[10px] text-slate-300 hover:text-white border border-slate-600 hover:border-slate-400 px-3 py-1.5 transition-colors tracking-widest uppercase"
                style={{ borderRadius: "2px" }}
              >
                ↻ Retry
              </button>
            </div>
          )}

          {/* Metrics row */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {loading ? (
              <>
                <Skeleton className="h-24" />
                <Skeleton className="h-24" />
                <Skeleton className="h-24" />
              </>
            ) : (
              <>
                <MetricCard label="Documents Scanned" value={totalDocs} sub="TOTAL IN ORGANIZATION" />
                <MetricCard
                  label="Average Risk Index"
                  value={avgRisk !== null ? avgRisk.toFixed(1) : "—"}
                  sub="WEIGHTED ACROSS ALL DOCS"
                  color={avgRiskColor}
                />
                <MetricCard label="High-Risk Items" value={highRiskDocs} sub="SCORE ≥ 67 / 100" color={highRiskDocs > 0 ? "#C41E3A" : "#10B981"} />
              </>
            )}
          </div>

          {/* Documents table */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="font-mono text-[10px] text-slate-500 tracking-widest uppercase">
                Documents ({totalDocs})
              </span>
              <button
                onClick={() => api.listDocuments().then(setDocuments).catch(() => {})}
                className="font-mono text-[10px] text-slate-500 hover:text-slate-300 tracking-widest"
              >
                ↻ REFRESH
              </button>
            </div>
            <div className="border border-slate-700 overflow-hidden" style={{ borderRadius: "2px" }}>
              {/* Table header */}
              <div className="grid grid-cols-[2fr_1fr_1fr_1.5fr_1fr] gap-4 px-4 py-2 bg-slate-800 border-b border-slate-700">
                {["FILENAME", "TYPE", "STATUS", "RISK SCORE", "UPLOADED"].map((h) => (
                  <span key={h} className="font-mono text-[10px] text-slate-500 tracking-widest">{h}</span>
                ))}
              </div>

              {loading ? (
                <div className="divide-y divide-slate-700">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="grid grid-cols-[2fr_1fr_1fr_1.5fr_1fr] gap-4 px-4 py-3">
                      <Skeleton className="h-4 w-3/4" />
                      <Skeleton className="h-4 w-12" />
                      <Skeleton className="h-4 w-16" />
                      <Skeleton className="h-4 w-24" />
                      <Skeleton className="h-4 w-20" />
                    </div>
                  ))}
                </div>
              ) : documents.length === 0 ? (
                <div className="py-12 text-center">
                  <p className="font-mono text-xs text-slate-600 tracking-widest">NO DOCUMENTS YET — UPLOAD ONE ABOVE</p>
                </div>
              ) : (
                <div className="divide-y divide-slate-700">
                  {documents.map((doc) => (
                    <Link
                      key={doc.id}
                      href={`/documents/${doc.id}`}
                      className="grid grid-cols-[2fr_1fr_1fr_1.5fr_1fr] gap-4 px-4 py-3 hover:bg-slate-800/60 transition-colors items-center"
                    >
                      <span className="font-mono text-xs text-slate-200 truncate">{doc.title}</span>
                      <span className="font-mono text-[10px] text-slate-500 uppercase">{doc.file_type ?? "—"}</span>
                      <StatusBadge status={doc.status} />
                      <MiniRiskBar score={doc.overall_risk_score} />
                      <span className="font-mono text-[10px] text-slate-500">
                        {new Date(doc.created_at).toLocaleDateString("en-GB", {
                          day: "2-digit",
                          month: "short",
                          year: "2-digit",
                        })}
                      </span>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </div>
        </main>
      </div>

      {/* ── Mobile bottom nav ─────────────────────────────── */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 bg-slate-900 border-t border-slate-700 flex z-20">
        {[
          { href: "/dashboard", icon: "▤", label: "Docs" },
          { href: "/benchmarks", icon: "⊞", label: "Bench" },
          { href: "/policy-rules", icon: "⊟", label: "Rules" },
          { href: "/audit", icon: "◎", label: "Audit" },
        ].map(({ href, icon, label }) => (
          <Link
            key={href}
            href={href}
            className="flex-1 flex flex-col items-center justify-center py-3 text-slate-400 hover:text-slate-100 gap-1"
          >
            <span className="text-lg">{icon}</span>
            <span className="font-mono text-[9px] tracking-widest uppercase">{label}</span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
