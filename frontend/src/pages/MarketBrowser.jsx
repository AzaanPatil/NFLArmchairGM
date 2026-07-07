import { useEffect, useState } from "react";
import { getMarketBenchmarks, getMarketPosition } from "../api.js";

export default function MarketBrowser() {
  const [summary, setSummary] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);

  useEffect(() => {
    getMarketBenchmarks().then(setSummary);
  }, []);

  useEffect(() => {
    if (!selected) return;
    getMarketPosition(selected).then(setDetail);
  }, [selected]);

  return (
    <div>
      <h2>Contract Market</h2>
      <table>
        <thead>
          <tr>
            <th>Pos</th><th>Contracts</th><th>Median AAV</th><th>Top 5 Avg</th>
          </tr>
        </thead>
        <tbody>
          {summary.map((row) => (
            <tr
              key={row.position}
              onClick={() => setSelected(row.position)}
              style={{ cursor: "pointer", fontWeight: selected === row.position ? "bold" : "normal" }}
            >
              <td>{row.position}</td>
              <td>{row.contracts}</td>
              <td>${row.median_aav}M</td>
              <td>${row.top5_avg}M</td>
            </tr>
          ))}
        </tbody>
      </table>

      {detail && (
        <div>
          <h3>{detail.position} — Top Contracts</h3>
          <ul>
            {detail.top_contracts.map((c) => (
              <li key={c.player_name}>
                {c.player_name} ({c.team}) — ${c.aav}M/yr, {c.tier}, {c.verdict}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
