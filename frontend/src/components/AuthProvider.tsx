// Holds "who is signed in" for the whole app.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { authApi, refreshSession, setOnAuthLost, type User } from "../api";
import { AuthContext, type AuthState } from "../auth-context";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthState["status"]>("loading");

  useEffect(() => {
    // If any request finds the session is gone, show the signed-out state.
    setOnAuthLost(() => {
      setUser(null);
      setStatus("signed-out");
    });
    // On page load the in-memory token is gone; the httpOnly cookie may still be valid.
    refreshSession().then((out) => {
      setUser(out?.user ?? null);
      setStatus(out ? "signed-in" : "signed-out");
    });
  }, []);

  const value = useMemo<AuthState>(() => {
    const signIn = (u: User) => {
      setUser(u);
      setStatus("signed-in");
    };
    return {
      status,
      user,
      login: async (email, password) => signIn(await authApi.login(email, password)),
      register: async (email, password) => signIn(await authApi.register(email, password)),
      logout: async () => {
        await authApi.logout().catch(() => {}); // signed out locally even if offline
        setUser(null);
        setStatus("signed-out");
      },
    };
  }, [status, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
