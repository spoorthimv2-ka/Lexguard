"use client";
// app/documents/[id]/page.tsx — Split-Screen Document Viewer
import { useEffect, useState, useCallback, useRef, type CSSProperties } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api, type DocumentAnalysis, type Clause, type ChatMessage } from "@/lib/api";
import { useDocumentStatus } from "@/lib/websocket";
import RiskBadge from "@/components/RiskBadge";
import RiskScoreGauge from "@/components/RiskScoreGauge";
import ClauseAccordion from "@/components/ClauseAccordion";

// ── Skeleton ────────────────────────────────────────────────
function Skeleton({ className = "", style }: { className?: string; style?: CSSProperties }) {
  return <div className={`skeleton ${className}`} style={{ borderRadius: "2px", ...style }} />;
}

// ── Highlighted text pane ───────────────────────────────────
function HighlightedText({
  clauses,
  fullText,
  selectedClauseId,
  onSelectClause,
}: {
  clauses: Clause[];
  fullText: string;
  selectedClauseId: string | null;
  onSelectClause: (id: string) => void;
}) {
  if (!fullText) {
    return (
      <div className="flex-1 flex items-center justify-center text-slate-600 font-mono text-xs">
        NO EXTRACTED TEXT AVAILABLE
      </div>
    );
  }

  // Build a list of annotated spans sorted by start_char
  type Segment = { text: string; clause?: Clause };
  const segments: Segment[] = [];

  // Sort clauses by position as proxy for ordering
  const sorted = [...clauses].sort((a, b) => a.position - b.position);

  let cursor = 0;
  for (const clause of sorted) {
    const idx = fullText.indexOf(clause.text, cursor);
    if (idx === -1) continue;
    if (idx > cursor) segments.push({ text: fullText.slice(cursor, idx) });
    segments.push({ text: clause.text, clause });
    cursor = idx + clause.text.length;
  }
  if (cursor < fullText.length) segments.push({ text: fullText.slice(cursor) });

  const riskBg = (level: string) => {
    if (level === "high") return "bg-crimson/20 border-b border-crimson/50 hover:bg-crimson/30";
    if (level === "medium") return "bg-amber/10 border-b border-amber/40 hover:bg-amber/20";
    return "bg-emerald/10 border-b border-emerald/30 hover:bg-emerald/15";
  };

  return (
    <div className="flex-1 overflow-auto p-6 leading-7 text-sm text-slate-300 font-mono whitespace-pre-wrap">
      {segments.map((seg, i) =>
        seg.clause ? (
          <span
            key={i}
            onClick={() => onSelectClause(seg.clause!.id)}
            className={`cursor-pointer transition-colors ${riskBg(seg.clause.risk_level)} ${
              selectedClauseId === seg.clause.id ? "ring-1 ring-crimson" : ""
            }`}
            title={`${seg.clause.clause_type} — ${seg.clause.risk_level.toUpperCase()} RISK`}
          >
            {seg.text}
          </span>
        ) : (
          <span key={i}>{seg.text}</span>
        )
      )}
    </div>
  );
}

