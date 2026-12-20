import React from "react";

export interface CardProps {
  title?: string;
  description?: string;
  actions?: React.ReactNode;
  footer?: React.ReactNode;
  noPadding?: boolean;
  className?: string;
  children: React.ReactNode;
}

export const Card: React.FC<CardProps> = ({
  title,
  description,
  actions,
  footer,
  noPadding = false,
  className = "",
  children,
}) => {
  const hasHeader = Boolean(title || description || actions);

  return (
    <div className={`rounded-card border border-line bg-surface shadow-card ${className}`}>
      {hasHeader && (
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            {title && <h3 className="text-card-heading">{title}</h3>}
            {description && <p className="text-caption mt-0.5">{description}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={noPadding ? "" : "p-5"}>{children}</div>
      {footer && (
        <div className="border-t border-line bg-workspace/50 px-5 py-3 rounded-b-card">
          {footer}
        </div>
      )}
    </div>
  );
};
