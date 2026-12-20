import React, { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Users,
  Shield,
  ShieldCheck,
  FileText,
  FolderOpen,
  MessageSquare,
  SearchCheck,
  KeyRound,
  Menu,
  X,
} from "lucide-react";
import { LogOut, User as UserIcon } from "lucide-react";
import { useAuth } from "../context/AuthContext";

interface NavGroup {
  label: string;
  items: { to: string; label: string; icon: React.ComponentType<{ className?: string }> }[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: "WORKSPACE",
    items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    label: "CUSTOMERS & POLICIES",
    items: [
      { to: "/customers", label: "Customers", icon: Users },
      { to: "/policies", label: "Policies", icon: Shield },
    ],
  },
  {
    label: "CLAIMS",
    items: [
      { to: "/claims", label: "Claims", icon: FileText },
      { to: "/investigate", label: "Claim Investigation", icon: SearchCheck },
    ],
  },
  {
    label: "INTELLIGENCE",
    items: [
      { to: "/documents", label: "Policy Documents", icon: FolderOpen },
      { to: "/assistant", label: "Policy Assistant", icon: MessageSquare },
    ],
  },
];

function getRouteTitle(pathname: string): string {
  if (pathname === "/") return "Dashboard";
  if (pathname.startsWith("/customers/")) return "Customer Details";
  if (pathname.startsWith("/customers")) return "Customers";
  if (pathname.startsWith("/policies/")) return "Policy Details";
  if (pathname.startsWith("/policies")) return "Policies";
  if (pathname.startsWith("/claims/")) return "Claim Details";
  if (pathname.startsWith("/claims")) return "Claims";
  if (pathname.startsWith("/documents")) return "Policy Documents";
  if (pathname.startsWith("/assistant")) return "Policy Assistant";
  if (pathname.startsWith("/investigate")) return "Claim Investigation";
  return "InsureAssist AI";
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const { user, logout } = useAuth();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawerRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const wasOpenRef = useRef(false);

  // Close mobile drawer on route change
  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  // Escape key, focus trap, initial focus, focus restoration & body scroll lock
  useEffect(() => {
    if (!drawerOpen) {
      if (wasOpenRef.current) {
        wasOpenRef.current = false;
        menuButtonRef.current?.focus();
      }
      return;
    }

    wasOpenRef.current = true;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const drawerEl = drawerRef.current;
    if (drawerEl) {
      const focusables = drawerEl.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR);
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        drawerEl.focus();
      }
    }

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setDrawerOpen(false);
        return;
      }
      if (e.key === "Tab" && drawerRef.current) {
        const focusables = Array.from(
          drawerRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)
        );
        if (focusables.length === 0) {
          e.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [drawerOpen]);

  const handleLogout = async () => {
    await logout();
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-charcoal text-white">
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-electric text-white">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">InsureAssist AI</p>
            <p className="text-[11px] text-sand/80">Claims &amp; Policy Copilot</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setDrawerOpen(false)}
          aria-label="Close navigation"
          className="rounded-lg p-1 text-sand/70 hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5" aria-label="Main navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-sand/70">
              {group.label}
            </p>
            <div className="space-y-1">
              {group.items.map(({ to, label, icon: Icon }) => {
                const active =
                  to === "/" ? location.pathname === "/" : location.pathname.startsWith(to);
                return (
                  <Link
                    key={to}
                    to={to}
                    aria-current={active ? "page" : undefined}
                    className={`flex h-9 items-center gap-3 rounded-lg border-l-2 px-3 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-electric ${
                      active
                        ? "border-electric bg-electric text-white font-semibold"
                        : "border-transparent text-white/75 font-medium hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span className="truncate">{label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-white/10 p-4 space-y-3">
        <div className="flex items-center gap-2.5 text-xs">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white/10 text-sand">
            <UserIcon className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium text-white">
              {user?.full_name || "Authenticated User"}
            </p>
            <p className="truncate text-[11px] text-sand/70">{user?.email}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void handleLogout()}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-white/15 bg-white/5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-white/10"
        >
          <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-workspace text-ink">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-charcoal/50"
            onClick={() => setDrawerOpen(false)}
          />
          <aside
            id="mobile-navigation-drawer"
            ref={drawerRef}
            tabIndex={-1}
            className="relative z-10 w-64 max-w-[80vw] h-full shadow-elevated focus:outline-none"
          >
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-surface px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              ref={menuButtonRef}
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation"
              aria-expanded={drawerOpen}
              aria-controls="mobile-navigation-drawer"
              className="rounded-lg p-1.5 text-ink-secondary hover:bg-workspace hover:text-ink lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h2 className="text-sm font-semibold text-ink">
              {getRouteTitle(location.pathname)}
            </h2>
          </div>
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
              user
                ? "bg-status-success-bg text-status-success"
                : "bg-status-warning-bg text-status-warning"
            }`}
          >
            {user ? "Signed In" : "Signed Out"}
          </span>
        </header>

        <main className="flex-1">
          <div className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8">{children}</div>
        </main>
      </div>
    </div>
  );
};
