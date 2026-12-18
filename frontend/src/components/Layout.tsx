import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Users,
  Shield,
  FileText,
  FolderOpen,
  MessageSquare,
  SearchCheck,
  KeyRound,
} from "lucide-react";
import { getStoredApiKey, setStoredApiKey } from "../api/client";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/customers", label: "Customers", icon: Users },
  { to: "/policies", label: "Policies", icon: Shield },
  { to: "/claims", label: "Claims", icon: FileText },
  { to: "/documents", label: "Documents", icon: FolderOpen },
  { to: "/assistant", label: "Policy Assistant", icon: MessageSquare },
  { to: "/investigate", label: "AI Investigation", icon: SearchCheck },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const [apiKeyInput, setApiKeyInput] = useState(getStoredApiKey());
  const [saved, setSaved] = useState(Boolean(getStoredApiKey()));

  const handleSaveKey = (e: React.FormEvent) => {
    e.preventDefault();
    setStoredApiKey(apiKeyInput);
    setSaved(Boolean(apiKeyInput.trim()));
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col">
        <div className="p-5 border-b border-slate-800">
          <h1 className="text-lg font-bold tracking-tight">InsureAssist AI</h1>
          <p className="text-xs text-slate-400 mt-0.5">Claims & Policy Copilot</p>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active =
              to === "/" ? location.pathname === "/" : location.pathname.startsWith(to);
            return (
              <Link
                key={to}
                to={to}
                className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition ${
                  active
                    ? "bg-blue-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4" />
                {label}
              </Link>
            );
          })}
        </nav>
        <form onSubmit={handleSaveKey} className="p-4 border-t border-slate-800 space-y-2">
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
            <KeyRound className="w-3.5 h-3.5" />
            API Key (sessionStorage)
          </label>
          <input
            type="password"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder="Paste Bearer API key..."
            className="w-full px-2.5 py-1.5 text-xs rounded bg-slate-800 border border-slate-700 text-white focus:outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            className="w-full py-1.5 text-xs font-medium rounded bg-blue-600 hover:bg-blue-500 text-white"
          >
            {saved ? "Update Key" : "Save Key"}
          </button>
        </form>
      </aside>
      <main className="flex-1 p-6 overflow-auto">{children}</main>
    </div>
  );
};
