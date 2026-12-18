import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export const PoliciesPage: React.FC = () => {
  const [policies, setPolicies] = useState<any[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [policyNumber, setPolicyNumber] = useState("");
  const [policyType, setPolicyType] = useState("motor");
  const [error, setError] = useState("");

  const load = () => api.get("/policies").then((r) => setPolicies(r.data)).catch((e) => setError(e?.response?.data?.detail || "Failed to load policies"));
  useEffect(() => { load(); }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const today = new Date().toISOString().slice(0, 10);
    const nextYear = new Date(Date.now() + 365 * 86400000).toISOString().slice(0, 10);
    try {
      await api.post("/policies", {
        customer_id: customerId,
        policy_number: policyNumber,
        policy_type: policyType,
        status: "active",
        coverage_amount: "50000.00",
        deductible: "500.00",
        premium: "1200.00",
        start_date: today,
        end_date: nextYear,
      });
      setPolicyNumber("");
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create policy");
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Policies</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleCreate} className="bg-white p-4 rounded-xl border border-slate-200 grid grid-cols-1 md:grid-cols-4 gap-3">
        <input required placeholder="Customer UUID" value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required placeholder="Policy Number" value={policyNumber} onChange={(e) => setPolicyNumber(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <select value={policyType} onChange={(e) => setPolicyType(e.target.value)} className="px-3 py-2 border rounded-lg text-sm">
          <option value="motor">motor</option>
          <option value="health">health</option>
          <option value="home">home</option>
          <option value="life">life</option>
        </select>
        <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-500">Create Policy</button>
      </form>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr><th className="p-3">Policy #</th><th className="p-3">Type</th><th className="p-3">Status</th><th className="p-3">Coverage</th><th className="p-3">Actions</th></tr>
          </thead>
          <tbody>
            {policies.map((p) => (
              <tr key={p.id} className="border-t">
                <td className="p-3 font-medium">{p.policy_number}</td>
                <td className="p-3">{p.policy_type}</td>
                <td className="p-3">{p.status}</td>
                <td className="p-3">${p.coverage_amount}</td>
                <td className="p-3"><Link to={`/policies/${p.id}`} className="text-blue-600 hover:underline">View</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
