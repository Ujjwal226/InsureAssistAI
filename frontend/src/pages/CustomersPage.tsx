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
} from "../components/ui";

interface CustomerItem {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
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

export const CustomersPage: React.FC = () => {
  const navigate = useNavigate();
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [search, setSearch] = useState("");

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const loadCustomers = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const resp = await api.get<CustomerItem[]>("/customers", { signal });
      if (signal?.aborted) return;
      setCustomers(resp.data);
    } catch (err: unknown) {
      if (signal?.aborted || (err as { code?: string })?.code === "ERR_CANCELED") {
        return;
      }
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to load customers.";
      setError(detail);
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadCustomers(controller.signal);
    return () => controller.abort();
  }, [loadCustomers]);

  const filteredCustomers = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return customers;
    return customers.filter(
      (c) =>
        c.full_name.toLowerCase().includes(q) ||
        c.email.toLowerCase().includes(q) ||
        (c.phone && c.phone.toLowerCase().includes(q))
    );
  }, [customers, search]);

  const handleOpenModal = () => {
    setFormError("");
    setModalOpen(true);
  };

  const handleCreate = async () => {
    if (!fullName.trim() || !email.trim()) {
      setFormError("Full name and email are required.");
      return;
    }
    setSubmitting(true);
    setFormError("");
    setSuccess("");
    try {
      await api.post("/customers", {
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
      });
      setFullName("");
      setEmail("");
      setPhone("");
      setModalOpen(false);
      setSuccess("Customer created successfully.");
      await loadCustomers();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to create customer.";
      setFormError(detail);
    } finally {
      setSubmitting(false);
    }
  };

  const columns: DataTableColumn<CustomerItem>[] = [
    {
      key: "full_name",
      header: "Customer",
      render: (row) => <span className="font-medium text-ink">{row.full_name}</span>,
    },
    {
      key: "email",
      header: "Email",
      render: (row) => <span className="text-ink-secondary">{row.email}</span>,
    },
    {
      key: "phone",
      header: "Phone",
      render: (row) => <span className="text-ink-secondary">{row.phone || "—"}</span>,
    },
    {
      key: "id",
      header: "Customer ID",
      render: (row) => (
        <span className="font-mono text-xs text-ink-secondary">{row.id.slice(0, 8)}…</span>
      ),
    },
    {
      key: "created_at",
      header: "Created",
      render: (row) => <span className="text-ink-secondary">{formatDate(row.created_at)}</span>,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customers"
        description="Manage and review customer records."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadCustomers()}
              loading={loading}
            >
              Refresh
            </Button>
            <Button variant="primary" size="sm" icon={Plus} onClick={handleOpenModal}>
              Add Customer
            </Button>
          </>
        }
      />

      {error && <AlertBanner variant="error" message={error} onDismiss={() => setError("")} />}
      {success && <AlertBanner variant="success" message={success} onDismiss={() => setSuccess("")} />}

      <Card noPadding>
        <div className="flex flex-col gap-3 border-b border-line p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative w-full sm:max-w-sm">
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name, email, or phone..."
              leadingIcon={Search}
              aria-label="Search customers"
            />
          </div>
          <div className="flex items-center gap-3 text-xs text-ink-secondary">
            <span>
              Showing {filteredCustomers.length} of {customers.length} customers
            </span>
            {search && (
              <Button variant="ghost" size="sm" icon={X} onClick={() => setSearch("")}>
                Clear
              </Button>
            )}
          </div>
        </div>

        <DataTable
          columns={columns}
          rows={filteredCustomers}
          keyExtractor={(r) => r.id}
          loading={loading}
          onRowClick={(r) => navigate(`/customers/${r.id}`)}
          emptyTitle={search ? "No matching customers" : "No customers yet"}
          emptyDescription={
            search
              ? "Try adjusting your search query."
              : "Click Add Customer to create the first record."
          }
        />
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add Customer"
        description="Create a new policyholder record."
        onConfirm={handleCreate}
        confirmLabel="Create Customer"
        loading={submitting}
      >
        <div className="space-y-4">
          {formError && <AlertBanner variant="error" message={formError} />}
          <Input
            label="Full Name"
            required
            placeholder="e.g. Aarav Sharma"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />
          <Input
            label="Email"
            type="email"
            required
            placeholder="e.g. aarav@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Input
            label="Phone"
            placeholder="e.g. +1-555-0101 (optional)"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
          />
        </div>
      </Modal>
    </div>
  );
};
