// /login and /register share one split-screen layout and one form.
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { safeNext, useAuth } from "../auth-context";

const input =
  "w-full rounded-sm border border-border-strong bg-surface px-3 py-2 text-sm placeholder:text-ink-muted";

// A hint, not a rule: the server only enforces 10+ characters. Length matters most.
function strength(pw: string): { label: string; tone: string } | null {
  if (!pw) return null;
  if (pw.length < 10) return { label: `${10 - pw.length} more characters`, tone: "rejected" };
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(pw)).length;
  return pw.length >= 14 || kinds >= 3
    ? { label: "Strong", tone: "offer" }
    : { label: "Okay. Longer is stronger", tone: "interview" };
}

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (auth.status === "signed-in") return <Navigate to={next} replace />;

  const isLogin = mode === "login";
  const hint = isLogin ? null : strength(password);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await (isLogin ? auth.login : auth.register)(email, password);
      navigate(next, { replace: true });
    } catch (err) {
      // Show the server's message as-is: for login it's deliberately one merged message.
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen md:grid-cols-2">
      <section className="hidden flex-col justify-between bg-accent-tint p-12 md:flex">
        <span className="font-display text-xl">Job Hunt</span>
        <div>
          <p className="font-display text-4xl leading-tight">
            Every application, saved job and interview in one place.
          </p>
          <p className="mt-4 text-ink-muted">No more job links lost in chats.</p>
        </div>
        <span />
      </section>

      <section className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4">
          <h1 className="font-display text-3xl">{isLogin ? "Sign in" : "Create your account"}</h1>

          <label className="block text-sm">
            Email
            <input type="email" required autoFocus autoComplete="email" className={input}
              value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>

          <label className="block text-sm">
            Password
            <div className="relative">
              <input type={show ? "text" : "password"} required minLength={isLogin ? 1 : 10}
                autoComplete={isLogin ? "current-password" : "new-password"}
                className={`${input} pr-16`} value={password}
                onChange={(e) => setPassword(e.target.value)} />
              <button type="button" onClick={() => setShow((s) => !s)}
                aria-label={show ? "Hide password" : "Show password"}
                className="absolute inset-y-0 right-2 text-xs font-medium text-accent">
                {show ? "Hide" : "Show"}
              </button>
            </div>
          </label>
          {hint && (
            <p className="text-xs" style={{ color: `var(--status-${hint.tone}-ink)` }}>{hint.label}</p>
          )}

          {error && (
            <p role="alert" className="rounded-sm px-3 py-2 text-sm"
              style={{ background: "var(--status-rejected-tint)", color: "var(--status-rejected-ink)" }}>
              {error}
            </p>
          )}

          <button disabled={busy}
            className="w-full rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover disabled:opacity-60">
            {busy ? "Please wait…" : isLogin ? "Sign in" : "Create account"}
          </button>

          <p className="text-center text-sm text-ink-muted">
            {isLogin ? "New here? " : "Already have an account? "}
            <Link to={`${isLogin ? "/register" : "/login"}?next=${encodeURIComponent(next)}`}
              className="font-medium text-accent hover:underline">
              {isLogin ? "Create an account" : "Sign in"}
            </Link>
          </p>
        </form>
      </section>
    </main>
  );
}
