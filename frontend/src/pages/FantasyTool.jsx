import { useEffect, useState } from "react";
import { getFantasyProjections, getFantasyRankings } from "../api.js";

const POSITIONS = ["", "QB", "RB", "WR", "TE"];
const SEASONS = ["", "2025", "2024", "2023", "2022", "2021", "2020"];

/**
 * Fantasy Tool (Phase 11): season-long fantasy rankings (how players
 * actually scored a real season) and next-season projections (a
 * recency-weighted points-per-game heuristic — see
 * Fantasy_IQ/systems/rankings.py's docstring for why this doesn't use
 * an age-curve trend adjustment the way Player_IQ's real value model
 * does: all_stats.csv's age column is unpopulated). Guest tier, same
 * as the other Draft/Market/Player tools — not hand-curated data, just
 * a deterministic scoring function over stats those tools already serve.
 */
export default function FantasyTool() {
  const [mode, setMode] = useState("rankings"); // "rankings" | "projections"
  const [scoring, setScoring] = useState("ppr");
  const [position, setPosition] = useState("");
  const [season, setSeason] = useState("");
  const [rows, setRows] = useState([]);
  const [resolvedSeason, setResolvedSeason] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    if (mode === "rankings") {
      getFantasyRankings({ season: season || undefined, scoring, position: position || undefined })
        .then((data) => {
          setRows(data.rankings);
          setResolvedSeason(data.season);
        })
        .finally(() => setLoading(false));
    } else {
      getFantasyProjections({ scoring, position: position || undefined })
        .then(setRows)
        .finally(() => setLoading(false));
    }
  }, [mode, scoring, position, season]);

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-1">Fantasy Football</h2>
      <p className="text-sm text-slate-600 mb-4">
        Season-long fantasy rankings and next-season projections for QB/RB/WR/TE, computed from the
        same real box-score data as the Player Value tool. Kickers and team defenses aren't covered yet —
        that data isn't collected. Projections are a simple recency-weighted heuristic, not a trained model.
      </p>

      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="flex rounded-md overflow-hidden border border-slate-300">
          {["rankings", "projections"].map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={
                "!rounded-none !shadow-none px-3 py-1.5 text-sm font-medium capitalize " +
                (mode === m ? "!bg-blue-600 text-white" : "!bg-white !text-slate-600 hover:!bg-slate-100")
              }
            >
              {m}
            </button>
          ))}
        </div>

        <label className="flex items-center gap-2 text-sm text-slate-600">
          Scoring:
          <select value={scoring} onChange={(e) => setScoring(e.target.value)}>
            <option value="standard">Standard</option>
            <option value="half_ppr">Half PPR</option>
            <option value="ppr">PPR</option>
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-slate-600">
          Position:
          <select value={position} onChange={(e) => setPosition(e.target.value)}>
            {POSITIONS.map((p) => (
              <option key={p} value={p}>{p || "All"}</option>
            ))}
          </select>
        </label>

        {mode === "rankings" && (
          <label className="flex items-center gap-2 text-sm text-slate-600">
            Season:
            <select value={season} onChange={(e) => setSeason(e.target.value)}>
              {SEASONS.map((s) => (
                <option key={s} value={s}>{s || "Latest"}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {mode === "rankings" && resolvedSeason && (
        <p className="text-xs text-slate-400 mb-3">Showing {resolvedSeason} season</p>
      )}

      {loading ? (
        <p className="text-sm text-slate-400">Loading...</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-slate-400">No data for this selection.</p>
      ) : (
        <div className="overflow-x-auto">
          <table>
            <thead>
              {mode === "rankings" ? (
                <tr>
                  <th>Rank</th><th>Pos Rank</th><th>Player</th><th>Team</th><th>Pos</th>
                  <th>Games</th><th>Points</th><th>PPG</th>
                </tr>
              ) : (
                <tr>
                  <th>Rank</th><th>Pos Rank</th><th>Player</th><th>Team</th><th>Pos</th>
                  <th>Projected PPG</th><th>Projected Points</th><th>Basis</th>
                </tr>
              )}
            </thead>
            <tbody>
              {rows.slice(0, 50).map((r) => (
                <tr key={`${r.player_name}-${r.team}`}>
                  <td className="text-slate-400">{r.rank}</td>
                  <td>
                    <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-xs">
                      {r.position}{r.position_rank}
                    </span>
                  </td>
                  <td className="font-medium text-slate-800">{r.player_name}</td>
                  <td className="text-slate-500">{r.team}</td>
                  <td>{r.position}</td>
                  {mode === "rankings" ? (
                    <>
                      <td>{r.games}</td>
                      <td>{r.fantasy_points}</td>
                      <td className="font-medium">{r.points_per_game}</td>
                    </>
                  ) : (
                    <>
                      <td className="font-medium">{r.projected_ppg}</td>
                      <td>{r.projected_points}</td>
                      <td className="text-slate-400 text-xs">{r.basis_seasons.join(", ")}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
