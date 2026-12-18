import React, { useEffect, useState } from "react";
import { api } from "../api/client";

export const DocumentsPage: React.FC = () => {
  const [docs, setDocs] = useState<any[]>([]);
  const [policyId, setPolicyId] = useState("");
  const [version, setVersion] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");

  const load = () => api.get("/documents").then((r) => setDocs(r.data)).catch((e) => setError(e?.response?.data?.detail || "Failed to load documents"));
  useEffect(() => { load(); }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError("");
    const form = new FormData();
    form.append("policy_id", policyId);
    if (version) form.append("version", version);
    form.append("file", file);
    try {
      await api.post("/documents/upload", form);
      setFile(null);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Upload failed");
    }
  };

  const handleDownload = async (id: string, fileName: string) => {
    const resp = await api.get(`/documents/${id}/download`, { responseType: "blob" });
    const url = URL.createObjectURL(resp.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDelete = async (id: string) => {
    await api.delete(`/documents/${id}`);
    load();
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Policy Documents</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleUpload} className="bg-white p-4 rounded-xl border border-slate-200 grid grid-cols-1 md:grid-cols-4 gap-3 items-center">
        <input required placeholder="Policy UUID" value={policyId} onChange={(e) => setPolicyId(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input placeholder="Version (optional)" value={version} onChange={(e) => setVersion(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required type="file" accept=".pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm" />
        <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-500">Upload PDF</button>
      </form>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr><th className="p-3">File</th><th className="p-3">Version</th><th className="p-3">Status</th><th className="p-3">Chunks</th><th className="p-3">Actions</th></tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id} className="border-t">
                <td className="p-3 font-medium">{d.file_name}</td>
                <td className="p-3">v{d.version}</td>
                <td className="p-3">{d.status}</td>
                <td className="p-3">{d.chunk_count}</td>
                <td className="p-3 space-x-3">
                  <button onClick={() => handleDownload(d.id, d.file_name)} className="text-blue-600 hover:underline">Download</button>
                  <button onClick={() => handleDelete(d.id)} className="text-red-600 hover:underline">Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
