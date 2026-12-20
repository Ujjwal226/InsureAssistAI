import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  FileText,
  MessageSquare,
  RefreshCw,
  SearchCheck,
  Shield,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import {
  AlertBanner,
  Button,
  Card,
  DataTable,
  DataTableColumn,
  EmptyState,
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
} from "../components/ui";

interface CustomerItem {
  id: string;
  full_name: string;
}

interface PolicyItem {
  id: string;
  policy_number: string;
}

interface ClaimItem {
  id: string;
  claim_number: string;
  customer_id: string;
  policy_id: string;
  status: string;
  claimed_amount: string;
  incident_date: string;
  created_at: string;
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

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [claims, setClaims] = useState<ClaimItem[]>([]);
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const [cRes, pRes, clRes, eRes] = await Promise.all([
        api.get<CustomerItem[]>("/customers", { signal }),
        api.get<PolicyItem[]>("/policies", { signal }),
        api.get<ClaimItem[]>("/claims", { signal }),
        api.get<EscalationItem[]>("/escalations", { signal }),
      ]);
      if (signal?.aborted) return;
      setCustomers(cRes.data);
      setPolicies(pRes.data);
      setClaims(clRes.data);
      setEscalations(eRes.data);
    } catch (err: unknown) {
      if (signal?.aborted || (err as { code?: string })?.code === "ERR_CANCELED") {
        return;
      }
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Unable to load dashboard data. Verify your API key in the sidebar.";
      setError(detail);
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadDashboard(controller.signal);
    return () => controller.abort();
  }, [loadDashboard]);

  const customerMap = useMemo(
    () => new Map(customers.map((c) => [c.id, c.full_name])),
    [customers]
  );

  const policyMap = useMemo(
    () => new Map(policies.map((p) => [p.id, p.policy_number])),
    [policies]
  );

  const openEscalationsCount = useMemo(
    () => escalations.filter((e) => e.status === "open" || e.status === "in_progress").length,
    [escalations]
  );

  const chartData = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const c of claims) {
      counts[c.status] = (counts[c.status] || 0) + 1;
    }
    return Object.entries(counts).map(([status, count]) => ({
      status: status.replace(/_/g, " "),
      count,
    }));
  }, [claims]);

  const recentClaims = useMemo(() => claims.slice(0, 5), [claims]);
  const recentEscalations = useMemo(() => escalations.slice(0, 5), [escalations]);

  const claimColumns: DataTableColumn<ClaimItem>[] = [
    {
      key: "claim_number",
      header: "Claim",
      render: (row) => <span className="font-medium text-ink">{row.claim_number}</span>,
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
      key: "policy",
      header: "Policy",
      render: (row) => (
        <span className="text-ink-secondary">
          {policyMap.get(row.policy_id) || "Policy"}
        </span>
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

  const escalationColumns: DataTableColumn<EscalationItem>[] = [
    {
      key: "reason",
      header: "Reason",
      render: (row) => (
        <span className="line-clamp-1 max-w-xs text-ink" title={row.reason}>
          {row.reason}
        </span>
      ),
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
      key: "claim",
      header: "Claim",
      render: (row) => (
        <Link
          to={`/claims/${row.claim_id}`}
          className="text-xs font-medium text-electric hover:underline"
        >
          View Claim
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        description="Summary of insurance operations, claims activity, and open escalations."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              icon={RefreshCw}
              onClick={() => loadDashboard()}
              loading={loading}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={SearchCheck}
              onClick={() => navigate("/investigate")}
            >
              Investigate Claim
            </Button>
          </>
        }
      />

      {error && (
        <AlertBanner
          variant="warning"
          title="Unable to load operations data"
          message={error}
        />
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total Customers" value={customers.length} icon={Users} />
        <StatCard label="Total Policies" value={policies.length} icon={Shield} />
        <StatCard label="Total Claims" value={claims.length} icon={FileText} />
        <StatCard
          label="Open Escalations"
          value={openEscalationsCount}
          description={`${escalations.length} total recorded`}
          icon={AlertTriangle}
        />
      </div>

      {/* Chart + Quick Actions */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card
          title="Claims by Status"
          description="Distribution across active claim lifecycle stages"
          className="lg:col-span-2"
        >
          {loading ? (
            <LoadingState variant="skeleton" rows={4} />
          ) : chartData.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No claims recorded"
              description="Claims will appear here once created."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E8E3DA" vertical={false} />
                  <XAxis
                    dataKey="status"
                    tick={{ fill: "#77746D", fontSize: 12 }}
                    axisLine={{ stroke: "#E8E3DA" }}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: "#77746D", fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#E8E3DA",
                      borderRadius: "0.5rem",
                      fontSize: "0.75rem",
                    }}
                  />
                  <Bar dataKey="count" fill="#2F6BFF" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title="Quick Actions" description="Navigate directly to core workflows">
          <div className="space-y-2">
            {[
              { to: "/customers", label: "View Customers", icon: Users },
              { to: "/policies", label: "View Policies", icon: Shield },
              { to: "/claims", label: "View Claims", icon: FileText },
              { to: "/assistant", label: "Open Policy Assistant", icon: MessageSquare },
              { to: "/investigate", label: "Investigate a Claim", icon: SearchCheck },
            ].map(({ to, label, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="flex items-center justify-between rounded-lg border border-line bg-workspace/50 px-3.5 py-2.5 text-sm font-medium text-ink transition-colors hover:border-electric/40 hover:bg-electric-soft"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 text-ink-secondary" aria-hidden="true" />
                  {label}
                </span>
                <ArrowRight className="h-4 w-4 text-ink-secondary" aria-hidden="true" />
              </Link>
            ))}
          </div>
        </Card>
      </div>

      {/* Recent Claims & Escalations */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card
          title="Recent Claims"
          description="Latest claims submitted in the system"
          noPadding
          actions={
            <Link to="/claims" className="text-xs font-medium text-electric hover:underline">
              View all
            </Link>
          }
        >
          <DataTable
            columns={claimColumns}
            rows={recentClaims}
            keyExtractor={(r) => r.id}
            loading={loading}
            onRowClick={(r) => navigate(`/claims/${r.id}`)}
            emptyTitle="No claims found"
            emptyDescription="Submitted claims will appear here."
          />
        </Card>

        <Card
          title="Recent Escalations"
          description="Cases flagged for human adjuster review"
          noPadding
        >
          <DataTable
            columns={escalationColumns}
            rows={recentEscalations}
            keyExtractor={(r) => r.id}
            loading={loading}
            emptyTitle="No escalations"
            emptyDescription="Escalated claims will appear here."
          />
        </Card>
      </div>
    </div>
  );
};
