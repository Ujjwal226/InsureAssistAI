import React, { useEffect, useState } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { api } from "../api/client";

export const DashboardPage: React.FC = () => {
  const [counts, setCounts] = useState({ customers: 0, policies: 0, claims: 0, escalations: 0 });
  const [chartData, setChartData] = useState<{ status: string; count: number }[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api.get("/customers"),
      api.get("/policies"),
      api.get("/claims"),
      api.get("/escalations"),
    ])
      .then(([c, p, cl, e]) => {
        setCounts({
          customers: c.data.length,
          policies: p.data.length,
          claims: cl.data.length,
          escalations: e.data.length,
        });
        const byStatus: Record<string, number> = {};
        for (const item of cl.data) {
          byStatus[item.status] = (byStatus[item.status] || 0) + 1;
        }
        setChartData(Object.entries(byStatus).map(([status, count]) => ({ status, count })));
      })
      .catch((err) => setError(err?.response?.data?.detail || "Enter a valid API key in the sidebar."));
  }, []);

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Dashboard</h2>
      {error && <div className="p-3 rounded bg-amber-50 border border-amber-200 text-amber-800 text-sm">{error}</div>}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        {Object.entries(counts).map(([label, val]) => (
          <div key={label} className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
            <p className="text-xs uppercase text-slate-500 font-semibold">{label}</p>
            <p className="text-2xl font-bold mt-1">{val}</p>
          </div>
        ))}
      </div>
      <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-700 mb-4">Claims by Status</h3>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <XAxis dataKey="status" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
};
