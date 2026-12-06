import { useEffect, useMemo, useState } from "react";
import { mockDraft } from "../api.js";

/**
 * Mock Draft Simulator (Phase 12.6) — the draft room.
 *
 * Anyone can play, Guests included. Each draft year sits behind an
 * admin-controlled beta switch (server-side in mockdraft/services.py;
 * admins can flip it from the setup screen). AI teams pick from ESPN's
 * board by rank, position tendencies and real team needs, see
 * Draft_IQ/systems/mock_draft.py. Plan: docs/ideas/mock-draft-simulator.md.
 */

const TEAM_NAMES = {
  ARI: "Cardinals", ATL: "Falcons", BAL: "Ravens", BUF: "Bills", CAR: "Panthers", CHI: "Bears",
  CIN: "Bengals", CLE: "Browns", DAL: "Cowboys", DEN: "Broncos", DET: "Lions", GB: "Packers",
  HOU: "Texans", IND: "Colts", JAX: "Jaguars", KC: "Chiefs", LA: "Rams", LAC: "Chargers",
  LV: "Raiders", MIA: "Dolphins", MIN: "Vikings", NE: "Patriots", NO: "Saints", NYG: "Giants",
  NYJ: "Jets", PHI: "Eagles", PIT: "Steelers", SEA: "Seahawks", SF: "49ers", TB: "Buccaneers",
  TEN: "Titans", WAS: "Commanders",
};
const TEAMS = Object.keys(TEAM_NAMES);
const POSITIONS = ["QB", "RB", "WR", "TE", "OL", "DL", "EDGE", "LB", "CB", "S", "K/P"];

const LABEL_STYLE = {
  "Steal": "bg-green-100 text-green-800",
  "Good value": "bg-emerald-50 text-emerald-700",
  "Fair": "bg-slate-100 text-slate-700",
  "Reach": "bg-amber-100 text-amber-800",
  "Big reach": "bg-red-100 text-red-800",
};

function gradeColor(letter) {
  if (letter.startsWith("A")) return "text-green-600";
  if (letter.startsWith("B")) return "text-blue-600";
  if (letter.startsWith("C")) return "text-amber-600";
  return "text-red-600";
}

function shareUrl(id) {
  return `${window.location.origin}/?tab=mockdraft&shared=${id}`;
}