// ── Chat tab ────────────────────────────────────────────────
function ContractChat({ documentId }: { documentId: string }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const send = async () => {
    if (!input.trim() || sending) return;
    const userMsg: ChatMessage = { role: "user", content: input };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);
    try {
      const reply = await api.sendChat(documentId, [...messages, userMsg]);
      setMessages((prev) => [...prev, reply]);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Chat error";
      setMessages((prev) => [...prev, { role: "assistant", content: `⚠ ${msg}` }]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-auto p-4 space-y-3">
        {messages.length === 0 && (
          <div className="text-center py-8">
            <p className="font-mono text-[10px] text-slate-600 tracking-widest">
              ASK QUESTIONS ABOUT THIS CONTRACT
            </p>
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[80%] px-3 py-2 text-xs font-mono leading-relaxed ${
                msg.role === "user"
                  ? "bg-crimson/20 border border-crimson/30 text-slate-200"
                  : "bg-slate-800 border border-slate-700 text-slate-300"
              }`}
              style={{ borderRadius: "2px" }}
            >
              {msg.content}
              {msg.cited_clauses && msg.cited_clauses.length > 0 && (
                <div className="mt-2 pt-2 border-t border-slate-700">
                  <p className="text-[9px] text-slate-500 tracking-widest mb-1">CITED CLAUSES</p>
                  {msg.cited_clauses.map((c, ci) => (
                    <span key={ci} className="text-[9px] text-slate-400 mr-2">↗ {c}</span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      {/* Input */}
      <div className="border-t border-slate-700 p-3 flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="Ask about this contract..."
          className="flex-1 bg-slate-800 border border-slate-700 text-slate-200 font-mono text-xs px-3 py-2 focus:outline-none focus:border-slate-500 placeholder:text-slate-600"
          style={{ borderRadius: "2px" }}
        />
        <button
          onClick={send}
          disabled={sending || !input.trim()}
          className="bg-crimson hover:bg-crimson-600 disabled:bg-slate-700 disabled:text-slate-500 text-white font-mono text-xs px-4 py-2 transition-colors"
          style={{ borderRadius: "2px" }}
        >
          {sending ? "…" : "SEND"}
        </button>
      </div>
    </div>
  );
}

// ── Main page ────────────────────────────────────────────────
export default function DocumentViewerPage() {
  const params = useParams();
  const router = useRouter();
  const documentId = params?.id as string;

  const [analysis, setAnalysis] = useState<DocumentAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedClauseId, setSelectedClauseId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"analysis" | "counter" | "chat">("analysis");

  const { lastEvent, isComplete } = useDocumentStatus(documentId);

  const fetchAnalysis = useCallback(async () => {
    try {
      const data = await api.getDocumentAnalysis(documentId);
      setAnalysis(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    } finally {
      setLoading(false);
    }
  }, [documentId]);

  useEffect(() => { fetchAnalysis(); }, [fetchAnalysis]);

  // Refresh when WS signals completion
  useEffect(() => {
    if (isComplete) fetchAnalysis();
  }, [isComplete, fetchAnalysis]);

  const doc = analysis?.document;
  const clauses = analysis?.clauses ?? [];
  const riskSummary = analysis?.risk_summary;
  const fullText = clauses.map((c) => c.text).join("\n\n");

  const tabs = [
    { id: "analysis", label: "CLAUSE ANALYSIS" },
    { id: "counter", label: "COUNTER-PROPOSALS" },
    { id: "chat", label: "CONTRACT CHAT" },
  ] as const;

  return (
    <div className="flex flex-col h-screen bg-obsidian overflow-hidden">
      {/* ── Top bar ─────────────────────────────────────────── */}
      <header className="h-12 bg-slate-900 border-b border-slate-700 flex items-center justify-between px-4 shrink-0">
        <div className="flex items-center gap-3">
          <Link href="/dashboard" className="font-mono text-[10px] text-slate-500 hover:text-slate-300 tracking-widest">
            ← DASHBOARD
          </Link>
          <div className="h-4 w-px bg-slate-700" />
          {loading ? (
            <Skeleton className="w-40 h-4" />
          ) : (
            <span className="font-mono text-xs text-slate-300 truncate max-w-sm">{doc?.title}</span>
          )}
        </div>
        {doc && (
          <div className="flex items-center gap-4">
            <RiskBadge
              level={
                (doc.overall_risk_score ?? 0) <= 33
                  ? "low"
                  : (doc.overall_risk_score ?? 0) <= 66
                  ? "medium"
                  : "high"
              }
              score={doc.overall_risk_score !== null ? Math.round(doc.overall_risk_score) : undefined}
            />
            <span className="font-mono text-[10px] text-slate-500 uppercase tracking-widest">{doc.status}</span>
          </div>
        )}
      </header>

      {/* ── Split screen ─────────────────────────────────── */}
      {loading ? (
        <div className="flex flex-1 gap-px bg-slate-800">
          <div className="flex-1 p-6 space-y-3 bg-obsidian">
            {[...Array(8)].map((_, i) => (
              <Skeleton key={i} className="h-4" style={{ width: `${60 + Math.random() * 40}%` }} />
            ))}
          </div>
          <div className="w-[45%] bg-obsidian p-6 space-y-3">
            <Skeleton className="h-6 w-40" />
            {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-16" />)}
          </div>
        </div>
      ) : error ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center">
            <p className="font-mono text-crimson text-sm mb-2">⚠ ERROR</p>
            <p className="font-mono text-xs text-slate-500">{error}</p>
            <button onClick={() => router.push("/dashboard")} className="mt-4 font-mono text-[10px] text-slate-400 hover:text-slate-200 tracking-widest">
              ← BACK TO DASHBOARD
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-1 overflow-hidden">
          {/* Left pane: text viewer */}
          <div className="flex-1 flex flex-col border-r border-slate-700 overflow-hidden">
            {/* Pane header */}
            <div className="flex items-center justify-between px-4 py-2 bg-slate-900 border-b border-slate-700 shrink-0">
              <span className="font-mono text-[10px] text-slate-500 tracking-widest uppercase">Document Text</span>
              <div className="flex items-center gap-3 font-mono text-[10px] text-slate-600">
                <span className="flex items-center gap-1"><span className="w-2 h-2 bg-crimson/50 inline-block" /> HIGH</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 bg-amber/40 inline-block" /> MEDIUM</span>
                <span className="flex items-center gap-1"><span className="w-2 h-2 bg-emerald/40 inline-block" /> LOW</span>
              </div>
            </div>

            {/* Risk summary strip */}
            {riskSummary && (
              <div className="flex border-b border-slate-700 bg-slate-900/50 shrink-0">
                {(["high", "medium", "low"] as const).map((level) => {
                  const count = riskSummary[level];
                  const color = level === "high" ? "text-crimson" : level === "medium" ? "text-amber" : "text-emerald";
                  return (
                    <div key={level} className="flex-1 flex items-center justify-center gap-1.5 py-1.5 border-r border-slate-700 last:border-0">
                      <span className={`font-syne text-base font-bold ${color}`}>{count}</span>
                      <span className={`font-mono text-[9px] tracking-widest ${color} opacity-70`}>{level.toUpperCase()}</span>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Highlighted text */}
            <HighlightedText
              clauses={clauses}
              fullText={fullText}
              selectedClauseId={selectedClauseId}
              onSelectClause={setSelectedClauseId}
            />
          </div>

          {/* Right pane: tabs */}
          <div className="w-[45%] flex flex-col overflow-hidden">
            {/* Tab bar */}
            <div className="flex border-b border-slate-700 bg-slate-900 shrink-0">
              {tabs.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex-1 px-3 py-2.5 font-mono text-[10px] tracking-widest transition-colors border-b-2 ${
                    activeTab === tab.id
                      ? "text-slate-100 border-crimson bg-slate-800"
                      : "text-slate-500 border-transparent hover:text-slate-300 hover:bg-slate-800/50"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* Tab content */}
            <div className="flex-1 overflow-hidden flex flex-col">
              {/* Clause Analysis */}
              {activeTab === "analysis" && (
                <div className="flex-1 overflow-auto">
                  {clauses.length === 0 ? (
                    <div className="flex flex-col items-center justify-center h-full text-slate-600">
                      <p className="font-mono text-xs tracking-widest">
                        {doc?.status === "processing" ? "⟳ ANALYSIS IN PROGRESS..." : "NO CLAUSES EXTRACTED"}
                      </p>
                    </div>
                  ) : (
                    <>
                      {/* Overall gauge */}
                      {doc?.overall_risk_score !== undefined && doc.overall_risk_score !== null && (
                        <div className="p-4 border-b border-slate-700 bg-slate-900/40">
                          <RiskScoreGauge score={doc.overall_risk_score} />
                        </div>
                      )}
                      <ClauseAccordion
                        clauses={clauses}
                        selectedClauseId={selectedClauseId}
                        onSelect={setSelectedClauseId}
                      />
                    </>
                  )}
                </div>
              )}

              {/* Counter-Proposals */}
              {activeTab === "counter" && (
                <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-4">
                  <div
                    className="border border-slate-600 px-3 py-1 font-mono text-[10px] tracking-widest text-slate-400"
                    style={{ borderRadius: "2px" }}
                  >
                    PHASE 2
                  </div>
                  <h3 className="font-syne text-lg font-semibold text-slate-200">Counter-Proposal Engine</h3>
                  <p className="font-mono text-xs text-slate-500 max-w-xs leading-relaxed">
                    AI-generated alternative clause language and negotiation positions. Coming in the next release.
                  </p>
                  <div className="w-full max-w-xs border border-slate-700 p-4 space-y-2 text-left" style={{ borderRadius: "2px" }}>
                    {["Identify problematic terms", "Generate alternative language", "Flag negotiation leverage points"].map((item) => (
                      <div key={item} className="flex items-center gap-2">
                        <span className="w-1.5 h-1.5 bg-slate-600 shrink-0" style={{ borderRadius: "1px" }} />
                        <span className="font-mono text-[10px] text-slate-600">{item}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Contract Chat */}
              {activeTab === "chat" && <ContractChat documentId={documentId} />}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
