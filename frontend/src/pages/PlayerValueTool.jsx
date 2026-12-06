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
      <h2 className="text-xl font-bold text-slate-900 mb-4">Player Value Report</h2>

      <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-2 mb-4">
        <input
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          placeholder="Player name"
          className="w-48"
        />
        <input
          value={form.position}
          onChange={(e) => setForm({ ...form, position: e.target.value })}
          placeholder="Position"
          className="w-20"
        />
        <input
          type="number"
          value={form.age}
          onChange={(e) => setForm({ ...form, age: e.target.value })}
          className="w-20"
        />
        <button type="submit">Look up</button>
      </form>

      {error && <p className="text-sm text-red-600 mb-3">{error}</p>}

      {report && (
        <div className="bg-slate-50 border border-slate-200 rounded-lg p-4">
          <p className="text-sm text-slate-700">
            Current AAV: <strong className="text-slate-900">${report.current_aav}M</strong> · Peak AAV:{" "}
            <strong className="text-slate-900">${report.peak_aav}M</strong> (age {report.peak_age})
          </p>
          <p className="text-sm text-slate-700 mt-1">
            Trade value: ~{report.current_jj_value} JJ pts (~Pick #{report.current_pick_eq})
          </p>
          <ul className="mt-3 space-y-1 text-sm text-slate-600 list-disc list-inside">
            {report.notes.map((n, i) => <li key={i}>{n}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
