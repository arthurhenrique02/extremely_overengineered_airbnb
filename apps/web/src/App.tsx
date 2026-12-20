import { useEffect, useState } from "react";
import { getMe, logout, type Me } from "./api";

// Thin two-state app (Fase 1 ticket 05): a login entry and one protected view.
// No design system, no router — just enough to exercise the BFF cookie session.
export function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getMe()
      .then(setMe)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p>Loading…</p>;

  if (!me) {
    return (
      <main>
        <h1>Airbnb (overengineered)</h1>
        {/* Full navigation to the BFF, which redirects to the IdP login. */}
        <a href="/login">Log in</a>
      </main>
    );
  }

  return (
    <main>
      <h1>Welcome, {me.username}</h1>
      <p data-testid="email">{me.email}</p>
      <button
        type="button"
        onClick={() => {
          logout().then(() => setMe(null));
        }}
      >
        Log out
      </button>
    </main>
  );
}
