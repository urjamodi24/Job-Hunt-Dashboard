// The auth context and its hook live apart from the provider component, so React's
// fast refresh keeps working (a file should export either components or other things).
import { createContext, useContext } from "react";
import type { User } from "./api";

export interface AuthState {
  // "loading" while we ask /auth/refresh whether the browser still has a session.
  status: "loading" | "signed-in" | "signed-out";
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

// Only follow ?next= if it's a path on this site. "//evil.com" or "https://evil.com"
// would turn the login page into an open redirect that phishing links could abuse.
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/applications";
}
