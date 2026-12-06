import { useEffect, useState } from "react";
import {
  getTeams, listBuilds, createBuild, getBuild,
  releasePlayer, getWeaknesses, publishBuild,
} from "../api.js";

/**
 * The Armchair GM screen: create/pick a build, see its roster and cap
 * sheet, release a player, and — the Phase 5 centerpiece — the
 * weakness panel ("the most glaring weaknesses on your roster with
 * team depth"). Requires login; App.jsx only renders this tab's
 * content meaningfully for an authenticated User.
 */
export default function ArmchairGM({ isAuthenticated }) {
  const [teams, setTeams] = useState([]);
  const [builds, setBuilds] = useState([]);
  const [selectedTeam, setSelectedTeam] = useState("");
  const [build, setBuild] = useState(null);
  const [weaknesses, setWeaknesses] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) return;
    getTeams().then(setTeams);
    listBuilds().then(setBuilds);
  }, [isAuthenticated]);

  async function handleCreateBuild() {
    if (!selectedTeam) return;
    setLoading(true);
    const b = await createBuild(selectedTeam, 2026, undefined);
    setBuild(b);
    setBuilds((prev) => [b, ...prev]);
    setLoading(false);
    loadWeaknesses(b.id);
  }

  async function openBuild(id) {
    setLoading(true);
    const b = await getBuild(id);
    setBuild(b);
    setLoading(false);
    loadWeaknesses(id);
  }

  async function loadWeaknesses(buildId) {
    const w = await getWeaknesses(buildId, 5);
    setWeaknesses(w.weaknesses);
  }

  async function handleRelease(playerName) {
    if (!build) return;
    const postJune1 = window.confirm(
      `Release ${playerName}?\n\nOK = post-June-1 designation (bigger cap savings now, some dead money pushed to next year)\nCancel = pre-June-1 (all dead money hits this year)`,
    );
    const result = await releasePlayer(build.id, playerName, postJune1);
    if (result.detail && !result.move) {
      alert(result.detail);
      return;
    }
    setBuild(result.build);
    loadWeaknesses(build.id);
  }

  async function handlePublish() {
    if (!build) return;
    const title = window.prompt("Title for this build post?", build.label);
    if (!title) return;
    await publishBuild(build.id, title);
    alert("Published! Check the Forum tab.");
  }

  if (!isAuthenticated) {
    return (
      <p className="text-sm text-slate-600">
        Sign in to unlock Armchair GM — pick a real team and build your roster.
      </p>
    );
  }

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-4">Armchair GM</h2>

      <section className="mb-6 flex flex-wrap items-center gap-2">
        <select value={selectedTeam} onChange={(e) => setSelectedTeam(e.target.value)}>
          <option value="">Pick a team...</option>
          {teams.map((t) => (
            <option key={t.abbreviation} value={t.id ?? t.abbreviation}>
              {t.city} {t.name} ({t.abbreviation})
            </option>
          ))}
        </select>
        <button onClick={handleCreateBuild} disabled={!selectedTeam || loading}>
          New Build
        </button>

        {builds.length > 0 && (
          <div className="w-full mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            My builds:
            {builds.map((b) => (
              <button key={b.id} onClick={() => openBuild(b.id)} className="bg-slate-600 hover:bg-slate-700">
                {b.label}
              </button>
            ))}
          </div>
        )}
      </section>

      {loading && <p className="text-sm text-slate-400">Loading...</p>}

      {build && (
        <>
          <section className="mb-6 flex flex-wrap items-center justify-between gap-3 bg-slate-50 border border-slate-200 rounded-lg p-4">
            <div>
              <h3 className="font-semibold text-slate-800">
                {build.label} — {build.team_abbreviation} ({build.league_year})
              </h3>
              <p className="text-sm text-slate-600 mt-1">
                Cap space (top-51): <strong className="text-slate-900">${build.cap_sheet.cap_space_offseason}M</strong>{" "}
                · Dead money: ${build.cap_sheet.dead_money_total}M · League cap: ${build.cap_sheet.league_cap}M
              </p>
            </div>
            <button onClick={handlePublish}>Publish to Forum</button>
          </section>

          {/* Phase 5 centerpiece */}
          <section className="mb-6 border border-amber-200 bg-amber-50 rounded-lg p-4">
            <h3 className="font-semibold text-slate-800 mb-2">Roster Weaknesses</h3>
            {!weaknesses ? (
              <p className="text-sm text-slate-400">Loading...</p>
            ) : (
              <ol className="space-y-3">
                {weaknesses.map((w) => (
                  <li key={w.position} className="text-sm text-slate-700">
                    <strong className="text-slate-900">{w.position}</strong> — {w.depth_status} ({w.count} rostered,
                    avg ${w.avg_value_aav}M vs. league median ${w.league_median_aav}M)
                    <ul className="mt-1 ml-4 list-disc text-slate-600 space-y-0.5">
                      {w.notes.map((n, i) => <li key={i}>{n}</li>)}
                    </ul>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section>
            <h3 className="font-semibold text-slate-800 mb-2">Roster</h3>
            <div className="overflow-x-auto">
              <table>
                <thead>
                  <tr><th>Player</th><th>Pos</th><th>Age</th><th>Cap Hit</th><th></th></tr>
                </thead>
                <tbody>
                  {build.roster.map((e) => (
                    <tr key={e.id}>
                      <td className="font-medium text-slate-700">{e.player.name}</td>
                      <td>{e.player.position}</td>
                      <td>{e.player.age ?? "-"}</td>
                      <td>${e.cap_hit_this_year}M</td>
                      <td>
                        <button onClick={() => handleRelease(e.player.name)} className="bg-red-600 hover:bg-red-700">
                          Release
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
