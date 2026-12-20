import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Calendar, Mail, Phone, RefreshCw, User } from "lucide-react";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  DataTable,
  DataTableColumn,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui";

interface CustomerDetail {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
  created_at: string;
}

interface PolicyItem {
  id: string;
  policy_number: string;
  policy_type: string;
  status: string;
  coverage_amount: string;
  start_date: string;
  end_date: string;
}

interface ClaimItem {
  id: string;
  claim_number: string;
  policy_id: string;
  status: string;
  claimed_amount: string;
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

export const CustomerDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [customer, setCustomer] = useState<CustomerDetail | null>(null);
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [claims, setClaims] = useState<ClaimItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [policiesError, setPoliciesError] = useState("");
  const [claimsError, setClaimsError] = useState("");

  const loadCustomer = useCallback(
    async (signal?: AbortSignal) => {
      if (!id) return;
      setLoading(true);
      setError("");
      setPoliciesError("");
      setClaimsError("");

      try {
        const cRes = await api.get<CustomerDetail>(`/customers/${id}`, { signal });
        if (signal?.aborted) return;
        setCustomer(cRes.data);
      } catch (err: unknown) {
        if (signal?.aborted || (err as { code?: string })?.code === "ERR_CANCELED") {
          return;
        }
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 404) {
          setError("Customer not found.");
        } else {
          const detail =
            (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
            "Failed to load customer details.";
          setError(detail);
        }
        if (!signal?.aborted) setLoading(false);
        return;
      }

      const [pResult, clResult] = await Promise.allSettled([
        api.get<PolicyItem[]>(`/policies`, { params: { customer_id: id }, signal }),
        api.get<ClaimItem[]>(`/claims`, { params: { customer_id: id }, signal }),
      ]);

      if (signal?.aborted) return;

      if (pResult.status === "fulfilled") {
        setPolicies(pResult.value.data);
      } else if ((pResult.reason as { code?: string })?.code !== "ERR_CANCELED") {
        setPoliciesError("Failed to load associated policies.");
      }

      if (clResult.status === "fulfilled") {
        setClaims(clResult.value.data);
      } else if ((clResult.reason as { code?: string })?.code !== "ERR_CANCELED") {
        setClaimsError("Failed to load associated claims.");
      }

      setLoading(false);
    },
    [id]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadCustomer(controller.signal);
    return () => controller.abort();
  }, [loadCustomer]);

  const policyMap = useMemo(
    () => new Map(policies.map((p) => [p.id, p.policy_number])),
    [policies]
  );

  const policyColumns: DataTableColumn<PolicyItem>[] = [
    {
      key: "policy_number",
      header: "Policy #",
      render: (row) => <span className="font-medium text-ink">{row.policy_number}</span>,
    },
    {
      key: "policy_type",
      header: "Type",
      render: (row) => <span className="capitalize text-ink-secondary">{row.policy_type}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "dates",
      header: "Effective",
      render: (row) => (
        <span className="text-xs text-ink-secondary">
          {formatDate(row.start_date)} – {formatDate(row.end_date)}
        </span>
      ),
    },
  ];

  const claimColumns: DataTableColumn<ClaimItem>[] = [
    {
      key: "claim_number",
      header: "Claim #",
      render: (row) => <span className="font-medium text-ink">{row.claim_number}</span>,
    },
    {
      key: "policy",
      header: "Policy",
      render: (row) => (
        <span className="text-ink-secondary">{policyMap.get(row.policy_id) || "Policy"}</span>
      ),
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

  if (loading && !customer) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Customer Details"
          breadcrumbs={[{ label: "Customers", to: "/customers" }, { label: "Details" }]}
        />
        <Card>
          <LoadingState label="Loading customer profile..." />
        </Card>
      </div>
    );
  }

  if (error && !customer) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Customer Details"
          breadcrumbs={[{ label: "Customers", to: "/customers" }, { label: "Not Found" }]}
          actions={
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/customers")}>
              Back to Customers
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
        title={customer?.full_name || "Customer Details"}
        description="Customer profile, active policies, and claim history."
        breadcrumbs={[
          { label: "Customers", to: "/customers" },
          { label: customer?.full_name || "Details" },
        ]}
        actions={
          <>
            <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate("/customers")}>
              Back
            </Button>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadCustomer()}
              loading={loading}
            >
              Refresh
            </Button>
          </>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError("")} />}

      {customer && (
        <Card title="Customer Information">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="flex items-start gap-2.5">
              <User className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-label">Full Name</p>
                <p className="text-body font-medium">{customer.full_name}</p>
              </div>
            </div>
            <div className="flex items-start gap-2.5">
              <Mail className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-label">Email</p>
                <p className="text-body break-all">{customer.email}</p>
              </div>
            </div>
            <div className="flex items-start gap-2.5">
              <Phone className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-label">Phone</p>
                <p className="text-body">{customer.phone || "—"}</p>
              </div>
            </div>
            <div className="flex items-start gap-2.5">
              <Calendar className="mt-0.5 h-4 w-4 shrink-0 text-ink-secondary" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-label">Customer Since</p>
                <p className="text-body">{formatDate(customer.created_at)}</p>
              </div>
            </div>
          </div>
          <p className="mt-4 border-t border-line pt-3 font-mono text-xs text-ink-secondary break-all">
            ID: {customer.id}
          </p>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title={`Associated Policies (${policies.length})`} noPadding>
          {policiesError ? (
            <div className="p-4">
              <AlertBanner variant="error" message={policiesError} />
            </div>
          ) : (
            <DataTable
              columns={policyColumns}
              rows={policies}
              keyExtractor={(r) => r.id}
              loading={loading}
              onRowClick={(r) => navigate(`/policies/${r.id}`)}
              emptyTitle="No policies found"
              emptyDescription="This customer does not have any policies yet."
            />
          )}
        </Card>

        <Card title={`Associated Claims (${claims.length})`} noPadding>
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
              emptyDescription="This customer has not submitted any claims."
            />
          )}
        </Card>
      </div>
    </div>
  );
};
