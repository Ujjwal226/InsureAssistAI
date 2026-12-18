import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";

export const PolicyDetailsPage: React.FC = () => {
  const { id } = useParams();
  const [policy, setPolicy] = useState<any>(null);
  const [docs, setDocs] = useState<any[]>([]);

  useEffect(() => {
    if (!id) return;
    api.get(`/policies/${id}`).then((r) => setPolicy(r.data));
    api.get(`/documents?policy_id=${id}`).then((r) => setDocs(r.data));
  }, [id]);

  if (!policy) return <div className="text-sm text-slate-500">Loading policy...</div>;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">{policy.policy_number}</h2>
      <div className="bg-white p-4 rounded-xl border border-slate-200 text-sm space-y-1">
        <p><span className="font-semibold">ID:</span> {policy.id}</p>
        <p><span className="font-semibold">Type:</span> {policy.policy_type} | <span className="font-semibold">Status:</span> {policy.status}</p>
        <p><span className="font-semibold">Coverage:</span> ${policy.coverage_amount} | <span className="font-semibold">Deductible:</span> ${policy.deductible}</p>
        <p><span className="font-semibold">Effective:</span> {policy.start_date} to {policy.end_date}</p>
      </div>
      <div className="bg-white p-4 rounded-xl border border-slate-200">
        <div className="flex justify-between items-center mb-2">
          <h3 className="font-semibold">Policy PDFs ({docs.length})</h3>
          <Link to="/assistant" className="text-xs text-blue-600 hover:underline">Ask Policy Assistant →</Link>
        </div>
        <ul className="space-y-1 text-sm">
          {docs.map((d) => (
            <li key={d.id}>{d.file_name} (v{d.version}) — {d.status} ({d.chunk_count} chunks)</li>
          ))}
        </ul>
      </div>
    </div>
  );
};
