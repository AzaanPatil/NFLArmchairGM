import { useEffect, useState } from "react";
import { getClassQuality } from "../api.js";

const POSITIONS = ["", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "CB", "S", "K/P"];

export default function DraftClassExplorer() {
  const [position, setPosition] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getClassQuality({ position: position || undefined })
      .then(setRows)
      .finally(() => setLoading(false));
  }, [position]);

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-4">Draft Class Quality</h2>

      <label className="flex items-center gap-2 text-sm text-slate-600 mb-4">
        Position:
        <select value={position} onChange={(e) => setPosition(e.target.value)}>
          {POSITIONS.map((p) => (
            <option key={p} value={p}>{p || "All"}</option>
          ))}
        </select>
      </label>

      {loading ? (
        <p className="text-sm text-slate-400">Loading...</p>
      ) : (
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>Rank</th><th>Year</th><th>Index</th><th>Status</th><th>Top contributors</th>
              </tr>
            </thead>
            <tbody>
              {rows.filter((r) => r.index !== null).slice(0, 20).map((r) => (
                <tr key={r.season}>
                  <td className="font-medium text-slate-700">{r.rank}</td>
                  <td>{r.season}</td>
                  <td>{r.index?.toFixed(1)}</td>
                  <td>
                    <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-xs">
                      {r.status}
                    </span>
                  </td>
                  <td className="text-slate-500">{r.top_players}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
