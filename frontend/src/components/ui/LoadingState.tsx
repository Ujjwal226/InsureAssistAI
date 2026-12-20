import React from "react";
import { Loader2 } from "lucide-react";

export interface LoadingStateProps {
  label?: string;
  variant?: "spinner" | "skeleton";
  rows?: number;
  className?: string;
}

export const LoadingState: React.FC<LoadingStateProps> = ({
  label = "Loading...",
  variant = "spinner",
  rows = 3,
  className = "",
}) => {
  if (variant === "skeleton") {
    return (
      <div className={`space-y-3 ${className}`} role="status" aria-label={label}>
        {Array.from({ length: rows }).map((_, i) => (
          <div
            key={i}
            className="h-10 w-full animate-pulse rounded-lg bg-sand/30"
          />
        ))}
      </div>
    );
  }

  return (
    <div
      className={`flex items-center justify-center gap-2.5 py-6 text-sm text-ink-secondary ${className}`}
      role="status"
    >
      <Loader2 className="h-4 w-4 animate-spin text-electric" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
};
