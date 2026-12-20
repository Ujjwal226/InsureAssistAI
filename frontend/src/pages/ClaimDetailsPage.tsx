import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Calendar,
  DollarSign,
  FileText,
  Mail,
  Phone,
  RefreshCw,
  SearchCheck,
  Shield,
  User,
} from "lucide-react";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  DataTable,
  DataTableColumn,
  Input,
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
} from "../components/ui";

interface ClaimDetail {
  id: string;
  claim_number: string;
  policy_id: string;
  customer_id: string;
  status: string;
  incident_date: string;
  description: string;
  claimed_amount: string;
  approved_amount: string | null;
  created_at: string;
}

interface CustomerDetail {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
}

interface PolicyDetail {
  id: string;
  policy_number: string;
  policy_type: string;
  status: string;
  coverage_amount: string;
  deductible: string;
}

interface ClaimDocItem {
  id: string;
  file_name: string;
  document_type: string;
  uploaded_at: string;
}

interface ClaimDocsSummary {
  claim_id: string;
  policy_type: string;
  required_documents: string[];
  submitted_documents: ClaimDocItem[];
  missing_documents: string[];
}

interface EscalationItem {
  id: string;
  claim_id: string;
  reason: string;
  priority: string;
  status: string;
  created_at: string;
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

function formatCurrency(val: string): string {
  const num = Number(val);
  if (Number.isNaN(num)) return val;
  return num.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export const ClaimDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [claim, setClaim] = useState<ClaimDetail | null>(null);
  const [customer, setCustomer] = useState<CustomerDetail | null>(null);
  const [policy, setPolicy] = useState<PolicyDetail | null>(null);
  const [docSummary, setDocSummary] = useState<ClaimDocsSummary | null>(null);
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [docsError, setDocsError] = useState("");
  const [escError, setEscError] = useState("");

  const [docType, setDocType] = useState("police_report");
  const [submittingDoc, setSubmittingDoc] = useState(false);
  const [docSubmitError, setDocSubmitError] = useState("");

  const loadClaim = useCallback(
    async (signal?: AbortSignal) => {
      if (!id) return;
      setLoading(true);
      setError("");
      setDocsError("");
      setEscError("");

      let loadedClaim: ClaimDetail;
      try {
        const cRes = await api.get<ClaimDetail>(`/claims/${id}`, { signal });
        if (signal?.aborted) return;
        loadedClaim = cRes.data;
        setClaim(loadedClaim);
      } catch (err: unknown) {
        if (signal?.aborted || (err as { code?: string })?.code === "ERR_CANCELED") {
          return;
        }
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 404) {
          setError("Claim not found.");
        } else {
          const detail =
            (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
            "Failed to load claim details.";
          setError(detail);
        }
        if (!signal?.aborted) setLoading(false);
        return;
      }

      const [custRes, polRes, docsRes, escRes] = await Promise.allSettled([
        api.get<CustomerDetail>(`/customers/${loadedClaim.customer_id}`, { signal }),
        api.get<PolicyDetail>(`/policies/${loadedClaim.policy_id}`, { signal }),
        api.get<ClaimDocsSummary>(`/claims/${id}/documents`, { signal }),
        api.get<EscalationItem[]>(`/escalations`, { params: { claim_id: id }, signal }),
      ]);

      if (signal?.aborted) return;

      if (custRes.status === "fulfilled") setCustomer(custRes.value.data);
      if (polRes.status === "fulfilled") setPolicy(polRes.value.data);

      if (docsRes.status === "fulfilled") {
        setDocSummary(docsRes.value.data);
      } else if ((docsRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
        setDocsError("Failed to load claim documents.");
      }

      if (escRes.status === "fulfilled") {
        setEscalations(escRes.value.data);
      } else if ((escRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
        setEscError("Failed to load escalations.");
      }

      setLoading(false);
    },
    [id]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadClaim(controller.signal);
    return () => controller.abort();
  }, [loadClaim]);

  const handleSubmitDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !docType.trim()) return;
    setSubmittingDoc(true);
    setDocSubmitError("");
    try {
      const cleanType = docType.trim();
      await api.post(`/claims/${id}/documents`, {
        file_name: `${cleanType}.pdf`,
        file_type: "application/pdf",
        file_path: `/uploads/claims/${id}/${cleanType}.pdf`,
        document_type: cleanType,
      });
      await loadClaim();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to submit document.";
      setDocSubmitError(detail);
    } finally {
      setSubmittingDoc(false);
    }
  };

