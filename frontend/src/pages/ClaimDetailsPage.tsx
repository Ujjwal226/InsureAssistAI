import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";

export const ClaimDetailsPage: React.FC = () => {
  const { id } = useParams();
  const [claim, setClaim] = useState<any>(null);
  const [docSummary, setDocSummary] = useState<any>(null);
  const [docType, setDocType] = useState("police_report");
  const [error, setError] = useState("");

  const load = () => {
    if (!id) return;
    api.get(`/claims/${id}`).then((r) => setClaim(r.data));
    api.get(`/claims/${id}/documents`).then((r) => setDocSummary(r.data));
  };
  useEffect(() => { load(); }, [id]);

  const handleSubmitDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.post(`/claims/${id}/documents`, {
        file_name: `${docType}.pdf`,
        file_type: "application/pdf",
        file_path: `/uploads/claims/${id}/${docType}.pdf`,
        document_type: docType,
      });
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to submit document");
    }
  };

  if (!claim) return <div className="text-sm text-slate-500">Loading claim...</div>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold">{claim.claim_number}</h2>
        <Link to={`/investigate?claimId=${claim.id}`} className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-500">
          Run AI Investigation
        </Link>
      </div>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <div className="bg-white p-4 rounded-xl border border-slate-200 text-sm space-y-1">
        <p><span className="font-semibold">Status:</span> {claim.status}</p>
        <p><span className="font-semibold">Claimed Amount:</span> ${claim.claimed_amount}</p>
        <p><span className="font-semibold">Incident Date:</span> {claim.incident_date}</p>
        <p><span className="font-semibold">Description:</span> {claim.description}</p>
      </div>
      {docSummary && (
        <div className="bg-white p-4 rounded-xl border border-slate-200 space-y-3 text-sm">
          <h3 className="font-semibold">Claim Documentation ({docSummary.policy_type})</h3>
          <p><span className="font-semibold">Required:</span> {docSummary.required_documents.join(", ")}</p>
          <p><span className="font-semibold">Submitted:</span> {docSummary.submitted_documents.map((d: any) => d.document_type).join(", ") || "None"}</p>
          <p className="text-amber-700"><span className="font-semibold">Missing:</span> {docSummary.missing_documents.join(", ") || "None"}</p>
          <form onSubmit={handleSubmitDoc} className="flex gap-2 pt-2">
            <input value={docType} onChange={(e) => setDocType(e.target.value)} className="px-3 py-1.5 border rounded-lg text-sm" placeholder="Document type" />
            <button type="submit" className="px-3 py-1.5 bg-blue-600 text-white rounded-lg text-sm">Record Submitted Doc</button>
          </form>
        </div>
      )}
    </div>
  );
};
