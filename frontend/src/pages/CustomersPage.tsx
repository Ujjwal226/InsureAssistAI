import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export const CustomersPage: React.FC = () => {
  const [customers, setCustomers] = useState<any[]>([]);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    api.get("/customers").then((r) => setCustomers(r.data)).catch((e) => setError(e?.response?.data?.detail || "Failed to load customers"));

  useEffect(() => { load(); }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.post("/customers", { full_name: fullName, email, phone: phone || null });
      setFullName(""); setEmail(""); setPhone("");
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create customer");
    }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Customers</h2>
      {error && <div className="p-3 rounded bg-red-50 text-red-700 text-sm">{error}</div>}
      <form onSubmit={handleCreate} className="bg-white p-4 rounded-xl border border-slate-200 grid grid-cols-1 md:grid-cols-4 gap-3">
        <input required placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input required type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <input placeholder="Phone (optional)" value={phone} onChange={(e) => setPhone(e.target.value)} className="px-3 py-2 border rounded-lg text-sm" />
        <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-500">Add Customer</button>
      </form>
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr><th className="p-3">Name</th><th className="p-3">Email</th><th className="p-3">Phone</th><th className="p-3">Actions</th></tr>
          </thead>
          <tbody>
            {customers.map((c) => (
              <tr key={c.id} className="border-t">
                <td className="p-3 font-medium">{c.full_name}</td>
                <td className="p-3">{c.email}</td>
                <td className="p-3">{c.phone || "—"}</td>
                <td className="p-3"><Link to={`/customers/${c.id}`} className="text-blue-600 hover:underline">View</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
