// Wraps the signed-in part of the app: shows the header, or sends visitors to /login.
import { Navigate, Outlet, useLocation } from "react-router-dom";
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
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-3">
          <span className="font-display text-lg">Job Hunt</span>
          <div className="flex items-center gap-4 text-sm">
            <span className="text-ink-muted">{user?.email}</span>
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
