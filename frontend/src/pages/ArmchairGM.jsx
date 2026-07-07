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
    return <p>Sign in to unlock Armchair GM — pick a real team and build your roster.</p>;
  }

  return (
    <div>
      <h2>Armchair GM</h2>

      <section style={{ marginBottom: "1.5rem" }}>
        <select value={selectedTeam} onChange={(e) => setSelectedTeam(e.target.value)}>
          <option value="">Pick a team...</option>
          {teams.map((t) => (
            <option key={t.abbreviation} value={t.id ?? t.abbreviation}>
              {t.city} {t.name} ({t.abbreviation})
            </option>
          ))}
        </select>{" "}
        <button onClick={handleCreateBuild} disabled={!selectedTeam || loading}>
          New Build
        </button>

        {builds.length > 0 && (
          <div style={{ marginTop: "0.5rem" }}>
            My builds:{" "}
            {builds.map((b) => (
              <button key={b.id} onClick={() => openBuild(b.id)} style={{ marginRight: 4 }}>
                {b.label}
              </button>
            ))}
          </div>
        )}
      </section>

      {loading && <p>Loading...</p>}

      {build && (
        <>
          <section style={{ marginBottom: "1.5rem" }}>
            <h3>{build.label} — {build.team_abbreviation} ({build.league_year})</h3>
            <p>
              Cap space (top-51): <strong>${build.cap_sheet.cap_space_offseason}M</strong> | Dead
              money: ${build.cap_sheet.dead_money_total}M | League cap: ${build.cap_sheet.league_cap}M
            </p>
            <button onClick={handlePublish}>Publish to Forum</button>
          </section>

          {/* Phase 5 centerpiece */}
          <section style={{ marginBottom: "1.5rem", border: "1px solid #888", padding: "0.75rem" }}>
            <h3>Roster Weaknesses</h3>
            {!weaknesses ? (
              <p>Loading...</p>
            ) : (
              <ol>
                {weaknesses.map((w) => (
                  <li key={w.position} style={{ marginBottom: "0.5rem" }}>
                    <strong>{w.position}</strong> — {w.depth_status} ({w.count} rostered,
                    avg ${w.avg_value_aav}M vs. league median ${w.league_median_aav}M)
                    <ul>
                      {w.notes.map((n, i) => <li key={i}>{n}</li>)}
                    </ul>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section>
            <h3>Roster</h3>
            <table>
              <thead>
                <tr><th>Player</th><th>Pos</th><th>Age</th><th>Cap Hit</th><th></th></tr>
              </thead>
              <tbody>
                {build.roster.map((e) => (
                  <tr key={e.id}>
                    <td>{e.player.name}</td>
                    <td>{e.player.position}</td>
                    <td>{e.player.age ?? "-"}</td>
                    <td>${e.cap_hit_this_year}M</td>
                    <td><button onClick={() => handleRelease(e.player.name)}>Release</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}