  const docColumns: DataTableColumn<ClaimDocItem>[] = [
    {
      key: "file_name",
      header: "File",
      render: (row) => <span className="font-medium text-ink">{row.file_name}</span>,
    },
    {
      key: "document_type",
      header: "Type",
      render: (row) => <span className="text-ink-secondary">{row.document_type}</span>,
    },
    {
      key: "uploaded_at",
      header: "Uploaded",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.uploaded_at)}</span>,
    },
  ];

  const escalationColumns: DataTableColumn<EscalationItem>[] = [
    {
      key: "reason",
      header: "Reason",
      render: (row) => <span className="text-ink">{row.reason}</span>,
    },
    {
      key: "priority",
      header: "Priority",
      render: (row) => <StatusBadge status={row.priority} />,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "created_at",
      header: "Created",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.created_at)}</span>,
    },
  ];

  if (loading && !claim) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Claim Details"
          breadcrumbs={[{ label: "Claims", to: "/claims" }, { label: "Details" }]}
        />
        <Card>
          <LoadingState label="Loading claim details..." />
        </Card>
      </div>
    );
  }

  if (error && !claim) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Claim Details"
          breadcrumbs={[{ label: "Claims", to: "/claims" }, { label: "Not Found" }]}
          actions={
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/claims")}>
              Back to Claims
            </Button>
          }
        />
        <AlertBanner variant="error" message={error} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={claim?.claim_number || "Claim Details"}
        description="Claim summary, policyholder details, documentation, and escalations."
        breadcrumbs={[
          { label: "Claims", to: "/claims" },
          { label: claim?.claim_number || "Details" },
        ]}
        actions={
          <>
            {claim && <StatusBadge status={claim.status} />}
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/claims")}>
              Back
            </Button>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadClaim()}
              loading={loading}
            >
              Refresh
            </Button>
            {claim && (
              <Button
                variant="primary"
                size="sm"
                icon={SearchCheck}
                onClick={() => navigate(`/investigate?claimId=${claim.id}`)}
              >
                Investigate Claim
              </Button>
            )}
          </>
        }
      />

      {claim && (
        <>
          {/* Claim Overview */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard
              label="Claimed Amount"
              value={formatCurrency(claim.claimed_amount)}
              description={
                claim.approved_amount
                  ? `Approved: ${formatCurrency(claim.approved_amount)}`
                  : "Pending determination"
              }
              icon={DollarSign}
            />
            <StatCard
              label="Incident Date"
              value={formatDate(claim.incident_date)}
              description={`Filed: ${formatDate(claim.created_at)}`}
              icon={Calendar}
            />
            <StatCard
              label="Submitted Documents"
              value={docSummary ? docSummary.submitted_documents.length : "—"}
              description={
                docSummary
                  ? `${docSummary.missing_documents.length} missing of ${docSummary.required_documents.length} required`
                  : "Loading..."
              }
              icon={FileText}
            />
          </div>

          <Card title="Claim Description">
            <p className="text-body">{claim.description}</p>
          </Card>

          {/* Customer & Policy Information */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card
              title="Customer Information"
              actions={
                customer && (
                  <Link
                    to={`/customers/${customer.id}`}
                    className="text-xs font-medium text-electric hover:underline"
                  >
                    View Customer →
                  </Link>
                )
              }
            >
              {customer ? (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div className="flex items-start gap-2">
                    <User className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="text-label">Full Name</p>
                      <p className="text-body font-medium">{customer.full_name}</p>
                    </div>
                  </div>
                  <div className="flex items-start gap-2">
                    <Mail className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="text-label">Email</p>
                      <p className="text-body break-all">{customer.email}</p>
                    </div>
                  </div>
                  <div className="flex items-start gap-2">
                    <Phone className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="text-label">Phone</p>
                      <p className="text-body">{customer.phone || "—"}</p>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-caption">Customer details unavailable.</p>
              )}
            </Card>

            <Card
              title="Policy Information"
              actions={
                policy && (
                  <Link
                    to={`/policies/${policy.id}`}
                    className="text-xs font-medium text-electric hover:underline"
                  >
                    View Policy →
                  </Link>
                )
              }
            >
              {policy ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                  <div>
                    <p className="text-label">Policy #</p>
                    <p className="text-body font-medium">{policy.policy_number}</p>
                  </div>
                  <div>
                    <p className="text-label">Type</p>
                    <p className="text-body capitalize">{policy.policy_type}</p>
                  </div>
                  <div>
                    <p className="text-label">Status</p>
                    <StatusBadge status={policy.status} />
                  </div>
                  <div>
                    <p className="text-label">Coverage</p>
                    <p className="text-body">{formatCurrency(policy.coverage_amount)}</p>
                  </div>
                  <div>
                    <p className="text-label">Deductible</p>
                    <p className="text-body">{formatCurrency(policy.deductible)}</p>
                  </div>
                  <div className="flex items-center">
                    <Shield className="h-4 w-4 text-ink-secondary" aria-hidden="true" />
                  </div>
                </div>
              ) : (
                <p className="text-caption">Policy details unavailable.</p>
              )}
            </Card>
          </div>

          {/* Claim Documents */}
          <Card title="Claim Documentation" noPadding>
            {docsError ? (
              <div className="p-4">
                <AlertBanner variant="error" message={docsError} />
              </div>
            ) : (
              <>
                {docSummary && (
                  <div className="border-b border-line bg-workspace/40 px-5 py-3 text-xs space-y-1">
                    <p>
                      <span className="font-semibold text-ink">Required ({docSummary.policy_type}):</span>{" "}
                      <span className="text-ink-secondary">{docSummary.required_documents.join(", ")}</span>
                    </p>
                    <p>
                      <span className="font-semibold text-status-warning">Missing:</span>{" "}
                      <span className="text-status-warning">
                        {docSummary.missing_documents.join(", ") || "None"}
                      </span>
                    </p>
                  </div>
                )}
                <DataTable
                  columns={docColumns}
                  rows={docSummary?.submitted_documents || []}
                  keyExtractor={(r) => r.id}
                  loading={loading}
                  emptyTitle="No documents submitted"
                  emptyDescription="Record a submitted claim document below."
                />
                <form
                  onSubmit={handleSubmitDoc}
                  className="flex flex-col gap-3 border-t border-line p-4 sm:flex-row sm:items-end"
                >
                  <div className="flex-1 sm:max-w-xs">
                    <Input
                      label="Record Submitted Document Type"
                      value={docType}
                      onChange={(e) => setDocType(e.target.value)}
                      placeholder="e.g. police_report"
                      error={docSubmitError}
                    />
                  </div>
                  <Button type="submit" variant="secondary" size="md" loading={submittingDoc}>
                    Record Document
                  </Button>
                </form>
              </>
            )}
          </Card>

          {/* Escalations */}
          <Card title={`Escalations (${escalations.length})`} noPadding>
            {escError ? (
              <div className="p-4">
                <AlertBanner variant="error" message={escError} />
              </div>
            ) : (
              <DataTable
                columns={escalationColumns}
                rows={escalations}
                keyExtractor={(r) => r.id}
                loading={loading}
                emptyTitle="No escalations"
                emptyDescription="This claim has not been escalated."
              />
            )}
          </Card>
        </>
      )}
    </div>
  );
};
