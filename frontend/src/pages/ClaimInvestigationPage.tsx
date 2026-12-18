import React, { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";

export const ClaimInvestigationPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [claimId, setClaimId] = useState(searchParams.get("claimId") || "");
  const [question, setQuestion] = useState(
    "Investigate this claim. Identify missing documentation, relevant coverage provisions, applicable exclusions, and issues requiring human review."
  );
  const [report, setReport] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleInvestigate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const resp = await api.post(`/claims/${claimId}/investigate`, { question });
      setReport(resp.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Investigation failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">AI Claims Investigation (LangGraph)</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleInvestigate} className="bg-white p-4 rounded-xl border border-slate-200 space-y-3">
        <input required placeholder="Claim UUID" value={claimId} onChange={(e) => setClaimId(e.target.value)} className="w-full px-3 py-2 border rounded-lg text-sm" />
        <textarea required rows={3} value={question} onChange={(e) => setQuestion(e.target.value)} className="w-full px-3 py-2 border rounded-lg text-sm" />
        <button disabled={loading} type="submit" className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-500 disabled:opacity-50">
          {loading ? "Investigating..." : "Run Investigation"}
        </button>
      </form>
      {report && (
        <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4 text-sm">
          <div className="flex flex-wrap gap-3">
            <span className="px-2.5 py-1 rounded bg-slate-100 font-semibold">Status: {report.investigation_status}</span>
            <span className="px-2.5 py-1 rounded bg-slate-100">Claim: {report.claim_number} ({report.claim_status})</span>
            <span className="px-2.5 py-1 rounded bg-slate-100">Docs: {report.document_completion_percentage ?? "N/A"}%</span>
            {report.escalation_created && (
              <span className="px-2.5 py-1 rounded bg-amber-100 text-amber-800 font-semibold">Escalated ({report.escalation_id})</span>
            )}
          </div>
          <div>
            <h3 className="font-semibold text-slate-700">Verified Facts</h3>
            <ul className="list-disc pl-5 mt-1 space-y-1">{report.verified_facts.map((f: string, i: number) => <li key={i}>{f}</li>)}</ul>
          </div>
          <div>
            <h3 className="font-semibold text-slate-700">Missing Documents</h3>
            <p className="mt-1 text-amber-700">{report.missing_documents.join(", ") || "None"}</p>
          </div>
          {report.ai_analysis && (
            <div>
              <h3 className="font-semibold text-slate-700">AI Analysis</h3>
              <pre className="mt-1 p-3 bg-slate-50 rounded text-xs overflow-auto">{JSON.stringify(report.ai_analysis, null, 2)}</pre>
            </div>
          )}
          {report.limitations.length > 0 && (
            <div>
              <h3 className="font-semibold text-slate-700">Limitations</h3>
              <ul className="list-disc pl-5 mt-1 text-xs text-slate-600">{report.limitations.map((l: string, i: number) => <li key={i}>{l}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
