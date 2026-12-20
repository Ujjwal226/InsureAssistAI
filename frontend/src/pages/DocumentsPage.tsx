import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  FolderOpen,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  DataTable,
  DataTableColumn,
  Input,
  Modal,
  PageHeader,
  Select,
  StatCard,
  StatusBadge,
} from "../components/ui";

interface PolicyDocItem {
  id: string;
  policy_id: string;
  file_name: string;
  version: number;
  status: string;
  page_count: number;
  chunk_count: number;
  storage_backend: string | null;
  created_at: string;
}

interface PolicyItem {
  id: string;
  policy_number: string;
  policy_type: string;
}

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export const DocumentsPage: React.FC = () => {
  const [docs, setDocs] = useState<PolicyDocItem[]>([]);
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Upload modal
  const [uploadOpen, setUploadOpen] = useState(false);
  const [policyId, setPolicyId] = useState("");
  const [version, setVersion] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");

  // Delete confirmation modal
  const [deleteTarget, setDeleteTarget] = useState<PolicyDocItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    const [dRes, pRes] = await Promise.allSettled([
      api.get<PolicyDocItem[]>("/documents", { signal }),
      api.get<PolicyItem[]>("/policies", { signal }),
    ]);
    if (signal?.aborted) return;

    if (dRes.status === "fulfilled") {
      setDocs(dRes.value.data);
    } else if ((dRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
      const detail =
        (dRes.reason as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to load policy documents.";
      setError(detail);
    }

    if (pRes.status === "fulfilled") {
      setPolicies(pRes.value.data);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadData(controller.signal);
    return () => controller.abort();
  }, [loadData]);

  const policyMap = useMemo(
    () => new Map(policies.map((p) => [p.id, p.policy_number])),
    [policies]
  );

  const kpis = useMemo(() => {
    let completed = 0;
    let pendingOrFailed = 0;
    let totalChunks = 0;
    for (const d of docs) {
      if (d.status === "completed") completed += 1;
      else pendingOrFailed += 1;
      totalChunks += d.chunk_count || 0;
    }
    return { total: docs.length, completed, pendingOrFailed, totalChunks };
  }, [docs]);

  const filteredDocs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return docs.filter((d) => {
      if (statusFilter && d.status !== statusFilter) return false;
      if (!q) return true;
      const polNum = (policyMap.get(d.policy_id) || "").toLowerCase();
      return d.file_name.toLowerCase().includes(q) || polNum.includes(q);
    });
  }, [docs, statusFilter, search, policyMap]);

  const handleUpload = async () => {
    if (!policyId || !file) {
      setUploadError("Please select a policy and a PDF file.");
      return;
    }
    setUploading(true);
    setUploadError("");
    setSuccess("");
    const form = new FormData();
    form.append("policy_id", policyId);
    if (version.trim()) form.append("version", version.trim());
    form.append("file", file);

    try {
      await api.post("/documents/upload", form);
      setFile(null);
      setVersion("");
      setUploadOpen(false);
      setSuccess("Policy PDF uploaded and indexed successfully.");
      await loadData();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Upload failed.";
      setUploadError(detail);
    } finally {
      setUploading(false);
    }
  };

  const handleDownload = async (doc: PolicyDocItem) => {
    setError("");
    try {
      const resp = await api.get(`/documents/${doc.id}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(resp.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.file_name;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to download document.";
      setError(detail);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError("");
    setSuccess("");
    try {
      await api.delete(`/documents/${deleteTarget.id}`);
      setDeleteTarget(null);
      setSuccess("Document deleted.");
      await loadData();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to delete document.";
      setError(detail);
    } finally {
      setDeleting(false);
    }
  };

  const columns: DataTableColumn<PolicyDocItem>[] = [
    {
      key: "file_name",
      header: "Document",
      render: (row) => <span className="font-medium text-ink">{row.file_name}</span>,
    },
    {
      key: "policy",
      header: "Policy",
      render: (row) => (
        <Link
          to={`/policies/${row.policy_id}`}
          className="text-electric hover:underline"
        >
          {policyMap.get(row.policy_id) || "View Policy"}
        </Link>
      ),
    },
    {
      key: "version",
      header: "Version",
      render: (row) => <span className="text-ink-secondary">v{row.version}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "chunks",
      header: "Pages / Chunks",
      render: (row) => (
        <span className="text-xs text-ink-secondary">
          {row.page_count}p / {row.chunk_count}c
        </span>
      ),
    },
    {
      key: "created_at",
      header: "Uploaded",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.created_at)}</span>,
    },
  ];

  const hasFilters = Boolean(search || statusFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        description="Manage ingested policy PDFs, vector chunks, and durable storage."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadData()}
              loading={loading}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={Upload}
              onClick={() => {
                setUploadError("");
                setUploadOpen(true);
              }}
            >
              Upload Policy PDF
            </Button>
          </>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError("")} />}
      {success && <AlertBanner variant="success" message={success} onDismiss={() => setSuccess("")} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total Policy PDFs" value={kpis.total} icon={FolderOpen} />
        <StatCard label="Indexed" value={kpis.completed} icon={CheckCircle2} />
        <StatCard label="Pending / Failed" value={kpis.pendingOrFailed} icon={AlertTriangle} />
        <StatCard label="Vector Chunks" value={kpis.totalChunks} icon={FileText} />
      </div>

      <Card noPadding>
        <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:flex lg:flex-1 lg:items-center">
            <div className="lg:w-72">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search filename or policy #..."
                leadingIcon={Search}
                aria-label="Search documents"
              />
            </div>
            <div className="lg:w-44">
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                options={[
                  { label: "All Statuses", value: "" },
                  { label: "Completed", value: "completed" },
                  { label: "Processing", value: "processing" },
                  { label: "Pending", value: "pending" },
                  { label: "Failed", value: "failed" },
                ]}
              />
            </div>
          </div>
          <div className="flex items-center gap-3 text-xs text-ink-secondary">
            <span>
              Showing {filteredDocs.length} of {docs.length} documents
            </span>
            {hasFilters && (
              <Button
                variant="ghost"
                size="sm"
                icon={X}
                onClick={() => {
                  setSearch("");
                  setStatusFilter("");
                }}
              >
                Clear
              </Button>
            )}
          </div>
        </div>

        <DataTable
          columns={columns}
          rows={filteredDocs}
          keyExtractor={(r) => r.id}
          loading={loading}
          emptyTitle={hasFilters ? "No matching documents" : "No policy documents uploaded"}
          emptyDescription={
            hasFilters
              ? "Try adjusting your search or status filter."
              : "Upload a policy PDF to enable RAG search and claim investigation."
          }
          actions={(row) => (
            <div className="flex items-center justify-end gap-2">
              <Button
                variant="ghost"
                size="sm"
                icon={Download}
                onClick={() => handleDownload(row)}
                aria-label={`Download ${row.file_name}`}
              >
                Download
              </Button>
              <Button
                variant="ghost"
                size="sm"
                icon={Trash2}
                onClick={() => setDeleteTarget(row)}
                aria-label={`Delete ${row.file_name}`}
                className="text-status-error hover:bg-status-error-bg"
              >
                Delete
              </Button>
            </div>
          )}
        />
      </Card>

      {/* Upload Modal */}
      <Modal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        title="Upload Policy PDF"
        description="Ingest a policy PDF into durable storage and pgvector."
        onConfirm={handleUpload}
        confirmLabel="Upload & Index"
        loading={uploading}
      >
        <div className="space-y-4">
          {uploadError && <AlertBanner variant="error" message={uploadError} />}
          <Select
            label="Policy"
            required
            placeholder="Select a policy..."
            value={policyId}
            onChange={(e) => setPolicyId(e.target.value)}
            options={policies.map((p) => ({
              label: `${p.policy_number} (${p.policy_type})`,
              value: p.id,
            }))}
          />
          <Input
            label="Version (optional)"
            type="number"
            min="1"
            placeholder="Auto-increment if blank"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
          />
          <div className="space-y-1.5">
            <label className="block text-label">
              PDF File <span className="text-status-error">*</span>
            </label>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-ink-secondary file:mr-3 file:rounded-lg file:border file:border-line file:bg-workspace file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink hover:file:bg-sand/40"
            />
          </div>
        </div>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Policy Document"
        description="This removes the document metadata, stored PDF, and vector chunks."
        onConfirm={handleConfirmDelete}
        confirmLabel="Delete"
        destructive
        loading={deleting}
      >
        <p className="text-body">
          Are you sure you want to delete{" "}
          <span className="font-semibold">{deleteTarget?.file_name}</span> (v
          {deleteTarget?.version})?
        </p>
      </Modal>
    </div>
  );
};
