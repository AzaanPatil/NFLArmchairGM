import { useState } from "react";
import { getPlayerValueReport } from "../api.js";

export default function PlayerValueTool() {
  const [form, setForm] = useState({ name: "Justin Jefferson", position: "WR", age: 27 });
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    const result = await getPlayerValueReport(form);
    if (result.detail) setError(result.detail);
    else setReport(result);
  }

  return (
    <div>
      <h2>Player Value Report</h2>
      <form onSubmit={handleSubmit}>
        <input
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          placeholder="Player name"
        />
        <input
          value={form.position}
          onChange={(e) => setForm({ ...form, position: e.target.value })}
          placeholder="Position"
          style={{ width: 60 }}
        />
        <input
          type="number"
          value={form.age}
          onChange={(e) => setForm({ ...form, age: e.target.value })}
          style={{ width: 60 }}
        />
        <button type="submit">Look up</button>
      </form>

      {error && <p style={{ color: "crimson" }}>{error}</p>}

      {report && (
        <div>
          <p>
            Current AAV: <strong>${report.current_aav}M</strong> | Peak AAV: $
            {report.peak_aav}M (age {report.peak_age})
          </p>
          <p>
            Trade value: ~{report.current_jj_value} JJ pts (~Pick #{report.current_pick_eq})
          </p>
          <ul>
            {report.notes.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
