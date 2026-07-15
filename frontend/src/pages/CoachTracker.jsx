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
      <h2>Coach Tracker <em>(beta — admin only)</em></h2>
      <p>
        Coaching-tree success index: how a mentor's disciples fared once
        they became head coaches themselves — pooled win/loss/playoff
        record and championships across every transitive protégé, not
        the mentor's own record.
      </p>
      <p style={{ fontSize: "0.85em", color: "#666" }}>
        Sources: coaching-tree relationships researched from Wikipedia,
        Pro-Football-Reference, and contemporaneous NFL reporting — see the
        source note on each tree edge below. Game results and head-coach
        identity via{" "}
        <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer">
          nflverse
        </a>{" "}
        (courtesy Lee Sharpe and the nflverse open-data project).
      </p>

      <label>
        <input
          type="checkbox"
          checked={eliteOnly}
          onChange={(e) => setEliteOnly(e.target.checked)}
        />{" "}
        Elite trees only (top decile)
      </label>

      {loading ? (
        <p>Loading...</p>
      ) : (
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
                style={{ cursor: "pointer", fontWeight: r.is_elite ? "bold" : "normal" }}
              >
                <td>{i + 1}</td>
                <td>{r.name}</td>
                <td>{r.num_disciples}</td>
                <td>{(r.disciples_weighted_win_pct * 100).toFixed(1)}%</td>
                <td>{r.disciples_championships}</td>
                <td>{r.percentile?.toFixed(1)}</td>
                <td>{r.is_elite ? "Elite" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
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

  if (!detail) return <p>Loading coach detail...</p>;

  // Group disciples by generation for a simple indented-list rendering
  // of the tree structure (no diagram library available here).
  const byGeneration = {};
  (tree?.disciples ?? []).forEach((d) => {
    (byGeneration[d.generation] ??= []).push(d);
  });

  return (
    <div style={{ border: "1px solid #ccc", padding: "1rem", marginTop: "1rem" }}>
      <button onClick={onClose} style={{ float: "right" }}>Close</button>
      <h3>{detail.name}</h3>

      <h4>Coaching Stints</h4>
      <ul>
        {detail.stints.map((s, i) => (
          <li key={i}>
            {s.team} {s.start_season}–{s.end_season}: {s.wins}-{s.losses}-{s.ties}
          </li>
        ))}
      </ul>

      <h4>Career Record</h4>
      {detail.record ? (
        <p>
          {detail.record.wins}-{detail.record.losses}-{detail.record.ties} (
          {(detail.record.win_pct * 100).toFixed(1)}%), {detail.record.championships} championship(s),{" "}
          {detail.record.first_season}–{detail.record.last_season}
        </p>
      ) : (
        <p>No recorded games (career predates 1999, or hasn't started yet).</p>
      )}

      <h4>Coaching Tree</h4>
      {detail.tree_index ? (
        <p>
          {detail.tree_index.num_disciples} disciples became head coaches,{" "}
          {(detail.tree_index.disciples_weighted_win_pct * 100).toFixed(1)}% combined win rate,{" "}
          {detail.tree_index.disciples_championships} championship(s)
          {detail.tree_index.is_eligible
            ? ` (percentile ${detail.tree_index.percentile.toFixed(1)}${detail.tree_index.is_elite ? " — Elite" : ""})`
            : ` (not enough data to rank: ${detail.tree_index.ineligible_reason})`}
        </p>
      ) : (
        <p>Not a mentor to any coach who became a head coach (in the curated pilot dataset).</p>
      )}

      {Object.keys(byGeneration).length > 0 && (
        <>
          <h5>Disciple tree</h5>
          {Object.entries(byGeneration).sort(([a], [b]) => a - b).map(([gen, coaches]) => (
            <div key={gen} style={{ marginLeft: `${gen * 1.5}rem` }}>
              {coaches.map((c) => (
                <div key={c.coach_id} style={{ marginBottom: "0.4rem" }}>
                  <div>
                    Gen {gen}: {c.name}
                    {c.record && ` (${c.record.wins}-${c.record.losses}-${c.record.ties}, ${c.record.championships} championship(s))`}
                  </div>
                  {c.source_notes && (
                    <div style={{ fontSize: "0.8em", color: "#666" }}>Source: {c.source_notes}</div>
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
