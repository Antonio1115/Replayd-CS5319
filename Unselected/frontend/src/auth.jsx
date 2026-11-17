import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { api, getToken, setToken } from "./api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(() => Boolean(getToken()));
  // The picture lives in the Profile Service, not the Auth Service, so it is loaded separately.
  const [avatarUrl, setAvatarUrl] = useState(null);

  useEffect(() => {
    setAvatarUrl(null);
    if (!user) return;
    let cancelled = false;
    api
      .getProfile(user.username)
      .then((p) => !cancelled && setAvatarUrl(p.avatar_url))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user]);

  useEffect(() => {
    if (!getToken()) return;
    api
      .me()
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, []);

  const value = useMemo(() => {
    const start = (session) => {
      setToken(session.token);
      setUser(session.user);
      return session.user;
    };
    return {
      user,
      loading,
      avatarUrl,
      setAvatarUrl,
      canSeeEvents: Boolean(user?.is_admin),
      login: async (username, password) => start(await api.login(username, password)),
      register: async (username, password) => start(await api.register(username, password)),
      logout: () => {
        setToken(null);
        setUser(null);
      },
    };
  }, [user, loading, avatarUrl]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

export function RequireAdmin({ children }) {
  const { user, loading, canSeeEvents } = useAuth();
  const location = useLocation();
  if (loading) return null;
  if (canSeeEvents) return children;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  return <AdminOnly />;
}

function AdminOnly() {
  return (
    <div className="mx-auto grid max-w-md justify-items-center gap-2 rounded-xl border border-dashed bg-card/50 px-6 py-10 text-center">
      <ShieldAlert className="size-8 text-primary/60" />
      <h1 className="text-lg font-semibold">Admins only</h1>
      <p className="text-sm text-muted-foreground">The Event Router monitor is only available to the admin account.</p>
    </div>
  );
}

export function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return null;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  return children;
}
