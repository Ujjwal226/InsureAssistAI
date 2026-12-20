import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  Clock,
  FileText,
  FolderOpen,
  Plus,
  RefreshCw,
  Search,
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
  Textarea,
} from "../components/ui";

interface ClaimItem {
  id: string;
  claim_number: string;
  policy_id: string;
  customer_id: string;
  status: string;
  incident_date: string;
  description: string;
  claimed_amount: string;
  created_at: string;
}

interface CustomerItem {
  id: string;
  full_name: string;
}

interface PolicyItem {
  id: string;
  customer_id: string;
  policy_number: string;
  status: string;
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

export const ClaimsPage: React.FC = () => {
  const navigate = useNavigate();
  const [claims, setClaims] = useState<ClaimItem[]>([]);
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [claimNumber, setClaimNumber] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [description, setDescription] = useState("");
  const [claimedAmount, setClaimedAmount] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    const [clRes, cRes, pRes] = await Promise.allSettled([
      api.get<ClaimItem[]>("/claims", { signal }),
      api.get<CustomerItem[]>("/customers", { signal }),
      api.get<PolicyItem[]>("/policies", { signal }),
    ]);
    if (signal?.aborted) return;

    if (clRes.status === "fulfilled") {
      setClaims(clRes.value.data);
    } else if ((clRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
      const detail =
        (clRes.reason as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to load claims.";
      setError(detail);
    }

    if (cRes.status === "fulfilled") setCustomers(cRes.value.data);
    if (pRes.status === "fulfilled") setPolicies(pRes.value.data);
    setLoading(false);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadData(controller.signal);
    return () => controller.abort();
  }, [loadData]);

  const customerMap = useMemo(
    () => new Map(customers.map((c) => [c.id, c.full_name])),
    [customers]
  );

  const policyMap = useMemo(
    () => new Map(policies.map((p) => [p.id, p.policy_number])),
    [policies]
  );

  const customerPolicies = useMemo(
    () => policies.filter((p) => p.customer_id === customerId),
    [policies, customerId]
  );

  const kpis = useMemo(() => {
    let submitted = 0;
    let inProgress = 0;
    let resolved = 0;
    for (const c of claims) {
      if (c.status === "submitted") submitted += 1;
      else if (c.status === "under_review" || c.status === "escalated") inProgress += 1;
      else if (c.status === "approved" || c.status === "rejected" || c.status === "settled") {
        resolved += 1;
      }
    }
    return { total: claims.length, submitted, inProgress, resolved };
  }, [claims]);

  const filteredClaims = useMemo(() => {
    const q = search.trim().toLowerCase();
    return claims.filter((c) => {
      if (statusFilter && c.status !== statusFilter) return false;
      if (!q) return true;
      const custName = (customerMap.get(c.customer_id) || "").toLowerCase();
      const polNum = (policyMap.get(c.policy_id) || "").toLowerCase();
      return (
        c.claim_number.toLowerCase().includes(q) ||
        c.description.toLowerCase().includes(q) ||
        custName.includes(q) ||
        polNum.includes(q)
      );
    });
  }, [claims, statusFilter, search, customerMap, policyMap]);

  const handleOpenModal = () => {
    setFormError("");
    setModalOpen(true);
  };

  const handleCreate = async () => {
    if (
      !claimNumber.trim() ||
      !customerId ||
      !policyId ||
      !incidentDate ||
      !description.trim() ||
      !claimedAmount
    ) {
      setFormError("All required fields must be filled.");
      return;
    }
    if (Number(claimedAmount) < 0) {
      setFormError("Claimed amount must be non-negative.");
      return;
    }

    setSubmitting(true);
    setFormError("");
    setSuccess("");
    try {
      await api.post("/claims", {
        claim_number: claimNumber.trim(),
        customer_id: customerId,
        policy_id: policyId,
        incident_date: incidentDate,
        description: description.trim(),
        claimed_amount: claimedAmount,
      });
      setClaimNumber("");
      setDescription("");
      setClaimedAmount("");
      setIncidentDate("");
      setModalOpen(false);
      setSuccess("Claim created successfully.");
      await loadData();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to create claim.";
      setFormError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  const columns: DataTableColumn<ClaimItem>[] = [
    {
      key: "claim_number",
      header: "Claim #",
      render: (row) => <span className="font-medium text-ink">{row.claim_number}</span>,
    },
    {
      key: "customer",
      header: "Customer",
      render: (row) => (
        <span className="text-ink-secondary">{customerMap.get(row.customer_id) || "Customer"}</span>
      ),
    },
    {
      key: "policy",
      header: "Policy #",
      render: (row) => (
        <span className="text-ink-secondary">{policyMap.get(row.policy_id) || "Policy"}</span>
      ),
    },
    {
      key: "claimed_amount",
      header: "Claimed",
      render: (row) => <span className="text-ink">{formatCurrency(row.claimed_amount)}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "incident_date",
      header: "Incident Date",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.incident_date)}</span>,
    },
  ];

  const hasFilters = Boolean(search || statusFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Claims"
        description="Manage and investigate insurance claims."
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
            <Button variant="primary" size="sm" icon={Plus} onClick={handleOpenModal}>
              New Claim
            </Button>
          </>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError("")} />}
      {success && <AlertBanner variant="success" message={success} onDismiss={() => setSuccess("")} />}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total Claims" value={kpis.total} icon={FileText} />
        <StatCard label="Submitted" value={kpis.submitted} icon={FolderOpen} />
        <StatCard label="In Progress" value={kpis.inProgress} icon={Clock} />
        <StatCard label="Resolved" value={kpis.resolved} icon={CheckCircle2} />
      </div>

