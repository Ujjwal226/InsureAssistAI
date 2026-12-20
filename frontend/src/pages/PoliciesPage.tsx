import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, RefreshCw, Search, X } from "lucide-react";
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
  StatusBadge,
} from "../components/ui";

interface PolicyItem {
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

interface CustomerItem {
  id: string;
  full_name: string;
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

export const PoliciesPage: React.FC = () => {
  const navigate = useNavigate();
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [customerId, setCustomerId] = useState("");
  const [policyNumber, setPolicyNumber] = useState("");
  const [policyType, setPolicyType] = useState("motor");
  const [status, setStatus] = useState("active");
  const [coverageAmount, setCoverageAmount] = useState("");
  const [deductible, setDeductible] = useState("0.00");
  const [premium, setPremium] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const loadData = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    const [pRes, cRes] = await Promise.allSettled([
      api.get<PolicyItem[]>("/policies", { signal }),
      api.get<CustomerItem[]>("/customers", { signal }),
    ]);
    if (signal?.aborted) return;

    if (pRes.status === "fulfilled") {
      setPolicies(pRes.value.data);
    } else if ((pRes.reason as { code?: string })?.code !== "ERR_CANCELED") {
      const detail =
        (pRes.reason as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to load policies.";
      setError(detail);
    }

    if (cRes.status === "fulfilled") {
      setCustomers(cRes.value.data);
    }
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

  const filteredPolicies = useMemo(() => {
    const q = search.trim().toLowerCase();
    return policies.filter((p) => {
      if (statusFilter && p.status !== statusFilter) return false;
      if (typeFilter && p.policy_type !== typeFilter) return false;
      if (!q) return true;
      const custName = (customerMap.get(p.customer_id) || "").toLowerCase();
      return (
        p.policy_number.toLowerCase().includes(q) ||
        p.policy_type.toLowerCase().includes(q) ||
        custName.includes(q)
      );
    });
  }, [policies, statusFilter, typeFilter, search, customerMap]);

  const handleOpenModal = () => {
    setFormError("");
    setModalOpen(true);
  };

  const handleCreate = async () => {
    if (!customerId || !policyNumber.trim() || !coverageAmount || !premium || !startDate || !endDate) {
      setFormError("All required fields must be filled.");
      return;
    }
    if (Number(coverageAmount) < 0 || Number(deductible) < 0 || Number(premium) < 0) {
      setFormError("Financial amounts must be non-negative.");
      return;
    }
    if (endDate < startDate) {
      setFormError("End date must be on or after start date.");
      return;
    }

    setSubmitting(true);
    setFormError("");
    setSuccess("");
    try {
      await api.post("/policies", {
        customer_id: customerId,
        policy_number: policyNumber.trim(),
        policy_type: policyType,
        status,
        coverage_amount: coverageAmount,
        deductible: deductible || "0.00",
        premium,
        start_date: startDate,
        end_date: endDate,
      });
      setPolicyNumber("");
      setCoverageAmount("");
      setPremium("");
      setStartDate("");
      setEndDate("");
      setModalOpen(false);
      setSuccess("Policy created successfully.");
      await loadData();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to create policy.";
      setFormError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  const columns: DataTableColumn<PolicyItem>[] = [
    {
      key: "policy_number",
      header: "Policy #",
      render: (row) => <span className="font-medium text-ink">{row.policy_number}</span>,
    },
    {
      key: "customer",
      header: "Customer",
      render: (row) => (
        <span className="text-ink-secondary">
          {customerMap.get(row.customer_id) || "Customer"}
        </span>
      ),
    },
    {
      key: "policy_type",
      header: "Type",
      render: (row) => <span className="capitalize text-ink-secondary">{row.policy_type}</span>,
    },
    {
      key: "coverage_amount",
      header: "Coverage",
      render: (row) => <span className="text-ink">{formatCurrency(row.coverage_amount)}</span>,
    },
    {
      key: "premium",
      header: "Premium",
      render: (row) => <span className="text-ink-secondary">{formatCurrency(row.premium)}</span>,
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

  const hasFilters = Boolean(search || statusFilter || typeFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policies"
        description="Manage insurance policies and coverage records."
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
              Add Policy
            </Button>
          </>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError("")} />}
      {success && <AlertBanner variant="success" message={success} onDismiss={() => setSuccess("")} />}

      <Card noPadding>
        <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:flex lg:flex-1 lg:items-center">
            <div className="lg:w-72">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search policy #, customer, or type..."
                leadingIcon={Search}
                aria-label="Search policies"
              />
            </div>
            <div className="lg:w-40">
              <Select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                aria-label="Filter by policy type"
                options={[
                  { label: "All Types", value: "" },
                  { label: "Motor", value: "motor" },
                  { label: "Health", value: "health" },
                  { label: "Home", value: "home" },
                  { label: "Life", value: "life" },
                ]}
              />
            </div>
            <div className="lg:w-40">
              <Select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                options={[
                  { label: "All Statuses", value: "" },
                  { label: "Active", value: "active" },
                  { label: "Pending", value: "pending" },
                  { label: "Expired", value: "expired" },
                  { label: "Cancelled", value: "cancelled" },
                ]}
              />
            </div>
          </div>
          <div className="flex items-center gap-3 text-xs text-ink-secondary">
            <span>
              Showing {filteredPolicies.length} of {policies.length} policies
            </span>
            {hasFilters && (
              <Button
                variant="ghost"
                size="sm"
                icon={X}
                onClick={() => {
                  setSearch("");
                  setStatusFilter("");
                  setTypeFilter("");
                }}
              >
                Clear
              </Button>
            )}
          </div>
        </div>

        <DataTable
          columns={columns}
          rows={filteredPolicies}
          keyExtractor={(r) => r.id}
          loading={loading}
          onRowClick={(r) => navigate(`/policies/${r.id}`)}
          emptyTitle={hasFilters ? "No matching policies" : "No policies yet"}
          emptyDescription={
            hasFilters
              ? "Try adjusting your search or filters."
              : "Click Add Policy to create the first policy."
          }
        />
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add Policy"
        description="Create a new insurance policy for an existing customer."
        onConfirm={handleCreate}
        confirmLabel="Create Policy"
        loading={submitting}
      >
        <div className="space-y-4">
          {formError && <AlertBanner variant="error" message={formError} />}
          <Select
            label="Customer"
            required
            placeholder="Select a customer..."
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            options={customers.map((c) => ({ label: c.full_name, value: c.id }))}
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              label="Policy Number"
              required
              placeholder="e.g. POL-MTR-2001"
              value={policyNumber}
              onChange={(e) => setPolicyNumber(e.target.value)}
            />
            <Select
              label="Policy Type"
              required
              value={policyType}
              onChange={(e) => setPolicyType(e.target.value)}
              options={[
                { label: "Motor", value: "motor" },
                { label: "Health", value: "health" },
                { label: "Home", value: "home" },
                { label: "Life", value: "life" },
              ]}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Input
              label="Coverage ($)"
              type="number"
              step="0.01"
              min="0"
              required
              placeholder="50000.00"
              value={coverageAmount}
              onChange={(e) => setCoverageAmount(e.target.value)}
            />
            <Input
              label="Deductible ($)"
              type="number"
              step="0.01"
              min="0"
              required
              placeholder="500.00"
              value={deductible}
              onChange={(e) => setDeductible(e.target.value)}
            />
            <Input
              label="Premium ($)"
              type="number"
              step="0.01"
              min="0"
              required
              placeholder="1200.00"
              value={premium}
              onChange={(e) => setPremium(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Input
              label="Start Date"
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <Input
              label="End Date"
              type="date"
              required
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
            <Select
              label="Status"
              required
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              options={[
                { label: "Active", value: "active" },
                { label: "Pending", value: "pending" },
                { label: "Expired", value: "expired" },
                { label: "Cancelled", value: "cancelled" },
              ]}
            />
          </div>
        </div>
      </Modal>
    </div>
  );
};
