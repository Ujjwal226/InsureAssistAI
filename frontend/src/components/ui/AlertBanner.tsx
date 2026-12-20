import React from "react";
import { AlertCircle, CheckCircle2, Info, AlertTriangle, X } from "lucide-react";

export type AlertVariant = "success" | "warning" | "error" | "info";

export interface AlertBannerProps {
  variant?: AlertVariant;
  title?: string;
  message: string;
  onDismiss?: () => void;
  className?: string;
}

const VARIANT_CONFIG: Record<
  AlertVariant,
  { container: string; icon: React.ComponentType<{ className?: string }> }
> = {
  success: {
    container: "border-status-success/30 bg-status-success-bg text-status-success",
    icon: CheckCircle2,
  },
  warning: {
    container: "border-status-warning/30 bg-status-warning-bg text-status-warning",
    icon: AlertTriangle,
  },
  error: {
    container: "border-status-error/30 bg-status-error-bg text-status-error",
    icon: AlertCircle,
  },
  info: {
    container: "border-status-info/30 bg-status-info-bg text-status-info",
    icon: Info,
  },
};

export const AlertBanner: React.FC<AlertBannerProps> = ({
  variant = "info",
  title,
  message,
  onDismiss,
  className = "",
}) => {
  const { container, icon: Icon } = VARIANT_CONFIG[variant];

  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      className={`flex items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm ${container} ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div>
          {title && <p className="font-semibold">{title}</p>}
          <p className={title ? "mt-0.5 text-xs opacity-90" : ""}>{message}</p>
        </div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss alert"
          className="rounded p-0.5 opacity-75 hover:opacity-100"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
};
