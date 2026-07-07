import { useEffect, useState } from "react";
import { fetchMe, logout, loginUrl } from "./api.js";

/**
 * Minimal proof that the three tiers are wired end-to-end from the
 * browser: Guest sees login buttons, User/Admin see their tier and a
 * logout button. Real routing/pages come with each feature phase —
 * this is deliberately not more than that yet.
 */
export default function App() {
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchMe()
      .then(setMe)
      .finally(() => setLoading(false));
  }, []);

  async function handleLogout() {
    await logout();
    setMe({ is_authenticated: false, user: null });
  }

  if (loading) return <p>Loading...</p>;

  return (
    <main style={{ fontFamily: "sans-serif", maxWidth: 480, margin: "3rem auto" }}>
      <h1>NFLArmchairGM</h1>

      {!me.is_authenticated ? (
        <section>
          <p>Browsing as Guest.</p>
          <a href={loginUrl("google")}>
            <button>Sign in with Google</button>
          </a>{" "}
          <a href={loginUrl("apple")}>
            <button>Sign in with Apple</button>
          </a>
        </section>
      ) : (
        <section>
          <p>
            Signed in as <strong>{me.user.email}</strong> — tier:{" "}
            <strong>{me.user.tier}</strong>
          </p>
          <button onClick={handleLogout}>Log out</button>
        </section>
      )}
    </main>
  );
}
