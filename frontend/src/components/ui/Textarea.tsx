import React, { useId } from "react";

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  helperText?: string;
  error?: string;
}

export const Textarea: React.FC<TextareaProps> = ({
  label,
  helperText,
  error,
  required,
  rows = 3,
  id,
  className = "",
  ...props
}) => {
  const generatedId = useId();
  const textareaId = id || generatedId;
  const errorId = `${textareaId}-error`;
  const helperId = `${textareaId}-helper`;
  const describedBy = error ? errorId : helperText ? helperId : undefined;

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={textareaId} className="block text-label">
          {label}
          {required && <span className="ml-0.5 text-status-error">*</span>}
        </label>
      )}
      <textarea
        id={textareaId}
        rows={rows}
        required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        className={`input-base resize-y ${error ? "border-status-error focus:ring-status-error/20" : ""} ${className}`}
        {...props}
      />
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
