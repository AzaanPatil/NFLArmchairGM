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
      <h2>Draft Class Quality</h2>
      <label>
        Position:{" "}
        <select value={position} onChange={(e) => setPosition(e.target.value)}>
          {POSITIONS.map((p) => (
            <option key={p} value={p}>{p || "All"}</option>
          ))}
        </select>
      </label>

      {loading ? (
        <p>Loading...</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Rank</th><th>Year</th><th>Index</th><th>Status</th><th>Top contributors</th>
            </tr>
          </thead>
          <tbody>
            {rows.filter((r) => r.index !== null).slice(0, 20).map((r) => (
              <tr key={r.season}>
                <td>{r.rank}</td>
                <td>{r.season}</td>
                <td>{r.index?.toFixed(1)}</td>
                <td>{r.status}</td>
                <td>{r.top_players}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
