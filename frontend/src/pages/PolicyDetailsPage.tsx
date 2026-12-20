import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Calendar,
  FileText,
  Mail,
  Phone,
  RefreshCw,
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
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
} from "../components/ui";

interface PolicyDetail {
  id: string;
  customer_id: string;
  policy_number: string;
  policy_type: string;
  status: string;
  coverage_amount: string;
  deductible: string;
  premium: string;
  start_date: string;
  end_date: string;
}

interface CustomerDetail {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
}

interface ClaimItem {
  id: string;
  claim_number: string;
  status: string;
  claimed_amount: string;
  incident_date: string;
}

interface PolicyDocItem {
  id: string;
  file_name: string;
  version: number;
  status: string;
  chunk_count: number;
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

function computeDurationDays(start: string, end: string): string {
  const s = new Date(start);
  const e = new Date(end);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime())) return "—";
  const days = Math.round((e.getTime() - s.getTime()) / 86400000);
  return `${days} days`;
}

export const PolicyDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [policy, setPolicy] = useState<PolicyDetail | null>(null);
  const [customer, setCustomer] = useState<CustomerDetail | null>(null);
  const [claims, setClaims] = useState<ClaimItem[]>([]);
  const [docs, setDocs] = useState<PolicyDocItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [claimsError, setClaimsError] = useState("");

  const loadPolicy = useCallback(
    async (signal?: AbortSignal) => {
      if (!id) return;
      setLoading(true);
      setError("");
      setClaimsError("");

      let loadedPolicy: PolicyDetail;
      try {
        const pRes = await api.get<PolicyDetail>(`/policies/${id}`, { signal });
        if (signal?.aborted) return;
        loadedPolicy = pRes.data;
        setPolicy(loadedPolicy);
      } catch (err: unknown) {
        if (signal?.aborted || (err as { code?: string })?.code === "ERR_CANCELED") {
          return;
        }
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 404) {
          setError("Policy not found.");
        } else {
          const detail =
            (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
            "Failed to load policy details.";
          setError(detail);
        }
        if (!signal?.aborted) setLoading(false);
        return;
      }

      const [cRes, clRes, dRes] = await Promise.allSettled([
        api.get<CustomerDetail>(`/customers/${loadedPolicy.customer_id}`, { signal }),
        api.get<ClaimItem[]>(`/claims`, { params: { policy_id: id }, signal }),
        api.get<PolicyDocItem[]>(`/documents`, { params: { policy_id: id }, signal }),
      ]);

      if (signal?.aborted) return;

      if (cRes.status === "fulfilled") {
        setCustomer(cRes.value.data);
      }
      if (clRes.status === "fulfilled") {
        setClaims(clRes.value.data);
      } else if ((clRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
        setClaimsError("Failed to load related claims.");
      }
      if (dRes.status === "fulfilled") {
        setDocs(dRes.value.data);
      }

      setLoading(false);
    },
    [id]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadPolicy(controller.signal);
    return () => controller.abort();
  }, [loadPolicy]);

  const claimColumns: DataTableColumn<ClaimItem>[] = [
    {
      key: "claim_number",
      header: "Claim #",
      render: (row) => <span className="font-medium text-ink">{row.claim_number}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "claimed_amount",
      header: "Claimed",
      render: (row) => <span className="text-ink">{formatCurrency(row.claimed_amount)}</span>,
    },
    {
      key: "incident_date",
      header: "Incident Date",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.incident_date)}</span>,
    },
  ];

  const docColumns: DataTableColumn<PolicyDocItem>[] = [
    {
      key: "file_name",
      header: "File",
      render: (row) => <span className="font-medium text-ink">{row.file_name}</span>,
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
      key: "chunk_count",
      header: "Chunks",
      render: (row) => <span className="text-ink-secondary">{row.chunk_count}</span>,
    },
  ];

  if (loading && !policy) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Policy Details"
          breadcrumbs={[{ label: "Policies", to: "/policies" }, { label: "Details" }]}
        />
        <Card>
          <LoadingState label="Loading policy details..." />
        </Card>
      </div>
    );
  }

  if (error && !policy) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Policy Details"
          breadcrumbs={[{ label: "Policies", to: "/policies" }, { label: "Not Found" }]}
          actions={
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/policies")}>
              Back to Policies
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
        title={policy?.policy_number || "Policy Details"}
        description={`${policy?.policy_type ? policy.policy_type.toUpperCase() : "Insurance"} policy coverage and associated records.`}
        breadcrumbs={[
          { label: "Policies", to: "/policies" },
          { label: policy?.policy_number || "Details" },
        ]}
        actions={
          <>
            {policy && <StatusBadge status={policy.status} />}
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/policies")}>
              Back
            </Button>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadPolicy()}
              loading={loading}
            >
              Refresh
            </Button>
          </>
        }
      />

      {policy && (
        <>
          {/* Policy Overview */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <StatCard
              label="Coverage Amount"
              value={formatCurrency(policy.coverage_amount)}
              description={`Type: ${policy.policy_type}`}
              icon={Shield}
            />
            <StatCard
              label="Deductible"
              value={formatCurrency(policy.deductible)}
              description="Per-claim deductible"
              icon={FileText}
            />
            <StatCard
              label="Premium"
              value={formatCurrency(policy.premium)}
              description={`Duration: ${computeDurationDays(policy.start_date, policy.end_date)}`}
              icon={Calendar}
            />
          </div>

          {/* Policyholder & Duration */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card
              title="Policyholder Information"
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
                <p className="text-caption">Policyholder details unavailable.</p>
              )}
            </Card>

            <Card title="Policy Duration">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <p className="text-label">Start Date</p>
                  <p className="text-body font-medium">{formatDate(policy.start_date)}</p>
                </div>
                <div>
                  <p className="text-label">End Date</p>
                  <p className="text-body font-medium">{formatDate(policy.end_date)}</p>
                </div>
                <div>
                  <p className="text-label">Term Length</p>
                  <p className="text-body font-medium">
                    {computeDurationDays(policy.start_date, policy.end_date)}
                  </p>
                </div>
              </div>
            </Card>
          </div>

          {/* Related Claims & Policy PDFs */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card title={`Related Claims (${claims.length})`} noPadding>
              {claimsError ? (
                <div className="p-4">
                  <AlertBanner variant="error" message={claimsError} />
                </div>
              ) : (
                <DataTable
                  columns={claimColumns}
                  rows={claims}
                  keyExtractor={(r) => r.id}
                  loading={loading}
                  onRowClick={(r) => navigate(`/claims/${r.id}`)}
                  emptyTitle="No claims found"
                  emptyDescription="No claims have been filed under this policy."
                />
              )}
            </Card>

            <Card
              title={`Policy Documents (${docs.length})`}
              noPadding
              actions={
                <Link to="/assistant" className="text-xs font-medium text-electric hover:underline">
                  Ask Policy Assistant →
                </Link>
              }
            >
              <DataTable
                columns={docColumns}
                rows={docs}
                keyExtractor={(r) => r.id}
                loading={loading}
                onRowClick={() => navigate("/documents")}
                emptyTitle="No policy PDFs uploaded"
                emptyDescription="Upload a policy PDF on the Documents page."
              />
            </Card>
          </div>
        </>
      )}
    </div>
  );
};
