// components/RiskBadge.tsx
import type { RiskLevel } from "@/lib/api";

interface RiskBadgeProps {
  level: RiskLevel | string;
  score?: number;
  size?: "sm" | "md";
}

const CONFIG = {
  high: {
    bg: "bg-crimson/15",
    border: "border-crimson",
    text: "text-crimson-400",
    label: "HIGH RISK",
  },
  medium: {
    bg: "bg-amber/10",
    border: "border-amber",
    text: "text-amber",
    label: "MEDIUM RISK",
  },
  low: {
    bg: "bg-emerald/10",
    border: "border-emerald",
    text: "text-emerald",
    label: "LOW RISK",
  },
  critical: {
    bg: "bg-crimson/20",
    border: "border-crimson-400",
    text: "text-crimson-400",
    label: "CRITICAL",
  },
} as const;

const FALLBACK = {
  bg: "bg-slate-700",
  border: "border-slate-500",
  text: "text-slate-300",
  label: "UNKNOWN",
};

export default function RiskBadge({ level, score, size = "md" }: RiskBadgeProps) {
  const cfg = CONFIG[level as keyof typeof CONFIG] ?? FALLBACK;
  const padding = size === "sm" ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-1 text-xs";

  return (
    <span
      className={`
        inline-flex items-center gap-1.5 border font-mono font-semibold tracking-widest
        ${cfg.bg} ${cfg.border} ${cfg.text} ${padding}
      `}
      style={{ borderRadius: "2px" }}
    >
      <span
        className={`inline-block w-1.5 h-1.5 ${cfg.text.replace("text-", "bg-")}`}
        style={{ borderRadius: "1px" }}
      />
      {cfg.label}
      {score !== undefined && (
        <span className="opacity-70">·{score}</span>
      )}
    </span>
  );
}
