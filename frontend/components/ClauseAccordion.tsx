"use client";
// components/ClauseAccordion.tsx
import { useState, useRef, useEffect } from "react";
import type { Clause } from "@/lib/api";
import RiskBadge from "./RiskBadge";
import RiskScoreGauge from "./RiskScoreGauge";

interface ClauseAccordionProps {
  clauses: Clause[];
  selectedClauseId?: string | null;
  onSelect?: (clauseId: string) => void;
}

interface ClauseItemProps {
  clause: Clause;
  isOpen: boolean;
  isSelected: boolean;
  onToggle: () => void;
}

function ClauseItem({ clause, isOpen, isSelected, onToggle }: ClauseItemProps) {
  const bodyRef = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(0);

  useEffect(() => {
    if (bodyRef.current) {
      setHeight(isOpen ? bodyRef.current.scrollHeight : 0);
    }
  }, [isOpen]);

  return (
    <div
      className={`border-b border-slate-700 transition-colors ${
        isSelected ? "border-l-2 border-l-crimson" : "border-l-2 border-l-transparent"
      }`}
    >
      {/* Header */}
      <button
        onClick={onToggle}
        className={`w-full flex items-center justify-between px-4 py-3 text-left hover:bg-slate-800 transition-colors ${
          isSelected ? "bg-slate-800" : ""
        }`}
      >
        <div className="flex items-center gap-3 min-w-0">
          {/* Position indicator */}
          <span className="font-mono text-[10px] text-slate-500 shrink-0 w-6">
            {String(clause.position + 1).padStart(2, "0")}
          </span>
          <span className="font-mono text-[10px] text-slate-400 uppercase tracking-wider shrink-0">
            {clause.clause_type}
          </span>
          <span className="text-slate-200 text-sm truncate">{clause.title}</span>
        </div>
        <div className="flex items-center gap-3 shrink-0 ml-4">
          <RiskBadge level={clause.risk_level} size="sm" />
          <svg
            className={`w-3.5 h-3.5 text-slate-500 transition-transform ${isOpen ? "rotate-180" : ""}`}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path strokeLinecap="square" strokeLinejoin="miter" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </div>
      </button>

      {/* Animated body */}
      <div
        style={{ height: `${height}px`, overflow: "hidden", transition: "height 0.25s ease" }}
      >
        <div ref={bodyRef} className="px-4 pb-4 pt-2 space-y-4">
          {/* Risk gauge */}
          <RiskScoreGauge score={clause.risk_score ?? 0} />

          {/* Category */}
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] text-slate-500 uppercase tracking-widest">Category</span>
            <span className="font-mono text-[10px] text-slate-300 border border-slate-600 px-2 py-0.5" style={{ borderRadius: "2px" }}>
              {clause.clause_type}
            </span>
          </div>

          {/* Summary */}
          {clause.summary && (
            <div>
              <p className="font-mono text-[10px] text-slate-500 uppercase tracking-widest mb-1">PLAIN SUMMARY</p>
              <p className="text-sm text-slate-300 leading-relaxed">{clause.summary}</p>
            </div>
          )}

          {/* Rationale */}
          {clause.risk_rationale && (
            <div className="border-l-2 border-crimson/40 pl-3">
              <p className="font-mono text-[10px] text-slate-500 uppercase tracking-widest mb-1">RISK RATIONALE</p>
              <p className="text-sm text-slate-400 leading-relaxed">{clause.risk_rationale}</p>
            </div>
          )}

          {/* Raw text */}
          <div>
            <p className="font-mono text-[10px] text-slate-500 uppercase tracking-widest mb-1">CLAUSE TEXT</p>
            <p className="text-xs text-slate-400 font-mono leading-relaxed bg-slate-800 px-3 py-2 border border-slate-700" style={{ borderRadius: "2px" }}>
              {clause.text}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ClauseAccordion({ clauses, selectedClauseId, onSelect }: ClauseAccordionProps) {
  const [openId, setOpenId] = useState<string | null>(selectedClauseId ?? null);

  useEffect(() => {
    if (selectedClauseId) setOpenId(selectedClauseId);
  }, [selectedClauseId]);

  if (!clauses.length) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-slate-500">
        <span className="font-mono text-xs tracking-widest">NO CLAUSES EXTRACTED</span>
      </div>
    );
  }

  return (
    <div className="divide-y divide-slate-700 border border-slate-700" style={{ borderRadius: "2px" }}>
      {clauses.map((clause) => (
        <ClauseItem
          key={clause.id}
          clause={clause}
          isOpen={openId === clause.id}
          isSelected={selectedClauseId === clause.id}
          onToggle={() => {
            const next = openId === clause.id ? null : clause.id;
            setOpenId(next);
            if (next) onSelect?.(next);
          }}
        />
      ))}
    </div>
  );
}
