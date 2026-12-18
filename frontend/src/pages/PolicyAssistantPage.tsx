import React, { useState } from "react";
import { api } from "../api/client";

export const PolicyAssistantPage: React.FC = () => {
  const [question, setQuestion] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const resp = await api.post("/chat/policy-query", {
        question,
        policy_id: policyId || null,
        top_k: 5,
      });
      setResult(resp.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Query failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">AI Policy Assistant (RAG)</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleAsk} className="bg-white p-4 rounded-xl border border-slate-200 space-y-3">
        <input placeholder="Policy UUID (optional)" value={policyId} onChange={(e) => setPolicyId(e.target.value)} className="w-full px-3 py-2 border rounded-lg text-sm" />
        <textarea required rows={3} placeholder="Ask a question about coverage, exclusions, or deductibles..." value={question} onChange={(e) => setQuestion(e.target.value)} className="w-full px-3 py-2 border rounded-lg text-sm" />
        <button disabled={loading} type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-500 disabled:opacity-50">
          {loading ? "Searching..." : "Ask Policy Assistant"}
        </button>
      </form>
      {result && (
        <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-600">Answer</h3>
            <p className="mt-1 text-slate-900 whitespace-pre-wrap">{result.answer}</p>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-600">Citations ({result.citations.length})</h3>
            <ul className="mt-1 space-y-1 text-xs text-slate-600">
              {result.citations.map((c: any) => (
                <li key={c.chunk_id}>• {c.source_document} (v{c.document_version}, Page {c.page_number}, {c.section})</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
