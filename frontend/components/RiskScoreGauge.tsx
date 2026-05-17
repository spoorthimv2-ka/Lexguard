"use client";
// components/RiskScoreGauge.tsx
import { useEffect, useRef, useState } from "react";

interface RiskScoreGaugeProps {
  score: number; // 0-100
  showLabel?: boolean;
  height?: number;
}

function scoreToColor(score: number): string {
  if (score <= 33) return "#10B981"; // emerald
  if (score <= 66) return "#F59E0B"; // amber
  return "#C41E3A"; // crimson
}

function scoreToLabel(score: number): string {
  if (score <= 33) return "LOW";
  if (score <= 66) return "MEDIUM";
  return "HIGH";
}

export default function RiskScoreGauge({
  score,
  showLabel = true,
  height = 6,
}: RiskScoreGaugeProps) {
  const clamped = Math.min(100, Math.max(0, score));
  const color = scoreToColor(clamped);
  const label = scoreToLabel(clamped);
  const [animated, setAnimated] = useState(0);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number | null>(null);

  useEffect(() => {
    const duration = 800;
    const target = clamped;
    startRef.current = null;

    const step = (ts: number) => {
      if (!startRef.current) startRef.current = ts;
      const elapsed = ts - startRef.current;
      const progress = Math.min(elapsed / duration, 1);
      // ease-out cubic
      const eased = 1 - Math.pow(1 - progress, 3);
      setAnimated(target * eased);
      if (progress < 1) rafRef.current = requestAnimationFrame(step);
    };

    rafRef.current = requestAnimationFrame(step);
    return () => { if (rafRef.current) cancelAnimationFrame(rafRef.current); };
  }, [clamped]);

  return (
    <div className="w-full">
      {showLabel && (
        <div className="flex justify-between items-center mb-1">
          <span className="font-mono text-[10px] tracking-widest text-slate-400">
            RISK SCORE
          </span>
          <span
            className="font-mono text-xs font-bold tracking-widest"
            style={{ color }}
          >
            {Math.round(animated)}/100 · {label}
          </span>
        </div>
      )}
      {/* Track */}
      <div
        className="w-full bg-slate-700 relative overflow-hidden"
        style={{ height: `${height}px`, borderRadius: "2px" }}
      >
        {/* Tick marks */}
        {[33, 66].map((tick) => (
          <div
            key={tick}
            className="absolute top-0 bottom-0 w-px bg-slate-600"
            style={{ left: `${tick}%` }}
          />
        ))}
        {/* Fill */}
        <div
          className="absolute top-0 left-0 bottom-0 transition-none"
          style={{
            width: `${animated}%`,
            backgroundColor: color,
            borderRadius: "2px",
            boxShadow: `0 0 8px ${color}60`,
          }}
        />
      </div>
      {/* Scale labels */}
      <div className="flex justify-between mt-0.5">
        <span className="font-mono text-[9px] text-slate-500">0</span>
        <span className="font-mono text-[9px] text-emerald text-center" style={{ marginLeft: "27%", marginRight: "auto" }}>LOW</span>
        <span className="font-mono text-[9px] text-amber">MED</span>
        <span className="font-mono text-[9px] text-crimson">HIGH</span>
        <span className="font-mono text-[9px] text-slate-500">100</span>
      </div>
    </div>
  );
}
