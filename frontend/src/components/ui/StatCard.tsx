import React from "react";
import { LucideIcon } from "lucide-react";

export type TrendDirection = "positive" | "negative" | "neutral";

export interface StatCardProps {
  label: string;
  value: string | number;
  description?: string;
  icon?: LucideIcon;
  trend?: string;
  trendDirection?: TrendDirection;
  className?: string;
}

const TREND_CLASSES: Record<TrendDirection, string> = {
  positive: "text-status-success bg-status-success-bg",
  negative: "text-status-error bg-status-error-bg",
  neutral: "text-ink-secondary bg-workspace",
};

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  description,
  icon: Icon,
  trend,
  trendDirection = "neutral",
  className = "",
}) => {
  return (
    <div className={`rounded-card border border-line bg-surface p-5 shadow-card ${className}`}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-label uppercase">{label}</p>
        {Icon && (
          <span className="rounded-lg bg-workspace p-2 text-ink-secondary">
            <Icon className="h-4 w-4" aria-hidden="true" />
          </span>
        )}
      </div>
      <div className="mt-2 flex items-baseline gap-2.5">
        <p className="text-2xl font-semibold tracking-tight text-ink">{value}</p>
        {trend && (
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TREND_CLASSES[trendDirection]}`}>
            {trend}
          </span>
        )}
      </div>
      {description && <p className="text-caption mt-1">{description}</p>}
    </div>
  );
};
