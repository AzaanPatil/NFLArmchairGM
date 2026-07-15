import { useEffect, useState } from "react";
import { fetchMe, logout, loginUrl } from "./api.js";
import DraftClassExplorer from "./pages/DraftClassExplorer.jsx";
import MarketBrowser from "./pages/MarketBrowser.jsx";
import PlayerValueTool from "./pages/PlayerValueTool.jsx";
import ArmchairGM from "./pages/ArmchairGM.jsx";
import Forum from "./pages/Forum.jsx";
import AdminDashboard from "./pages/AdminDashboard.jsx";
import GMTracker from "./pages/GMTracker.jsx";
import CoachTracker from "./pages/CoachTracker.jsx";

const TABS = {
  draft: { label: "Draft Classes", Component: DraftClassExplorer },
  market: { label: "Contract Market", Component: MarketBrowser },
  player: { label: "Player Value", Component: PlayerValueTool },
  gm: { label: "Armchair GM", Component: ArmchairGM },
  forum: { label: "Forum", Component: Forum },
  admin: { label: "Admin", Component: AdminDashboard },
};

// GM Tracker (Phase 9) and Coach Tracker (Phase 10) are in beta -- the
// underlying data/model is still being reviewed, so both stay
// admin-only (backed by IsAdminUser server-side; this is just keeping
// the tab out of view for everyone else, not the real enforcement)
// until the user is comfortable publishing them.
const ADMIN_ONLY_TABS = {
  gmtracker: { label: "GM Tracker (beta)", Component: GMTracker },
  coachtracker: { label: "Coach Tracker (beta)", Component: CoachTracker },
};

/**
 * Guest tier browsing (Phase 2): three read-only tools over
 * Draft_IQ/Market_IQ/Player_IQ data, no login required. The
 * Guest/User/Admin auth proof from Phase 1 stays at the top.
 */
export default function App() {
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("draft");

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

  const visibleTabs = me.user?.tier === "admin" ? { ...TABS, ...ADMIN_ONLY_TABS } : TABS;
  const { Component } = visibleTabs[tab] ?? TABS.draft;

  return (
    <main style={{ fontFamily: "sans-serif", maxWidth: 800, margin: "3rem auto" }}>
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

      <nav style={{ margin: "1.5rem 0", display: "flex", gap: "0.5rem" }}>
        {Object.entries(visibleTabs).map(([key, { label }]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            style={{ fontWeight: tab === key ? "bold" : "normal" }}
          >
            {label}
          </button>
        ))}
      </nav>

      <Component isAuthenticated={me.is_authenticated} tier={me.user?.tier} />
    </main>
  );
}
