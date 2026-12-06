import { useEffect, useState } from "react";
import { getCoachDetail, getCoachTreeDetail, getCoachTreeLeaderboard } from "../api.js";

/**
 * Coach Tracker (Phase 10): coaching-tree success index leaderboard
 * and per-tree disciple structure (multi-generational — e.g. Mike
 * Shanahan -> Kyle Shanahan -> Sean McVay -> McVay's own disciples).
 * Admin-only while in beta (backed by IsAdminUser server-side; see
 * coach/views.py) — the underlying tree curation is still being
 * reviewed, so this stays out of Guest/User view until the user is
 * comfortable publishing it. Same "written but not run" caveat as
 * every other frontend file in this project: no Node.js in this dev
 * environment.
 */
export default function CoachTracker() {
  const [eliteOnly, setEliteOnly] = useState(false);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedCoachId, setSelectedCoachId] = useState(null);

  useEffect(() => {
    setLoading(true);
    getCoachTreeLeaderboard({ eliteOnly, limit: 25 })
      .then(setRows)
      .finally(() => setLoading(false));
  }, [eliteOnly]);

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2 mb-1">
        Coach Tracker
        <span className="text-xs font-semibold uppercase tracking-wide bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full">
          Beta — Admin only
        </span>
      </h2>
      <p className="text-sm text-slate-600 mb-2">
        Coaching-tree success index: how a mentor's disciples fared once
        they became head coaches themselves — pooled win/loss/playoff
        record and championships across every transitive protégé, not
        the mentor's own record.
      </p>
      <p className="text-xs text-slate-400 border-l-2 border-slate-200 pl-2 mb-4">
        Sources: coaching-tree relationships researched from Wikipedia,
        Pro-Football-Reference, and contemporaneous NFL reporting — see the
        source note on each tree edge below. Game results and head-coach
        identity via{" "}
        <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer" className="text-blue-500 hover:underline">
          nflverse
        </a>{" "}
        (courtesy Lee Sharpe and the nflverse open-data project).
      </p>

      <label className="flex items-center gap-2 text-sm text-slate-600 mb-4">
        <input
          type="checkbox"
          checked={eliteOnly}
          onChange={(e) => setEliteOnly(e.target.checked)}
          className="rounded border-slate-300"
        />
        Elite trees only (top decile)
      </label>

      {loading ? (
        <p className="text-sm text-slate-400">Loading...</p>
      ) : (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Mentor</th>
                <th>Disciples</th>
                <th>Disciple win %</th>
                <th>Championships</th>
                <th>Percentile</th>
                <th>Elite</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr
                  key={r.coach_id}
                  onClick={() => setSelectedCoachId(r.coach_id)}
                  className="cursor-pointer"
                >
                  <td className="text-slate-400">{i + 1}</td>
                  <td className="font-medium text-slate-800">{r.name}</td>
                  <td>{r.num_disciples}</td>
                  <td>{(r.disciples_weighted_win_pct * 100).toFixed(1)}%</td>
                  <td>{r.disciples_championships}</td>
                  <td>{r.percentile?.toFixed(1)}</td>
                  <td>
                    {r.is_elite && (
                      <span className="rounded-full bg-blue-100 text-blue-700 px-2 py-0.5 text-xs font-medium">
                        Elite
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedCoachId && (
        <CoachDetail coachId={selectedCoachId} onClose={() => setSelectedCoachId(null)} />
      )}
    </div>
  );
}

function CoachDetail({ coachId, onClose }) {
  const [detail, setDetail] = useState(null);
  const [tree, setTree] = useState(null);

  useEffect(() => {
    getCoachDetail(coachId).then(setDetail);
    getCoachTreeDetail(coachId).then(setTree);
  }, [coachId]);

  if (!detail) return <p className="text-sm text-slate-400 mt-4">Loading coach detail...</p>;

  // Group disciples by generation for a simple indented-list rendering
  // of the tree structure (no diagram library available here).
  const byGeneration = {};
  (tree?.disciples ?? []).forEach((d) => {
    (byGeneration[d.generation] ??= []).push(d);
  });

  return (
    <div className="relative bg-slate-50 border border-slate-200 rounded-lg p-4 mt-4">
      <button onClick={onClose} className="absolute top-3 right-3 bg-slate-600 hover:bg-slate-700">
        Close
      </button>
      <h3 className="text-lg font-semibold text-slate-900 mb-3">{detail.name}</h3>

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Coaching Stints</h4>
      <ul className="divide-y divide-slate-200 mb-4">
        {detail.stints.map((s, i) => (
          <li key={i} className="py-1.5 text-sm text-slate-700">
            {s.team} {s.start_season}–{s.end_season}: {s.wins}-{s.losses}-{s.ties}
          </li>
        ))}
      </ul>

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Career Record</h4>
      {detail.record ? (
        <p className="text-sm text-slate-700 mb-4">
          {detail.record.wins}-{detail.record.losses}-{detail.record.ties} (
          {(detail.record.win_pct * 100).toFixed(1)}%), {detail.record.championships} championship(s),{" "}
          {detail.record.first_season}–{detail.record.last_season}
        </p>
      ) : (
        <p className="text-sm text-slate-400 mb-4">No recorded games (career predates 1999, or hasn't started yet).</p>
      )}

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Coaching Tree</h4>
      {detail.tree_index ? (
        <p className="text-sm text-slate-700 mb-2">
          {detail.tree_index.num_disciples} disciples became head coaches,{" "}
          {(detail.tree_index.disciples_weighted_win_pct * 100).toFixed(1)}% combined win rate,{" "}
          {detail.tree_index.disciples_championships} championship(s)
          {detail.tree_index.is_eligible
            ? ` (percentile ${detail.tree_index.percentile.toFixed(1)}${detail.tree_index.is_elite ? " — Elite" : ""})`
            : ` (not enough data to rank: ${detail.tree_index.ineligible_reason})`}
        </p>
      ) : (
        <p className="text-sm text-slate-400 mb-2">
          Not a mentor to any coach who became a head coach (in the curated pilot dataset).
        </p>
      )}

      {Object.keys(byGeneration).length > 0 && (
        <>
          <h5 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mt-3 mb-1.5">Disciple tree</h5>
          {Object.entries(byGeneration).sort(([a], [b]) => a - b).map(([gen, coaches]) => (
            <div key={gen} style={{ marginLeft: `${gen * 1.5}rem` }}>
              {coaches.map((c) => (
                <div key={c.coach_id} className="mb-2 text-sm">
                  <div className="text-slate-700">
                    <span className="text-slate-400">Gen {gen}:</span>{" "}
                    <span className="font-medium text-slate-900">{c.name}</span>
                    {c.record && ` (${c.record.wins}-${c.record.losses}-${c.record.ties}, ${c.record.championships} championship(s))`}
                  </div>
                  {c.source_notes && (
                    <div className="text-xs text-slate-400">Source: {c.source_notes}</div>
                  )}
                </div>
              ))}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
