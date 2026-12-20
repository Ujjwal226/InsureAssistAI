import React, { useId } from "react";
import { LucideIcon } from "lucide-react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  leadingIcon?: LucideIcon;
  trailingIcon?: LucideIcon;
}

export const Input: React.FC<InputProps> = ({
  label,
  helperText,
  error,
  leadingIcon: LeadingIcon,
  trailingIcon: TrailingIcon,
  required,
  id,
  className = "",
  ...props
}) => {
  const generatedId = useId();
  const inputId = id || generatedId;
  const errorId = `${inputId}-error`;
  const helperId = `${inputId}-helper`;
  const describedBy = error ? errorId : helperText ? helperId : undefined;

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-label">
          {label}
          {required && <span className="ml-0.5 text-status-error">*</span>}
        </label>
      )}
      <div className="relative">
        {LeadingIcon && (
          <LeadingIcon
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary"
            aria-hidden="true"
          />
        )}
        <input
          id={inputId}
          required={required}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          className={`input-base ${LeadingIcon ? "pl-9" : ""} ${TrailingIcon ? "pr-9" : ""} ${
            error ? "border-status-error focus:ring-status-error/20" : ""
          } ${className}`}
          {...props}
        />
        {TrailingIcon && (
          <TrailingIcon
            className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary"
            aria-hidden="true"
          />
        )}
      </div>
      {error ? (
        <p id={errorId} className="text-xs text-status-error" role="alert">
          {error}
        </p>
      ) : helperText ? (
        <p id={helperId} className="text-caption">{helperText}</p>
      ) : null}
    </div>
  );
};