      <Card noPadding>
        <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:flex lg:flex-1 lg:items-center">
            <div className="lg:w-80">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search claim #, customer, policy, or description..."
                leadingIcon={Search}
                aria-label="Search claims"
              />
            </div>
            <div className="lg:w-44">
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                options={[
                  { label: "All Statuses", value: "" },
                  { label: "Submitted", value: "submitted" },
                  { label: "Under Review", value: "under_review" },
                  { label: "Escalated", value: "escalated" },
                  { label: "Approved", value: "approved" },
                  { label: "Rejected", value: "rejected" },
                  { label: "Settled", value: "settled" },
                ]}
              />
            </div>
          </div>
          <div className="flex items-center gap-3 text-xs text-ink-secondary">
            <span>
              Showing {filteredClaims.length} of {claims.length} claims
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
          rows={filteredClaims}
          keyExtractor={(r) => r.id}
          loading={loading}
          onRowClick={(r) => navigate(`/claims/${r.id}`)}
          emptyTitle={hasFilters ? "No matching claims" : "No claims yet"}
          emptyDescription={
            hasFilters
              ? "Try adjusting your search or status filter."
              : "Click New Claim to file the first claim."
          }
          actions={(row) => (
            <Link
              to={`/investigate?claimId=${row.id}`}
              className="text-xs font-medium text-electric hover:underline"
            >
              Investigate
            </Link>
          )}
        />
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="New Claim"
        description="File a new insurance claim against an active policy."
        onConfirm={handleCreate}
        confirmLabel="Create Claim"
        loading={submitting}
      >
        <div className="space-y-4">
          {formError && <AlertBanner variant="error" message={formError} />}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              label="Claim Number"
              required
              placeholder="e.g. CLM-2026-0100"
              value={claimNumber}
              onChange={(e) => setClaimNumber(e.target.value)}
            />
            <Input
              label="Incident Date"
              type="date"
              required
              value={incidentDate}
              onChange={(e) => setIncidentDate(e.target.value)}
            />
          </div>
          <Select
            label="Customer"
            required
            placeholder="Select customer..."
            value={customerId}
            onChange={(e) => {
              setCustomerId(e.target.value);
              setPolicyId("");
            }}
            options={customers.map((c) => ({ label: c.full_name, value: c.id }))}
          />
          <Select
            label="Policy"
            required
            disabled={!customerId}
            placeholder={customerId ? "Select customer's policy..." : "Select a customer first"}
            value={policyId}
            onChange={(e) => setPolicyId(e.target.value)}
            options={customerPolicies.map((p) => ({
              label: `${p.policy_number} (${p.status})`,
              value: p.id,
            }))}
          />
          <Input
            label="Claimed Amount ($)"
            type="number"
            step="0.01"
            min="0"
            required
            placeholder="1500.00"
            value={claimedAmount}
            onChange={(e) => setClaimedAmount(e.target.value)}
          />
          <Textarea
            label="Description"
            required
            rows={3}
            placeholder="Describe the incident..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>
      </Modal>
    </div>
  );
};