export default function MockDraft({ tier }) {
  const sharedId = new URLSearchParams(window.location.search).get("shared");
  const [draft, setDraft] = useState(null);
  const [error, setError] = useState("");

  if (sharedId) return <SharedDraft id={sharedId} />;

  return (
    <div>
      <div className="flex items-baseline justify-between gap-4 mb-1">
        <h2 className="text-xl font-bold text-slate-900">Mock Draft Simulator</h2>
        {draft && (
          <button className="!bg-white !text-slate-600 border border-slate-300 hover:!bg-slate-100"
                  onClick={() => { setDraft(null); setError(""); }}>
            ← All drafts
          </button>
        )}
      </div>
      <p className="text-sm text-slate-600 mb-4">
        Run the draft for your team. AI teams pick from ESPN's big board based on rank, how each position
        usually goes and their real roster needs. Trade picks, then get graded.
      </p>

      {error && <p className="text-sm text-red-600 mb-3">{error}</p>}

      {draft
        ? <DraftRoom draft={draft} setDraft={setDraft} setError={setError} />
        : <Setup tier={tier} onOpen={setDraft} setError={setError} />}

      <Credits />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Setup: years, team picker, saved drafts
// ---------------------------------------------------------------------------

function Setup({ tier, onOpen, setError }) {
  const [years, setYears] = useState(null);
  const [mine, setMine] = useState([]);
  const [year, setYear] = useState(null);
  const [teams, setTeams] = useState([]);
  const [rounds, setRounds] = useState(1);
  const [chaos, setChaos] = useState(0.25);
  const [busy, setBusy] = useState(false);

  async function load() {
    const [y, m] = await Promise.all([mockDraft.years(), mockDraft.list()]);
    setYears(y.ok ? y.data : []);
    setMine(m.ok ? m.data : []);
    if (y.ok && y.data.length && !year) setYear(y.data[0].year);
  }
  useEffect(() => { load(); }, []);

  const yearInfo = years?.find((y) => y.year === year);

  async function start() {
    setBusy(true);
    setError("");
    const res = await mockDraft.create({ year, teams, rounds, chaos });
    setBusy(false);
    if (res.ok) onOpen(res.data);
    else setError(res.data?.detail || "Couldn't start the draft.");
  }

  async function resume(id) {
    const res = await mockDraft.get(id);
    if (res.ok) onOpen(res.data);
    else setError(res.data?.detail || "Couldn't open that draft.");
  }

  async function remove(id) {
    await mockDraft.remove(id);
    load();
  }

  async function toggleYear(y) {
    const res = await mockDraft.setYearPublic(y.year, !y.is_public);
    if (!res.ok) setError(res.data?.detail || "Couldn't change that year.");
    load();
  }

  if (years === null) return <p className="text-sm text-slate-400">Loading...</p>;

  if (!years.length) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-slate-600">
        <p className="font-medium">The mock draft opens closer to the draft.</p>
        <p className="text-sm mt-1">Check back once the season wraps up and the draft order takes shape.</p>
      </div>
    );
  }

  const toggleTeam = (t) => setTeams((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));

  return (
    <div className="space-y-6">
      <section>
        <h3 className="font-semibold text-slate-800 mb-2">1. Draft year</h3>
        <div className="flex flex-wrap gap-2">
          {years.map((y) => (
            <div key={y.year}
                 className={"rounded-lg border px-3 py-2 cursor-pointer " +
                   (y.year === year ? "border-blue-500 bg-blue-50" : "border-slate-200 hover:border-slate-300")}
                 onClick={() => { setYear(y.year); setRounds(1); }}>
              <div className="font-semibold">
                {y.year} NFL Draft{" "}
                {!y.is_public && <span className="ml-1 rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-xs">beta</span>}
              </div>
              <div className="text-xs text-slate-500">
                {y.prospects} prospects · order {y.order_source === "espn" ? "official (ESPN)" : "projected from standings"}
              </div>
              {tier === "admin" && (
                <button className="mt-1 !px-2 !py-0.5 !text-xs !bg-slate-700"
                        onClick={(e) => { e.stopPropagation(); toggleYear(y); }}>
                  {y.is_public ? "Move back to beta" : "Make public"}
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      <section>
        <h3 className="font-semibold text-slate-800 mb-2">
          2. Your team{teams.length > 1 ? "s" : ""}{" "}
          <span className="text-sm font-normal text-slate-500">(pick one, or several to run them all)</span>
        </h3>
        <div className="grid grid-cols-4 sm:grid-cols-8 gap-1.5">
          {TEAMS.map((t) => (
            <button key={t} onClick={() => toggleTeam(t)} title={TEAM_NAMES[t]}
                    className={"!px-1 !py-1.5 !text-xs " +
                      (teams.includes(t) ? "!bg-blue-600" : "!bg-white !text-slate-700 border border-slate-300 hover:!bg-slate-100")}>
              {t}
            </button>
          ))}
        </div>
      </section>

      <section className="flex flex-wrap items-end gap-6">
        <label className="text-sm text-slate-600">
          <span className="block font-semibold text-slate-800 mb-1">3. Rounds</span>
          <select value={rounds} onChange={(e) => setRounds(Number(e.target.value))}>
            {Array.from({ length: yearInfo?.max_rounds || 1 }, (_, i) => i + 1).map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
          {yearInfo && yearInfo.max_rounds < 7 && (
            <span className="block text-xs text-slate-400 mt-1">More rounds unlock as ESPN's board grows.</span>
          )}
        </label>
        <label className="text-sm text-slate-600">
          <span className="block font-semibold text-slate-800 mb-1">4. Chaos: {Math.round(chaos * 100)}%</span>
          <input type="range" min="0" max="1" step="0.05" value={chaos}
                 onChange={(e) => setChaos(Number(e.target.value))} className="w-48" />
          <span className="flex justify-between text-xs text-slate-400 w-48"><span>Chalk</span><span>Wild</span></span>
        </label>
        <button disabled={!year || !teams.length || busy} onClick={start} className="!px-5 !py-2">
          {busy ? "Starting..." : "Start draft"}
        </button>
      </section>

      {mine.length > 0 && (
        <section>
          <h3 className="font-semibold text-slate-800 mb-2">Your drafts</h3>
          <table>
            <thead><tr><th>Year</th><th>Teams</th><th>Rounds</th><th>Picks made</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {mine.map((d) => (
                <tr key={d.id}>
                  <td>{d.year}</td>
                  <td>{d.user_teams.join(", ")}</td>
                  <td>{d.rounds}</td>
                  <td>{d.picks_made}</td>
                  <td>{d.status === "complete" ? "Complete" : "In progress"}</td>
                  <td className="text-right space-x-2">
                    <button className="!px-2 !py-0.5 !text-xs" onClick={() => resume(d.id)}>
                      {d.status === "complete" ? "View" : "Resume"}
                    </button>
                    <button className="!px-2 !py-0.5 !text-xs !bg-white !text-red-600 border border-red-200 hover:!bg-red-50"
                            onClick={() => remove(d.id)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Draft room
// ---------------------------------------------------------------------------

function DraftRoom({ draft, setDraft, setError }) {
  const [board, setBoard] = useState([]);
  const [needNotes, setNeedNotes] = useState({});
  const [search, setSearch] = useState("");
  const [position, setPosition] = useState("");
  const [busy, setBusy] = useState(false);
  const [showTrade, setShowTrade] = useState(false);

  useEffect(() => {
    mockDraft.board(draft.id).then((r) => r.ok && setBoard(r.data.prospects));
    Promise.all(draft.user_teams.map((t) => mockDraft.needs(t))).then((results) => {
      const notes = {};
      results.forEach((r) => r.ok && Object.entries(r.data.teams).forEach(([team, rows]) => {
        notes[team] = Object.fromEntries(rows.map((n) => [n.position_group, n.notes]));
      }));
      setNeedNotes(notes);
    });
  }, [draft.id]);

  const taken = useMemo(() => new Set(draft.picks.map((p) => p.espn_id)), [draft.picks]);
  const available = board.filter((p) => !taken.has(p.espn_id)
    && (!position || p.position_group === position)
    && (!search || p.name.toLowerCase().includes(search.toLowerCase())));

  async function run(call) {
    setBusy(true);
    setError("");
    const res = await call();
    setBusy(false);
    if (res.ok) setDraft(res.data.state || res.data);
    else setError(res.data?.detail || "Something went wrong.");
    return res;
  }

  const current = draft.current;
  const myTurn = current?.is_user_turn;
  const focusTeam = myTurn ? current.team : draft.user_teams[0];
  const upcoming = draft.slots.filter((s) => draft.user_teams.includes(s.team) && !s.made);

  if (draft.status === "complete") return <Results draft={draft} />;

  return (
    <div className="space-y-4">
      <div className={"rounded-lg px-4 py-3 flex flex-wrap items-center justify-between gap-3 " +
        (myTurn ? "bg-blue-600 text-white" : "bg-slate-800 text-white")}>
        <div>
          <div className="text-xs uppercase tracking-wide opacity-80">
            {draft.year} Draft · Round {current.round}, pick {current.pick_in_round} (#{current.overall})
          </div>
          <div className="text-lg font-bold">
            {TEAM_NAMES[current.team]} {myTurn ? "— you're on the clock" : "are picking"}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button disabled={busy} className="!bg-white !text-slate-800 hover:!bg-slate-100"
                  onClick={() => setShowTrade((s) => !s)}>
            {showTrade ? "Close trade" : "Trade picks"}
          </button>
          <button disabled={busy || !myTurn} className="!bg-white/20 hover:!bg-white/30"
                  onClick={() => run(() => mockDraft.advance(draft.id, { auto_pick: true }))}>
            Auto-pick for me
          </button>
          <button disabled={busy} className="!bg-white/20 hover:!bg-white/30"
                  onClick={() => run(() => mockDraft.advance(draft.id, { to_end: true }))}>
            Sim to end
          </button>
        </div>
      </div>

      {showTrade && (
        <TradePanel draft={draft} onPropose={(body) => run(() => mockDraft.trade(draft.id, body))} />
      )}

      <div className="grid lg:grid-cols-3 gap-4">
        <section className="lg:col-span-2">
          <div className="flex flex-wrap gap-2 mb-2">
            <input placeholder="Search prospects" value={search} onChange={(e) => setSearch(e.target.value)} className="w-48" />
            <div className="flex flex-wrap gap-1">
              {["", ...POSITIONS].map((p) => (
                <button key={p || "all"} onClick={() => setPosition(p)}
                        className={"!px-2 !py-1 !text-xs " +
                          (position === p ? "!bg-slate-800" : "!bg-white !text-slate-600 border border-slate-300 hover:!bg-slate-100")}>
                  {p || "All"}
                </button>
              ))}
            </div>
          </div>
          <div className="max-h-[32rem] overflow-y-auto border border-slate-200 rounded-md">
            <table>
              <thead className="sticky top-0 bg-white">
                <tr><th>Rank</th><th>Prospect</th><th>Pos</th><th>College</th><th></th></tr>
              </thead>
              <tbody>
                {available.map((p) => (
                  <tr key={p.espn_id}>
                    <td className="text-slate-500">{p.overall_rank ?? "—"}</td>
                    <td className="font-medium">
                      {p.espn_url
                        ? <a href={p.espn_url} target="_blank" rel="noreferrer" className="hover:underline">{p.name}</a>
                        : p.name}
                    </td>
                    <td>
                      <span className="text-xs font-semibold">{p.position}</span>
                      {(draft.needs[focusTeam]?.[p.position_group] ?? 0) >= 70 && (
                        <span className="ml-1 rounded bg-blue-100 text-blue-700 px-1 text-[10px]" title="Big need for your team">NEED</span>
                      )}
                    </td>
                    <td className="text-slate-500">{p.college}</td>
                    <td className="text-right">
                      <button disabled={!myTurn || busy} className="!px-2 !py-0.5 !text-xs"
                              onClick={() => run(() => mockDraft.pick(draft.id, p.espn_id))}>
                        Draft
                      </button>
                    </td>
                  </tr>
                ))}
                {!available.length && (
                  <tr><td colSpan={5} className="text-center text-slate-400">No prospects match.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="space-y-4">
          <NeedsPanel team={focusTeam} needs={draft.needs[focusTeam] || {}} notes={needNotes[focusTeam] || {}} />

          <div>
            <h4 className="font-semibold text-slate-800 text-sm mb-1">Your upcoming picks</h4>
            <p className="text-sm text-slate-600">
              {upcoming.length
                ? upcoming.map((s) => `#${s.overall}${draft.user_teams.length > 1 ? ` ${s.team}` : ""}`).join(", ")
                : "None left in this draft."}
            </p>
          </div>

          <div>
            <h4 className="font-semibold text-slate-800 text-sm mb-1">Pick ticker</h4>
            <ol className="text-sm space-y-1 max-h-72 overflow-y-auto">
              {[...draft.picks].reverse().map((p) => (
                <li key={p.overall} className={"flex gap-2 rounded px-1 " + (p.by_user ? "bg-blue-50" : "")}>
                  <span className="w-8 text-slate-400 text-right">{p.overall}.</span>
                  <span className="w-10 font-semibold">{p.team}</span>
                  <span className="flex-1 truncate">{p.name}</span>
                  <span className="text-xs text-slate-500">{p.position_group} · #{p.rank}</span>
                </li>
              ))}
              {!draft.picks.length && <li className="text-slate-400">You're up first.</li>}
            </ol>
          </div>
        </aside>
      </div>
    </div>
  );
}

function NeedsPanel({ team, needs, notes }) {
  const top = Object.entries(needs).sort((a, b) => b[1] - a[1]).slice(0, 6);
  return (
    <div>
      <h4 className="font-semibold text-slate-800 text-sm mb-1">{TEAM_NAMES[team]} biggest needs</h4>
      {!top.length && <p className="text-sm text-slate-400">No needs data.</p>}
      <ul className="space-y-1.5">
        {top.map(([pos, score]) => (
          <li key={pos} title={(notes[pos] || []).join(" ")}>
            <div className="flex justify-between text-xs">
              <span className="font-semibold">{pos}</span>
              <span className="text-slate-500">{Math.round(score)}</span>
            </div>
            <div className="h-1.5 rounded bg-slate-100">
              <div className={"h-1.5 rounded " + (score >= 70 ? "bg-red-500" : score >= 45 ? "bg-amber-400" : "bg-slate-400")}
                   style={{ width: `${Math.min(100, score)}%` }} />
            </div>
            {notes[pos]?.[0] && <div className="text-[11px] text-slate-500 mt-0.5">{notes[pos].slice(0, 2).join(" ")}</div>}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Trades
// ---------------------------------------------------------------------------

function Asset({ label, value, checked, onChange }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={checked} onChange={onChange} />
      <span>{label}</span>
      <span className="text-xs text-slate-400">{Math.round(value)} pts</span>
    </label>
  );
}

function TradePanel({ draft, onPropose }) {
  const [userTeam, setUserTeam] = useState(draft.user_teams[0]);
  // Teams still picking in this draft first (in draft order), then the rest:
  // a team that's done picking can still swap next year's picks.
  const others = Object.keys(draft.future_picks).filter((t) => !draft.user_teams.includes(t));
  const stillPicking = [...new Set(draft.slots.filter((s) => !s.made && others.includes(s.team)).map((s) => s.team))];
  const partners = [...stillPicking, ...others.filter((t) => !stillPicking.includes(t)).sort()];
  const [chosenPartner, setPartner] = useState(partners[0] || "");
  // After a trade the chosen team can lose its last pick; never act for a team the menu isn't showing.
  const partner = partners.includes(chosenPartner) ? chosenPartner : partners[0] || "";
  const [give, setGive] = useState([]);
  const [receive, setReceive] = useState([]);
  // Future picks are chosen by position in the owner's list, since a team can hold two of a round.
  const [giveFuture, setGiveFuture] = useState([]);
  const [receiveFuture, setReceiveFuture] = useState([]);
  const [result, setResult] = useState(null);
  useEffect(() => { setReceive([]); setReceiveFuture([]); }, [partner]);

  const mySlots = draft.slots.filter((s) => s.team === userTeam && !s.made);
  const theirSlots = draft.slots.filter((s) => s.team === partner && !s.made);
  const myFuture = draft.future_picks[userTeam] || [];
  const theirFuture = draft.future_picks[partner] || [];
  const fv = draft.future_pick_values;
  const slotValue = Object.fromEntries(draft.slots.map((s) => [s.overall, s.value]));
  const rounds = (list, idx) => idx.map((i) => list[i]);

  const giving = give.reduce((t, o) => t + slotValue[o], 0) + rounds(myFuture, giveFuture).reduce((t, r) => t + fv[r], 0);
  const getting = receive.reduce((t, o) => t + slotValue[o], 0) + rounds(theirFuture, receiveFuture).reduce((t, r) => t + fv[r], 0);
  const needed = getting * (1 + draft.trade_premium);
  const toggle = (list, set, v) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  async function propose() {
    const res = await onPropose({ user_team: userTeam, partner, give, receive,
                                  give_future: rounds(myFuture, giveFuture),
                                  receive_future: rounds(theirFuture, receiveFuture) });
    setResult(res.ok ? res.data.trade : { accepted: false, reason: res.data?.detail });
    if (res.ok && res.data.trade.accepted) {
      setGive([]); setReceive([]); setGiveFuture([]); setReceiveFuture([]);
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 p-4 bg-slate-50">
      <div className="flex flex-wrap gap-4 mb-3 text-sm">
        {draft.user_teams.length > 1 && (
          <label>Trading as{" "}
            <select value={userTeam} onChange={(e) => { setUserTeam(e.target.value); setGive([]); setGiveFuture([]); }}>
              {draft.user_teams.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
        )}
        <label>Trade with{" "}
          <select value={partner} onChange={(e) => setPartner(e.target.value)}>
            {partners.map((t) => <option key={t} value={t}>{TEAM_NAMES[t]}</option>)}
          </select>
        </label>
      </div>

      <div className="grid sm:grid-cols-2 gap-4">
        <div>
          <h5 className="font-semibold text-sm mb-1">You give</h5>
          {mySlots.map((s) => (
            <Asset key={s.overall} label={`#${s.overall} (round ${s.round})`} value={s.value}
                   checked={give.includes(s.overall)} onChange={() => toggle(give, setGive, s.overall)} />
          ))}
          {myFuture.map((r, i) => (
            <Asset key={`f${i}`} label={`Next year's round ${r}`} value={fv[r]}
                   checked={giveFuture.includes(i)} onChange={() => toggle(giveFuture, setGiveFuture, i)} />
          ))}
        </div>
        <div>
          <h5 className="font-semibold text-sm mb-1">You get</h5>
          {theirSlots.map((s) => (
            <Asset key={s.overall} label={`#${s.overall} (round ${s.round})`} value={s.value}
                   checked={receive.includes(s.overall)} onChange={() => toggle(receive, setReceive, s.overall)} />
          ))}
          {theirFuture.map((r, i) => (
            <Asset key={`f${i}`} label={`Next year's round ${r}`} value={fv[r]}
                   checked={receiveFuture.includes(i)} onChange={() => toggle(receiveFuture, setReceiveFuture, i)} />
          ))}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
        <span>You give <strong>{Math.round(giving)}</strong> pts, get <strong>{Math.round(getting)}</strong> pts.</span>
        {getting > 0 && (
          giving >= needed
            ? <span className="text-green-700">They'll likely accept.</span>
            : <span className="text-amber-700">They want about {Math.ceil(needed - giving)} more pts.</span>
        )}
        <button disabled={(!give.length && !giveFuture.length) || (!receive.length && !receiveFuture.length)}
                onClick={propose}>
          Propose trade
        </button>
      </div>
      {result && (
        <p className={"mt-2 text-sm " + (result.accepted ? "text-green-700" : "text-red-600")}>{result.reason}</p>
      )}
      <p className="mt-2 text-xs text-slate-400">
        Values use the Jimmy Johnson trade chart. A future pick counts as the middle of the next round.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Results + sharing
// ---------------------------------------------------------------------------

function Results({ draft, grades: given, readOnly }) {
  const [grades, setGrades] = useState(given || null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!given) mockDraft.grade(draft.id).then((r) => r.ok && setGrades(r.data));
  }, [draft.id]);

  function copy() {
    navigator.clipboard.writeText(shareUrl(draft.id)).then(() => setCopied(true));
  }

  return (
    <div className="space-y-4">
      {!readOnly && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-800 text-white px-4 py-3">
          <span className="font-semibold">Draft complete!</span>
          <button className="!bg-white !text-slate-800 hover:!bg-slate-100" onClick={copy}>
            {copied ? "Link copied" : "Copy share link"}
          </button>
        </div>
      )}

      {!grades && <p className="text-sm text-slate-400">Grading...</p>}
      {grades && Object.values(grades).map((g) => (
        <div key={g.team} className="rounded-lg border border-slate-200 p-4">
          <div className="flex items-center gap-4 mb-3">
            <div className={"text-5xl font-black " + gradeColor(g.grade)}>{g.grade}</div>
            <div>
              <div className="font-bold text-lg">{TEAM_NAMES[g.team]} draft grade</div>
              <div className="text-xs text-slate-500">
                Pick value {g.pick_score >= 0 ? "+" : ""}{g.pick_score}
                {g.trade_net_jj !== 0 && ` · trades ${g.trade_net_jj > 0 ? "+" : ""}${g.trade_net_jj} JJ pts`}
              </div>
            </div>
          </div>
          <table>
            <thead><tr><th>Pick</th><th>Player</th><th>Pos</th><th>Verdict</th><th>Why</th></tr></thead>
            <tbody>
              {g.picks.map((p) => (
                <tr key={p.overall}>
                  <td>#{p.overall}</td>
                  <td className="font-medium">{p.name}</td>
                  <td>{p.position_group}</td>
                  <td><span className={"rounded px-1.5 py-0.5 text-xs " + (LABEL_STYLE[p.label] || "")}>{p.label}</span></td>
                  <td className="text-slate-500 text-xs">{p.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}

      <details className="text-sm">
        <summary className="cursor-pointer text-slate-600">Full draft ({draft.picks.length} picks)</summary>
        <ol className="mt-2 columns-1 sm:columns-2">
          {draft.picks.map((p) => (
            <li key={p.overall} className={p.by_user ? "font-semibold text-blue-700" : ""}>
              {p.overall}. {p.team} — {p.name} ({p.position_group}, #{p.rank})
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

function SharedDraft({ id }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    mockDraft.shared(id).then((r) => (r.ok ? setData(r.data) : setError(r.data?.detail || "Draft not found.")));
  }, [id]);

  return (
    <div>
      <h2 className="text-xl font-bold text-slate-900 mb-1">Shared mock draft</h2>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!data && !error && <p className="text-sm text-slate-400">Loading...</p>}
      {data && (
        <>
          <p className="text-sm text-slate-600 mb-4">
            {data.year} NFL Draft · {data.user_teams.map((t) => TEAM_NAMES[t]).join(", ")} · {data.rounds} round{data.rounds > 1 ? "s" : ""}
          </p>
          <Results draft={data} grades={data.grades} readOnly />
          <a href="/?tab=mockdraft" className="inline-block mt-4">
            <button>Run your own mock draft</button>
          </a>
        </>
      )}
      <Credits />
    </div>
  );
}

function Credits() {
  return (
    <p className="mt-6 text-xs text-slate-400">
      Prospect rankings: ESPN. Draft order: ESPN once published, otherwise projected from nflverse results and trades.
      Team needs: our model over OverTheCap contract data. Trade values: the Jimmy Johnson chart.
    </p>
  );
}
