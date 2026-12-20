import React from "react";
import { EmptyState } from "./EmptyState";
import { LoadingState } from "./LoadingState";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  render: (row: T) => React.ReactNode;
  className?: string;
}

export interface DataTableProps<T> {
  columns: DataTableColumn<T>[];
  rows: T[];
  keyExtractor: (row: T) => string;
  onRowClick?: (row: T) => void;
  loading?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  actions?: (row: T) => React.ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  keyExtractor,
  onRowClick,
  loading = false,
  emptyTitle = "No records found",
  emptyDescription = "There are no items to display right now.",
  actions,
}: DataTableProps<T>) {
  if (loading) {
    return (
      <div className="rounded-card border border-line bg-surface p-8 shadow-card">
        <LoadingState label="Loading records..." />
      </div>
    );
  }

  if (rows.length === 0) {
    return (
      <div className="rounded-card border border-line bg-surface p-8 shadow-card">
        <EmptyState title={emptyTitle} description={emptyDescription} />
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-card border border-line bg-surface shadow-card">
      <table className="w-full border-collapse text-left text-sm">
        <thead className="border-b border-line bg-workspace/70 text-xs font-semibold uppercase tracking-wide text-ink-secondary">
          <tr>
            {columns.map((col) => (
              <th key={col.key} scope="col" className={`px-4 py-3 ${col.className || ""}`}>
                {col.header}
              </th>
            ))}
            {actions && (
              <th scope="col" className="px-4 py-3 text-right">
                Actions
              </th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr
              key={keyExtractor(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={
                onRowClick
                  ? "cursor-pointer transition-colors hover:bg-workspace/60"
                  : "transition-colors hover:bg-workspace/30"
              }
            >
              {columns.map((col) => (
                <td key={col.key} className={`px-4 py-3 text-ink ${col.className || ""}`}>
                  {col.render(row)}
                </td>
              ))}
              {actions && (
                <td
                  className="px-4 py-3 text-right"
                  onClick={(e) => e.stopPropagation()}
                >
                  {actions(row)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
