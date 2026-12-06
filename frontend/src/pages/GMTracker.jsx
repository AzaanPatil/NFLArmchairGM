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
      <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2 mb-1">
        GM Tracker
        <span className="text-xs font-semibold uppercase tracking-wide bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full">
          Beta — Admin only
        </span>
      </h2>
      <p className="text-sm text-slate-600 mb-2">
        Draft value and free agency value indices per GM, with
        "[Department] Specialist" tags for the top decile and each
        GM's best/worst positions.
      </p>
      <p className="text-xs text-slate-400 border-l-2 border-slate-200 pl-2 mb-4">
        Sources: GM tenure history researched from Wikipedia, Pro-Football-Reference,
        and contemporaneous NFL reporting — see the source note on each tenure entry
        below. Draft, contract, and trade data via{" "}
        <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer" className="text-blue-500 hover:underline">
          nflverse
        </a>{" "}
        (courtesy Lee Sharpe and the nflverse open-data project).
      </p>

      <div className="flex flex-wrap items-center gap-4 mb-4">
        <label className="flex items-center gap-2 text-sm text-slate-600">
          Index:
          <select value={index} onChange={(e) => setIndex(e.target.value)}>
            <option value="draft">Draft</option>
            <option value="fa">Free Agency</option>
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={specialistsOnly}
            onChange={(e) => setSpecialistsOnly(e.target.checked)}
            className="rounded border-slate-300"
          />
          Specialists only
        </label>
      </div>

      {loading ? (
        <p className="text-sm text-slate-400">Loading...</p>
      ) : (
        <div className="overflow-x-auto">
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
                  className="cursor-pointer"
                >
                  <td className="text-slate-400">{i + 1}</td>
                  <td className="font-medium text-slate-800">{r.name}</td>
                  <td>{r.percentile?.toFixed(1)}</td>
                  <td>
                    {r.is_specialist && (
                      <span className="rounded-full bg-blue-100 text-blue-700 px-2 py-0.5 text-xs font-medium">
                        {index === "draft" ? "Draft Specialist" : "Free Agency Specialist"}
                      </span>
                    )}
                  </td>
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
        </div>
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

  if (!detail) return <p className="text-sm text-slate-400 mt-4">Loading GM detail...</p>;

  return (
    <div className="relative bg-slate-50 border border-slate-200 rounded-lg p-4 mt-4">
      <button onClick={onClose} className="absolute top-3 right-3 bg-slate-600 hover:bg-slate-700">
        Close
      </button>
      <h3 className="text-lg font-semibold text-slate-900 mb-3">{detail.name}</h3>

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Tenure</h4>
      <ul className="divide-y divide-slate-200 mb-4">
        {detail.tenures.map((t, i) => (
          <li key={i} className="py-1.5 text-sm text-slate-700">
            {t.team} {t.start_season}–{t.end_season ?? "present"} ({t.role}
            {t.decision_weight < 1 ? `, ${(t.decision_weight * 100).toFixed(0)}% weight` : ""})
            {!t.verified && <span className="text-amber-600"> — unverified</span>}
            {t.source_notes && (
              <div className="text-xs text-slate-400 ml-4 mt-0.5">Source: {t.source_notes}</div>
            )}
          </li>
        ))}
      </ul>

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Draft Index</h4>
      {detail.draft_index ? (
        <p className="text-sm text-slate-700 mb-4">
          {detail.draft_index.total_picks} picks, {(detail.draft_index.hit_rate * 100).toFixed(0)}% hit rate,{" "}
          {detail.draft_index.surplus_per_pick.toFixed(2)} surplus/pick
          {detail.draft_index.is_eligible
            ? ` (percentile ${detail.draft_index.percentile.toFixed(1)}${detail.draft_index.is_specialist ? " — Draft Specialist" : ""})`
            : ` (not enough data to rank: ${detail.draft_index.ineligible_reason})`}
        </p>
      ) : (
        <p className="text-sm text-slate-400 mb-4">No scoreable draft picks.</p>
      )}

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Free Agency Index</h4>
      {detail.fa_index ? (
        <p className="text-sm text-slate-700 mb-4">
          {detail.fa_index.total_signings} signings, {detail.fa_index.total_trades} trades,{" "}
          composite {detail.fa_index.composite_index.toFixed(2)}
          {detail.fa_index.is_eligible
            ? ` (percentile ${detail.fa_index.percentile.toFixed(1)}${detail.fa_index.is_specialist ? " — Free Agency Specialist" : ""})`
            : ` (not enough data to rank: ${detail.fa_index.ineligible_reason})`}
        </p>
      ) : (
        <p className="text-sm text-slate-400 mb-4">No scoreable signings or trades.</p>
      )}

      <h4 className="font-semibold text-slate-800 text-sm uppercase tracking-wide mb-1.5">Position Niches</h4>
      <label className="flex items-center gap-2 text-sm text-slate-600">
        Domain:
        <select value={positionDomain} onChange={(e) => setPositionDomain(e.target.value)}>
          <option value="draft">Draft</option>
          <option value="fa">Free Agency</option>
        </select>
      </label>

      {positions && (
        <div className="flex flex-wrap gap-8 mt-3">
          <div>
            <strong className="text-sm text-slate-800">Best</strong>
            <ol className="mt-1 text-sm text-slate-700 list-decimal list-inside space-y-0.5">
              {positions.top5.map((p) => (
                <li key={p.position_group}>
                  {p.position_group}: {p.avg_surplus.toFixed(2)} avg surplus ({p.n})
                </li>
              ))}
            </ol>
          </div>
          <div>
            <strong className="text-sm text-slate-800">Worst</strong>
            <ol className="mt-1 text-sm text-slate-700 list-decimal list-inside space-y-0.5">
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
