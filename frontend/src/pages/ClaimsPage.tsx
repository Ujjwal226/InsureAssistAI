import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export const ClaimsPage: React.FC = () => {
  const [claims, setClaims] = useState<any[]>([]);
  const [claimNumber, setClaimNumber] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("1500.00");
  const [error, setError] = useState("");

  const load = () => api.get("/claims").then((r) => setClaims(r.data)).catch((e) => setError(e?.response?.data?.detail || "Failed to load claims"));
  useEffect(() => { load(); }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.post("/claims", {
        claim_number: claimNumber,
        policy_id: policyId,
        customer_id: customerId,
        incident_date: new Date().toISOString().slice(0, 10),
        description,
        claimed_amount: amount,
      });
      setClaimNumber(""); setDescription("");
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create claim");
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Claims</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleCreate} className="bg-white p-4 rounded-xl border border-slate-200 grid grid-cols-1 md:grid-cols-3 gap-3">
        <input required placeholder="Claim Number" value={claimNumber} onChange={(e) => setClaimNumber(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required placeholder="Policy UUID" value={policyId} onChange={(e) => setPolicyId(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required placeholder="Customer UUID" value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required placeholder="Description" value={description} onChange={(e) => setDescription(e.target.value)} className="px-3 py-2 border rounded-lg text-sm md:col-span-2" />
        <div className="flex gap-2">
          <input required placeholder="Amount" value={amount} onChange={(e) => setAmount(e.target.value)} className="px-3 py-2 border rounded-lg text-sm w-full" />
          <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-500 whitespace-nowrap">Create Claim</button>
        </div>
      </form>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr><th className="p-3">Claim #</th><th className="p-3">Status</th><th className="p-3">Claimed</th><th className="p-3">Incident Date</th><th className="p-3">Actions</th></tr>
          </thead>
          <tbody>
            {claims.map((c) => (
              <tr key={c.id} className="border-t">
                <td className="p-3 font-medium">{c.claim_number}</td>
                <td className="p-3">{c.status}</td>
                <td className="p-3">${c.claimed_amount}</td>
                <td className="p-3">{c.incident_date}</td>
                <td className="p-3 space-x-3">
                  <Link to={`/claims/${c.id}`} className="text-blue-600 hover:underline">Details</Link>
                  <Link to={`/investigate?claimId=${c.id}`} className="text-indigo-600 hover:underline">Investigate</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
