import { useEffect, useState } from "react";
import { getGMDetail, getGMLeaderboard, getGMPositions } from "../api.js";

/**
 * GM Tracker (Phase 9): draft/free-agency value index leaderboard,
 * "[Department] Specialist" tags, and per-GM position niche
 * breakdown. Admin-only while in beta (backed by IsAdminUser
 * server-side; see gm/views.py) — the underlying data/model is still
 * being reviewed, so this stays out of Guest/User view until the user
 * is comfortable publishing it. Same "written but not run" caveat as
 * every other frontend file in this project: no Node.js in this dev
 * environment.
 */
export default function GMTracker() {
  const [index, setIndex] = useState("draft");
  const [specialistsOnly, setSpecialistsOnly] = useState(false);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedGmId, setSelectedGmId] = useState(null);

  useEffect(() => {
    setLoading(true);
    getGMLeaderboard({ index, specialistsOnly, limit: 25 })
      .then(setRows)
      .finally(() => setLoading(false));
  }, [index, specialistsOnly]);

  return (
    <div>
      <h2>GM Tracker <em>(beta — admin only)</em></h2>
      <p>
        Draft value and free agency value indices per GM, with
        "[Department] Specialist" tags for the top decile and each
        GM's best/worst positions.
      </p>
      <p style={{ fontSize: "0.85em", color: "#666" }}>
        Sources: GM tenure history researched from Wikipedia, Pro-Football-Reference,
        and contemporaneous NFL reporting — see the source note on each tenure entry
        below. Draft, contract, and trade data via{" "}
        <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer">
          nflverse
        </a>{" "}
        (courtesy Lee Sharpe and the nflverse open-data project).
      </p>

      <label>
        Index:{" "}
        <select value={index} onChange={(e) => setIndex(e.target.value)}>
          <option value="draft">Draft</option>
          <option value="fa">Free Agency</option>
        </select>
      </label>{" "}
      <label>
        <input
          type="checkbox"
          checked={specialistsOnly}
          onChange={(e) => setSpecialistsOnly(e.target.checked)}
        />{" "}
        Specialists only
      </label>

      {loading ? (
        <p>Loading...</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Rank</th>
              <th>GM</th>
              <th>Percentile</th>
              <th>Specialist</th>
              {index === "draft" ? (
                <>
                  <th>Surplus/pick</th>
                  <th>Hit rate</th>
                  <th>Picks</th>
                </>
              ) : (
                <>
                  <th>Composite</th>
                  <th>Signings hit rate</th>
                  <th>Trades hit rate</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr
                key={r.gm_id}
                onClick={() => setSelectedGmId(r.gm_id)}
                style={{ cursor: "pointer", fontWeight: r.is_specialist ? "bold" : "normal" }}
              >
                <td>{i + 1}</td>
                <td>{r.name}</td>
                <td>{r.percentile?.toFixed(1)}</td>
                <td>{r.is_specialist ? (index === "draft" ? "Draft Specialist" : "Free Agency Specialist") : ""}</td>
                {index === "draft" ? (
                  <>
                    <td>{r.surplus_per_pick?.toFixed(2)}</td>
                    <td>{(r.hit_rate * 100).toFixed(0)}%</td>
                    <td>{r.total_picks}</td>
                  </>
                ) : (
                  <>
                    <td>{r.composite_index?.toFixed(2)}</td>
                    <td>{(r.signings_hit_rate * 100).toFixed(0)}%</td>
                    <td>{(r.trades_hit_rate * 100).toFixed(0)}%</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {selectedGmId && (
        <GMDetail gmId={selectedGmId} onClose={() => setSelectedGmId(null)} />
      )}
    </div>
  );
}

function GMDetail({ gmId, onClose }) {
  const [detail, setDetail] = useState(null);
  const [positionDomain, setPositionDomain] = useState("draft");
  const [positions, setPositions] = useState(null);

  useEffect(() => {
    getGMDetail(gmId).then(setDetail);
  }, [gmId]);

  useEffect(() => {
    setPositions(null);
    getGMPositions(gmId, positionDomain).then(setPositions);
  }, [gmId, positionDomain]);

  if (!detail) return <p>Loading GM detail...</p>;

  return (
    <div style={{ border: "1px solid #ccc", padding: "1rem", marginTop: "1rem" }}>
      <button onClick={onClose} style={{ float: "right" }}>Close</button>
      <h3>{detail.name}</h3>

      <h4>Tenure</h4>
      <ul>
        {detail.tenures.map((t, i) => (
          <li key={i}>
            {t.team} {t.start_season}–{t.end_season ?? "present"} ({t.role}
            {t.decision_weight < 1 ? `, ${(t.decision_weight * 100).toFixed(0)}% weight` : ""})
            {!t.verified && " — unverified"}
            {t.source_notes && (
              <div style={{ fontSize: "0.8em", color: "#666", marginLeft: "1rem" }}>
                Source: {t.source_notes}
              </div>
            )}
          </li>
        ))}
      </ul>

      <h4>Draft Index</h4>
      {detail.draft_index ? (
        <p>
          {detail.draft_index.total_picks} picks, {(detail.draft_index.hit_rate * 100).toFixed(0)}% hit rate,{" "}
          {detail.draft_index.surplus_per_pick.toFixed(2)} surplus/pick
          {detail.draft_index.is_eligible
            ? ` (percentile ${detail.draft_index.percentile.toFixed(1)}${detail.draft_index.is_specialist ? " — Draft Specialist" : ""})`
            : ` (not enough data to rank: ${detail.draft_index.ineligible_reason})`}
        </p>
      ) : (
        <p>No scoreable draft picks.</p>
      )}

      <h4>Free Agency Index</h4>
      {detail.fa_index ? (
        <p>
          {detail.fa_index.total_signings} signings, {detail.fa_index.total_trades} trades,{" "}
          composite {detail.fa_index.composite_index.toFixed(2)}
          {detail.fa_index.is_eligible
            ? ` (percentile ${detail.fa_index.percentile.toFixed(1)}${detail.fa_index.is_specialist ? " — Free Agency Specialist" : ""})`
            : ` (not enough data to rank: ${detail.fa_index.ineligible_reason})`}
        </p>
      ) : (
        <p>No scoreable signings or trades.</p>
      )}

      <h4>Position Niches</h4>
      <label>
        Domain:{" "}
        <select value={positionDomain} onChange={(e) => setPositionDomain(e.target.value)}>
          <option value="draft">Draft</option>
          <option value="fa">Free Agency</option>
        </select>
      </label>

      {positions && (
        <div style={{ display: "flex", gap: "2rem", marginTop: "0.5rem" }}>
          <div>
            <strong>Best</strong>
            <ol>
              {positions.top5.map((p) => (
                <li key={p.position_group}>
                  {p.position_group}: {p.avg_surplus.toFixed(2)} avg surplus ({p.n})
                </li>
              ))}
            </ol>
          </div>
          <div>
            <strong>Worst</strong>
            <ol>
              {positions.bottom5.map((p) => (
                <li key={p.position_group}>
                  {p.position_group}: {p.avg_surplus.toFixed(2)} avg surplus ({p.n})
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </div>
  );
}
