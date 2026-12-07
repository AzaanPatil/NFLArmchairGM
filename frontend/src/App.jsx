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
import FantasyTool from "./pages/FantasyTool.jsx";
import MockDraft from "./pages/MockDraft.jsx";
import Pickem from "./pages/Pickem.jsx";

// Mock Draft (Phase 12) is open to everyone; each draft year has its own
// beta switch server-side, so a Guest just sees "opens closer to the draft"
// until an admin makes a year public.
const TABS = {
  mockdraft: { label: "Mock Draft", Component: MockDraft },
  // Phase 13 Pick'em: open to everyone, seasons gated server-side by their beta switch.
  pickem: { label: "Pick'em", Component: Pickem },
  draft: { label: "Draft Classes", Component: DraftClassExplorer },
  market: { label: "Contract Market", Component: MarketBrowser },
  player: { label: "Player Value", Component: PlayerValueTool },
  fantasy: { label: "Fantasy Football", Component: FantasyTool },
  gm: { label: "Armchair GM", Component: ArmchairGM },
  forum: { label: "Forum", Component: Forum },
  admin: { label: "Admin", Component: AdminDashboard },
};

const PROVIDER_NAMES = { google: "Google", apple: "Apple" };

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
  // ?tab=... picks the starting tab, so links like a shared mock draft
  // (/?tab=mockdraft&shared=<id>) open in the right place.
  const [tab, setTabState] = useState(() => new URLSearchParams(window.location.search).get("tab") || "draft");

  function setTab(key) {
    setTabState(key);
    // Drop extras like ?shared= so going back to a tab doesn't reopen a shared draft.
    window.history.replaceState(null, "", `?tab=${key}`);
  }

  useEffect(() => {
    fetchMe()
      .then(setMe)
      .finally(() => setLoading(false));
  }, []);

  async function handleLogout() {
    await logout();
    // Re-ask the server so the sign-in buttons come back.
    setMe(await fetchMe());
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen text-slate-400 text-sm">
        Loading...
      </div>
    );
  }

  const visibleTabs = me.user?.tier === "admin" ? { ...TABS, ...ADMIN_ONLY_TABS } : TABS;
  const { Component } = visibleTabs[tab] ?? TABS.draft;

  return (
    <div className="min-h-screen">
      <header className="bg-slate-900 text-white">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between gap-4">
          <h1 className="text-lg font-bold tracking-tight">
            🏈 NFL<span className="text-blue-400">ArmchairGM</span>
          </h1>

          {!me.is_authenticated ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400 hidden sm:inline">Browsing as Guest</span>
              {/* Only providers whose keys are set on the server get a button. */}
              {(me.login_providers || []).map((provider) => (
                <a key={provider} href={loginUrl(provider)}>
                  <button className="bg-white text-slate-900 hover:bg-slate-200">
                    Sign in with {PROVIDER_NAMES[provider] || provider}
                  </button>
                </a>
              ))}
            </div>
          ) : (
            <div className="flex items-center gap-3 text-sm">
              <span className="text-slate-300">
                {me.user.email}{" "}
                <span className="ml-1 rounded-full bg-blue-500/20 text-blue-300 px-2 py-0.5 text-xs uppercase tracking-wide">
                  {me.user.tier}
                </span>
              </span>
              <button onClick={handleLogout} className="bg-slate-700 hover:bg-slate-600">
                Log out
              </button>
            </div>
          )}
        </div>

        <nav className="max-w-5xl mx-auto px-4 flex gap-1 overflow-x-auto">
          {Object.entries(visibleTabs).map(([key, { label }]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={
                "!rounded-none !shadow-none px-3 py-2 text-sm font-medium border-b-2 transition-colors whitespace-nowrap " +
                (tab === key
                  ? "!bg-transparent border-blue-400 text-white"
                  : "!bg-transparent border-transparent text-slate-400 hover:text-white")
              }
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="max-w-5xl mx-auto px-4 py-6">
        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-5">
          <Component key={tab} isAuthenticated={me.is_authenticated} tier={me.user?.tier} />
        </div>
      </main>

      <footer className="max-w-5xl mx-auto px-4 pb-8 text-xs text-slate-400">
        Data credits: contracts from{" "}
        <a href="https://overthecap.com" target="_blank" rel="noreferrer" className="underline hover:text-slate-600">OverTheCap</a>;
        games, drafts and trades from{" "}
        <a href="https://github.com/nflverse" target="_blank" rel="noreferrer" className="underline hover:text-slate-600">nflverse</a>{" "}
        (Lee Sharpe); draft prospect rankings and draft order from{" "}
        <a href="https://www.espn.com/nfl/draft" target="_blank" rel="noreferrer" className="underline hover:text-slate-600">ESPN</a>.
        NFLArmchairGM is a fan project, not affiliated with the NFL or any team.{" "}
        <a href="/privacy/" className="underline hover:text-slate-600">Privacy</a>
        {" · "}
        <a href="/terms/" className="underline hover:text-slate-600">Terms</a>
      </footer>
    </div>
  );
}
