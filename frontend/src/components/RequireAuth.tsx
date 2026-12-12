// Wraps the signed-in part of the app: shows the header, or sends visitors to /login.
import { Navigate, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth-context";

export function RequireAuth() {
  const { status, user, logout } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return <p className="p-10 text-sm text-ink-muted" aria-busy="true">Loading…</p>;
  }
  if (status === "signed-out") {
    // Remember where they were going, so login can bring them back.
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return (
    <>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <nav aria-label="Main" className="flex items-center gap-1 text-sm">
            <span className="mr-4 hidden font-display text-lg sm:inline">Job Hunt</span>
            {[
              ["/dashboard", "Today"],
              ["/applications", "Applications"],
              ["/habits", "Checklist"],
            ].map(([to, label]) => (
              // NavLink knows which page is open, so the current tab is highlighted.
              <NavLink key={to} to={to}
                className={({ isActive }) =>
                  `rounded-sm px-3 py-1.5 ${isActive ? "bg-accent-tint text-accent" : "text-ink-muted hover:text-ink"}`
                }>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-4 text-sm">
            <span className="hidden text-ink-muted sm:inline">{user?.email}</span>
            <button onClick={logout} className="font-medium text-accent hover:underline">
              Sign out
            </button>
          </div>
        </div>
      </header>
      <Outlet />
    </>
  );
}
