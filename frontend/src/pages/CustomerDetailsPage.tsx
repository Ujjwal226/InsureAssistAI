import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";

export const CustomerDetailsPage: React.FC = () => {
  const { id } = useParams();
  const [customer, setCustomer] = useState<any>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [claims, setClaims] = useState<any[]>([]);

  useEffect(() => {
    if (!id) return;
    api.get(`/customers/${id}`).then((r) => setCustomer(r.data));
    api.get(`/policies?customer_id=${id}`).then((r) => setPolicies(r.data));
    api.get(`/claims?customer_id=${id}`).then((r) => setClaims(r.data));
  }, [id]);

  if (!customer) return <div className="text-sm text-slate-500">Loading customer...</div>;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">{customer.full_name}</h2>
      <div className="bg-white p-4 rounded-xl border border-slate-200 text-sm space-y-1">
        <p><span className="font-semibold">ID:</span> {customer.id}</p>
        <p><span className="font-semibold">Email:</span> {customer.email}</p>
        <p><span className="font-semibold">Phone:</span> {customer.phone || "—"}</p>
      </div>
      <div className="bg-white p-4 rounded-xl border border-slate-200">
        <h3 className="font-semibold mb-2">Policies ({policies.length})</h3>
        <ul className="space-y-1 text-sm">
          {policies.map((p) => (
            <li key={p.id}><Link to={`/policies/${p.id}`} className="text-blue-600 hover:underline">{p.policy_number}</Link> — {p.policy_type} ({p.status})</li>
          ))}
        </ul>
      </div>
      <div className="bg-white p-4 rounded-xl border border-slate-200">
        <h3 className="font-semibold mb-2">Claims ({claims.length})</h3>
        <ul className="space-y-1 text-sm">
          {claims.map((c) => (
            <li key={c.id}><Link to={`/claims/${c.id}`} className="text-blue-600 hover:underline">{c.claim_number}</Link> — {c.status} (${c.claimed_amount})</li>
          ))}
        </ul>
      </div>
    </div>
  );
};
