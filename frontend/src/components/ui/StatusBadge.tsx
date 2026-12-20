import React from "react";

export interface StatusBadgeProps {
  status?: string | null;
  className?: string;
}

const STATUS_STYLES: Record<string, string> = {
  active: "bg-status-success-bg text-status-success",
  approved: "bg-status-success-bg text-status-success",
  resolved: "bg-status-success-bg text-status-success",
  completed: "bg-status-success-bg text-status-success",
  settled: "bg-status-success-bg text-status-success",
  pending: "bg-status-warning-bg text-status-warning",
  submitted: "bg-status-info-bg text-status-info",
  under_review: "bg-status-info-bg text-status-info",
  processing: "bg-status-info-bg text-status-info",
  escalated: "bg-status-warning-bg text-status-warning",
  open: "bg-status-warning-bg text-status-warning",
  in_progress: "bg-status-info-bg text-status-info",
  rejected: "bg-status-error-bg text-status-error",
  failed: "bg-status-error-bg text-status-error",
  cancelled: "bg-status-error-bg text-status-error",
  expired: "bg-status-error-bg text-status-error",
  draft: "bg-workspace text-ink-secondary border border-line",
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, className = "" }) => {
  const normalized = (status || "unknown").toLowerCase().trim();
  const style = STATUS_STYLES[normalized] || "bg-workspace text-ink-secondary border border-line";
  const label = normalized.replace(/_/g, " ");

  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${style} ${className}`}
    >
      {label}
    </span>
  );
};
