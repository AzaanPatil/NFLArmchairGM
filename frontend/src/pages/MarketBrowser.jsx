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
      <h2 className="text-xl font-bold text-slate-900 mb-4">Contract Market</h2>

      <div className="overflow-x-auto">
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
                className={
                  "cursor-pointer " + (selected === row.position ? "bg-blue-50" : "")
                }
              >
                <td className="font-medium text-slate-700">{row.position}</td>
                <td>{row.contracts}</td>
                <td>${row.median_aav}M</td>
                <td>${row.top5_avg}M</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {detail && (
        <div className="mt-4 bg-slate-50 border border-slate-200 rounded-lg p-4">
          <h3 className="font-semibold text-slate-800 mb-2">{detail.position} — Top Contracts</h3>
          <ul className="divide-y divide-slate-200">
            {detail.top_contracts.map((c) => (
              <li key={c.player_name} className="py-1.5 text-sm text-slate-700">
                <span className="font-medium">{c.player_name}</span>{" "}
                <span className="text-slate-500">({c.team})</span> — ${c.aav}M/yr, {c.tier}, {c.verdict}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
