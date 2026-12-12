import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./components/AuthProvider";
import { RequireAuth } from "./components/RequireAuth";
import { ApplicationDetailPage } from "./pages/ApplicationDetailPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { AuthPage } from "./pages/AuthPage";
import { HabitsPage } from "./pages/HabitsPage";

// Lazy: the chart library (Recharts) is big, so it only downloads when Today is opened.
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        {/* Everything inside RequireAuth needs a signed-in user. */}
        <Route element={<RequireAuth />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/dashboard"
            element={
              <Suspense fallback={<p className="p-10 text-sm text-ink-muted">Loading…</p>}>
                <DashboardPage />
              </Suspense>
            }
          />
          <Route path="/applications" element={<ApplicationsPage />} />
          <Route path="/applications/:id" element={<ApplicationDetailPage />} />
          <Route path="/habits" element={<HabitsPage />} />
        </Route>
        <Route path="*" element={<p className="p-10">Page not found.</p>} />
      </Routes>
    </AuthProvider>
  );
}
