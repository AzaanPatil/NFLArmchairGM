import { useEffect, useMemo, useState } from "react";
import { fetchMe, pickem, setDisplayName } from "../api.js";
import FanName, { LombardiBadge } from "../components/FanName.jsx";
import { TEAM_NAMES } from "../teams.js";

/**
 * Weekly Pick'em (Phase 13.5). Plan and rules: docs/ideas/pick-em.md.
 *
 * Built phone-first (most picks happen on a phone on Sunday): one column
 * of game cards with big tap targets and number-pad score entry. Wider
 * screens get a two-column grid (md:). Anyone can play; Guests' picks
 * move to their account when they sign in. Each season sits behind its
 * admin beta switch until it's made public.
 */

const fmtPoints = (x) => (Number.isInteger(x) ? String(x) : x.toFixed(1));

function kickoffText(game) {
  const d = new Date(game.kickoff);
  if (game.kickoff_tbd) {
    // ESPN's placeholder is midnight Eastern on game day, so read the date in Eastern time.
    const day = d.toLocaleDateString([], { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric" });
    return `${day} · Time TBD`;
  }
  return d.toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function lockText(ms) {
  if (ms <= 0) return "Locked";
  const m = Math.floor(ms / 60000);
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
  if (d >= 7) return null;
  if (d) return `Locks in ${d}d ${h}h`;
  if (h) return `Locks in ${h}h ${mm}m`;
  return `Locks in ${mm}m`;
}

function useNow(everyMs = 30000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), everyMs);
    return () => clearInterval(t);
  }, [everyMs]);
  return now;
}

export default function Pickem({ isAuthenticated, tier }) {
  const joinCode = new URLSearchParams(window.location.search).get("join");
  const [seasons, setSeasons] = useState(null);
  const [season, setSeason] = useState(null);
  const [view, setView] = useState(joinCode ? "leagues" : "picks");
  const [account, setAccount] = useState(null);
  const [rules, setRules] = useState(null);

  async function loadSeasons() {
    const r = await pickem.seasons();
    const list = r.ok ? r.data : [];
    setSeasons(list);
    setSeason((cur) => cur ?? list[0]?.season ?? null);
  }

  useEffect(() => {
    loadSeasons();
    pickem.rules().then((r) => r.ok && setRules(r.data));
    if (isAuthenticated) fetchMe().then((m) => setAccount(m.user));
  }, [isAuthenticated]);

  if (seasons === null) return <p className="text-sm text-slate-400">Loading...</p>;

  if (!seasons.length) {
    return (
      <div>
        <h2 className="text-xl font-bold text-slate-900 mb-2">Weekly Pick'em</h2>
        <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-slate-600">
          <p className="font-medium">Pick'em is warming up.</p>
          <p className="text-sm mt-1">Check back soon to pick every game and climb the leaderboard.</p>
        </div>
      </div>
    );
  }

  const info = seasons.find((s) => s.season === season) || seasons[0];

  async function toggleSeason() {
    const ask = info.is_public
      ? `Move the ${info.season} Pick'em back to beta? Only admins will see it until you make it public again.`
      : `Make the ${info.season} Pick'em public? Everyone, Guests included, will be able to see it and pick.`;
    if (!window.confirm(ask)) return;
    await pickem.setSeasonPublic(info.season, !info.is_public);
    loadSeasons();
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
        <h2 className="text-xl font-bold text-slate-900">
          Weekly Pick'em
          {!info.is_public && <span className="ml-2 align-middle rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-xs font-medium">beta</span>}
        </h2>
        <div className="flex items-center gap-2">
          {seasons.length > 1 && (
            <select value={info.season} onChange={(e) => setSeason(Number(e.target.value))} aria-label="Season">
              {seasons.map((s) => <option key={s.season} value={s.season}>{s.season} season</option>)}
            </select>
          )}
          {tier === "admin" && (
            <button className="!px-2 !py-1 !text-xs !bg-slate-700" onClick={toggleSeason}>
              {info.is_public ? "Move back to beta" : "Make public"}
            </button>
          )}
        </div>
      </div>
      <p className="text-sm text-slate-600 mb-3">
        Pick every game. 10 points for each winner, up to 10 more for calling the score, 1.5× in the playoffs. Just for fun.
      </p>

      {info.champions.length > 0 && (
        <p className="mb-3 rounded-md bg-slate-100 px-3 py-2 text-sm text-slate-700">
          <LombardiBadge season={info.season} className="mr-1" />
          {info.season} champion{info.champions.length > 1 ? "s" : ""}: <strong>{info.champions.join(", ")}</strong>
        </p>
      )}

      {isAuthenticated && account && !account.display_name && (
        <DisplayNamePrompt account={account} onSaved={setAccount} />
      )}

      <div className="grid grid-cols-3 rounded-lg bg-slate-100 p-1 mb-4" role="tablist">
        {[["picks", "My picks"], ["board", "Leaderboard"], ["leagues", "Leagues"]].map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} onClick={() => setView(key)}
                  className={"!shadow-none !py-2 " + (view === key ? "!bg-white !text-slate-900" : "!bg-transparent !text-slate-500 hover:!text-slate-800")}>
            {label}
          </button>
        ))}
      </div>

      {view === "picks" && <PicksView key={info.season} info={info} isAuthenticated={isAuthenticated} />}
      {view === "board" && (
        <Board key={info.season} info={info}
               load={(p) => pickem.leaderboard({ season: info.season, ...p })} />
      )}
      {view === "leagues" && <LeaguesView info={info} isAuthenticated={isAuthenticated} joinCode={joinCode} />}

      {rules && <RulesBox rules={rules} />}
      <p className="mt-4 text-xs text-slate-400">{rules?.credit || "Scores and schedule: ESPN"}.</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Display name
// ---------------------------------------------------------------------------

function DisplayNamePrompt({ account, onSaved }) {
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  async function save(e) {
    e.preventDefault();
    const r = await setDisplayName(name);
    if (r.ok) onSaved(r.data.user);
    else setError(r.data?.detail || "Couldn't save that name.");
  }

  return (
    <form onSubmit={save} className="mb-4 rounded-lg border border-blue-200 bg-blue-50 p-3">
      <p className="text-sm text-slate-700 mb-2">
        Pick a display name for the leaderboard. Until then you show as <strong>{account.public_name}</strong>.
        Your email is never shown.
      </p>
      <div className="flex gap-2">
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={24} placeholder="e.g. Keep Pounding"
               className="flex-1 min-w-0" aria-label="Display name" />
        <button type="submit" disabled={name.trim().length < 3}>Save</button>
      </div>
      {error && <p className="mt-1 text-sm text-red-600">{error}</p>}
    </form>
  );
}

// ---------------------------------------------------------------------------
// My picks: a week of game cards
// ---------------------------------------------------------------------------

function PicksView({ info, isAuthenticated }) {
  const weeks = info.weeks;
  const startIdx = Math.max(0, weeks.findIndex((w) => info.current_week
    && w.season_type === info.current_week.season_type && w.week === info.current_week.week));
  const [idx, setIdx] = useState(startIdx);
  const [data, setData] = useState(null);
  const [summary, setSummary] = useState(null);
  const now = useNow();
  const wk = weeks[idx];

  async function loadSummary() {
    const [me, board] = await Promise.all([pickem.me(info.season), pickem.leaderboard({ season: info.season, limit: 1 })]);
    if (me.ok) setSummary({ ...me.data, rank: board.ok ? board.data.me?.rank : null, total: board.ok ? board.data.total : 0 });
  }

  useEffect(() => {
    setData(null);
    pickem.week(info.season, wk.season_type, wk.week).then((r) => r.ok && setData(r.data));
  }, [info.season, idx]);
  useEffect(() => { loadSummary(); }, [info.season]);

  const replaceGame = (g) => {
    setData((d) => ({ ...d, games: d.games.map((x) => (x.id === g.id ? g : x)) }));
    loadSummary();
  };

  const picked = data ? data.games.filter((g) => g.my_pick).length : 0;

  return (
    <div>
      <div className="flex items-center justify-between gap-2 mb-3">
        <button aria-label="Previous week" disabled={idx === 0} onClick={() => setIdx(idx - 1)} className="!px-4 !py-2">‹</button>
        <select value={idx} onChange={(e) => setIdx(Number(e.target.value))} aria-label="Week"
                className="flex-1 text-center font-semibold">
          {weeks.map((w, i) => <option key={`${w.season_type}${w.week}`} value={i}>{w.label}</option>)}
        </select>
        <button aria-label="Next week" disabled={idx === weeks.length - 1} onClick={() => setIdx(idx + 1)} className="!px-4 !py-2">›</button>
      </div>

      {summary && <SummaryBar summary={summary} isAuthenticated={isAuthenticated} season={info.season} />}

      {!data && <p className="text-sm text-slate-400">Loading games...</p>}
      {data && (
        <>
          <p className="text-xs text-slate-500 mb-2">{picked} of {data.games.length} games picked</p>
          <div className="grid gap-3 md:grid-cols-2">
            {data.games.map((g) => <GameCard key={g.id} game={g} now={now} onSaved={replaceGame} />)}
          </div>
        </>
      )}
    </div>
  );
}

function SummaryBar({ summary, isAuthenticated, season }) {
  const record = `${summary.wins}-${summary.losses}${summary.pushes ? `-${summary.pushes}` : ""}`;
  const made = summary.wins + summary.losses + summary.pushes + summary.pending;
  return (
    <div className={"mb-3 rounded-lg px-3 py-2 text-sm " + (isAuthenticated ? "bg-slate-800 text-white" : "bg-amber-50 text-amber-900 border border-amber-200")}>
      {isAuthenticated ? (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <span>Your {season}: <strong>{record}</strong> · <strong>{fmtPoints(summary.points)}</strong> pts</span>
          {summary.rank && <span>#{summary.rank} of {summary.total}</span>}
        </div>
      ) : made ? (
        <span>
          Playing as a Guest: <strong>{record}</strong>, {fmtPoints(summary.points)} pts
          {summary.rank ? <>, which would rank <strong>#{summary.rank}</strong></> : null}.{" "}
          <strong>Sign in at the top to keep your spot</strong>. Your picks come with you.
        </span>
      ) : (
        <span>You're playing as a Guest. Make some picks, then sign in to get on the leaderboard.</span>
      )}
    </div>
  );
}

function GameCard({ game, now, onSaved }) {
  const pick = game.my_pick;
  const [home, setHome] = useState(pick?.guess_home ?? "");
  const [away, setAway] = useState(pick?.guess_away ?? "");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const kickoff = new Date(game.kickoff).getTime();
  const locked = game.locked || now >= kickoff;
  const started = game.status === "in_progress" || game.status === "final";
  const guessWinner = home !== "" && away !== "" && Number(home) !== Number(away)
    ? (Number(home) > Number(away) ? game.home_team : game.away_team) : null;

  async function send(team, gh, ga) {
    setBusy(true);
    setError("");
    const r = await pickem.pick(game.id, team, gh === "" ? null : Number(gh), ga === "" ? null : Number(ga));
    setBusy(false);
    if (r.ok) onSaved(r.data);
    else setError(r.data?.detail || "Couldn't save that pick.");
    return r.ok;
  }

  async function choose(team) {
    setNote("");
    if (home !== "" && away !== "" && guessWinner !== team) {
      // The score guess had the other team winning: keep the pick, drop the guess.
      setHome(""); setAway("");
      if (await send(team, "", "")) setNote("Score guess cleared, since it had the other team winning.");
      return;
    }
    send(team, home, away);
  }

  async function saveGuess(e) {
    e.preventDefault();
    setNote("");
    if (home === "" || away === "") return setError("Enter both scores.");
    if (Number(home) === Number(away)) return setError("Your score guess can't be a tie: pick who wins it.");
    // A score guess implies the winner, so it can be the pick on its own.
    send(guessWinner, home, away);
  }

  async function clear() {
    const r = await pickem.clearPick(game.id);
    if (r.ok) {
      setHome(""); setAway(""); setNote("");
      onSaved({ ...game, my_pick: null });
    } else setError(r.data?.detail || "Couldn't clear that pick.");
  }

  let status;
  if (game.status === "final") status = <span className="font-semibold text-slate-700">Final</span>;
  else if (game.status === "in_progress") status = <span className="font-semibold text-red-600">● Live</span>;
  else if (game.status === "postponed" || game.status === "canceled") status = <span className="text-amber-700 capitalize">{game.status}</span>;
  else status = <span>{kickoffText(game)}</span>;
  const lock = !locked ? lockText(kickoff - now) : null;

  return (
    <div className={"rounded-lg border p-3 " + (pick && !locked ? "border-blue-300 bg-blue-50/40" : "border-slate-200")}>
      <div className="flex items-center justify-between gap-2 text-xs text-slate-500 mb-2">
        <span>{status}{game.playoff && <span className="ml-2 rounded bg-purple-100 text-purple-700 px-1.5">1.5× points</span>}</span>
        <span className={lock && lock.includes("m") && !lock.includes("d") ? "text-amber-700 font-medium" : ""}>
          {locked ? (game.status === "scheduled" ? "Locked" : "") : lock}
        </span>
      </div>

      <div className="flex items-stretch gap-2">
        <TeamTile team={game.away_team} side="away" game={game} pick={pick} locked={locked || busy}
                  started={started} onChoose={choose} />
        <span className="self-center text-xs text-slate-400">@</span>
        <TeamTile team={game.home_team} side="home" game={game} pick={pick} locked={locked || busy}
                  started={started} onChoose={choose} />
      </div>

      {!locked ? (
        <form onSubmit={saveGuess} className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-xs text-slate-500">Score (optional):</span>
          <label className="flex items-center gap-1">
            <span className="text-xs font-semibold">{game.away_team}</span>
            <input value={away} onChange={(e) => setAway(e.target.value.replace(/\D/g, "").slice(0, 2))}
                   inputMode="numeric" pattern="[0-9]*" className="w-12 text-center" aria-label={`${game.away_team} score guess`} />
          </label>
          <label className="flex items-center gap-1">
            <span className="text-xs font-semibold">{game.home_team}</span>
            <input value={home} onChange={(e) => setHome(e.target.value.replace(/\D/g, "").slice(0, 2))}
                   inputMode="numeric" pattern="[0-9]*" className="w-12 text-center" aria-label={`${game.home_team} score guess`} />
          </label>
          <button type="submit" disabled={busy || home === "" || away === ""} className="!px-3 !py-1.5">Save</button>
          {pick && <button type="button" onClick={clear} className="!px-2 !py-1.5 !bg-transparent !text-slate-500 !shadow-none hover:!text-red-600">Clear pick</button>}
        </form>
      ) : (
        <PickResult pick={pick} game={game} />
      )}
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  );
}

function TeamTile({ team, side, game, pick, locked, started, onChoose }) {
  const chosen = pick?.team === team;
  const score = side === "home" ? game.home_score : game.away_score;
  const other = side === "home" ? game.away_score : game.home_score;
  const won = game.status === "final" && score > other;
  const body = (
    <span className="flex w-full items-center justify-between gap-2">
      <span className="text-left leading-tight">
        <span className="block font-bold">{team}</span>
        <span className={"block text-xs " + (chosen && !locked ? "text-blue-100" : "text-slate-500")}>{TEAM_NAMES[team]}</span>
      </span>
      {started && <span className={"text-xl tabular-nums " + (won ? "font-bold" : "")}>{score}</span>}
    </span>
  );
  const base = "flex-1 min-h-[52px] rounded-lg px-3 py-2 border transition-colors ";
  if (!locked) {
    return (
      <button type="button" aria-pressed={chosen} onClick={() => onChoose(team)}
              className={base + "!shadow-none " + (chosen ? "!bg-blue-600 !text-white border-blue-600"
                : "!bg-white !text-slate-800 border-slate-300 hover:!bg-slate-50")}>
        {body}
      </button>
    );
  }
  return (
    <div className={base + (chosen ? "border-blue-500 bg-blue-50 text-slate-900" : "border-slate-200 bg-white text-slate-700")}>
      {body}
    </div>
  );
}

function PickResult({ pick, game }) {
  if (!pick) {
    return <p className="mt-2 text-xs text-slate-400">{game.status === "final" ? "No pick made." : "No pick: this game is locked."}</p>;
  }
  const guess = pick.guess_home !== null ? ` (${game.away_team} ${pick.guess_away}–${pick.guess_home} ${game.home_team})` : "";
  let badge = null;
  if (pick.result === "win") {
    badge = <span className="rounded bg-green-100 text-green-800 px-1.5 py-0.5 font-semibold">Win +{fmtPoints(pick.points)}{pick.bonus ? ` (incl. +${fmtPoints(pick.bonus)} score bonus)` : ""}</span>;
  } else if (pick.result === "loss") {
    badge = <span className="rounded bg-red-100 text-red-700 px-1.5 py-0.5 font-semibold">Loss</span>;
  } else if (pick.result === "push") {
    badge = <span className="rounded bg-slate-200 text-slate-700 px-1.5 py-0.5 font-semibold">Tie +{fmtPoints(pick.points)}</span>;
  }
  return (
    <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-600">
      <span>Your pick: <strong>{pick.team}</strong>{guess}</span>
      {badge}
    </p>
  );
}

// ---------------------------------------------------------------------------
// Leaderboards (site-wide and league standings share this)
// ---------------------------------------------------------------------------

function Board({ info, load }) {
  const [scope, setScope] = useState("season");
  const [weekIdx, setWeekIdx] = useState(() => Math.max(0, info.weeks.findIndex((w) => info.current_week
    && w.season_type === info.current_week.season_type && w.week === info.current_week.week)));
  const [data, setData] = useState(null);
  const [extra, setExtra] = useState([]);

  const params = useMemo(() => (scope === "week"
    ? { season_type: info.weeks[weekIdx].season_type, week: info.weeks[weekIdx].week } : {}), [scope, weekIdx, info]);

  useEffect(() => {
    setData(null); setExtra([]);
    load({ ...params, limit: 50 }).then((r) => r.ok && setData(r.data));
  }, [params]);

  async function more() {
    const r = await load({ ...params, limit: 50, offset: data.rows.length + extra.length });
    if (r.ok) setExtra((x) => [...x, ...r.data.rows]);
  }

  const rows = data ? [...data.rows, ...extra] : [];
  const meShown = rows.some((r) => r.is_me);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <div className="inline-flex rounded-md bg-slate-100 p-0.5">
          {[["season", "Season"], ["week", "Week"]].map(([k, label]) => (
            <button key={k} onClick={() => setScope(k)}
                    className={"!shadow-none !px-3 !py-1 " + (scope === k ? "!bg-white !text-slate-900" : "!bg-transparent !text-slate-500")}>
              {label}
            </button>
          ))}
        </div>
        {scope === "week" && (
          <select value={weekIdx} onChange={(e) => setWeekIdx(Number(e.target.value))} aria-label="Leaderboard week">
            {info.weeks.map((w, i) => <option key={`${w.season_type}${w.week}`} value={i}>{w.label}</option>)}
          </select>
        )}
      </div>

      {!data && <p className="text-sm text-slate-400">Loading...</p>}
      {data && !rows.length && <p className="text-sm text-slate-500">No scored picks yet. Check back after kickoff.</p>}
      {data && rows.length > 0 && (
        <ol className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {rows.map((r, i) => <BoardRow key={i} row={r} />)}
        </ol>
      )}
      {data && data.me && !meShown && (
        <div className="mt-2 rounded-lg border border-blue-200">
          <BoardRow row={data.me} />
          {data.me.guest && (
            <p className="px-3 pb-2 text-xs text-slate-600">Where you'd rank. <strong>Sign in to keep your spot</strong>: your picks come with you.</p>
          )}
        </div>
      )}
      {data && rows.length < data.total && (
        <button onClick={more} className="mt-3 w-full !bg-white !text-slate-700 border border-slate-300 hover:!bg-slate-50">
          Show more ({data.total - rows.length} left)
        </button>
      )}
    </div>
  );
}

function BoardRow({ row }) {
  const record = `${row.wins}-${row.losses}${row.pushes ? `-${row.pushes}` : ""}`;
  return (
    <li className={"flex items-center gap-3 px-3 py-2 " + (row.is_me ? "bg-blue-50" : "")}>
      <span className="w-8 text-right font-semibold text-slate-500 tabular-nums">{row.rank}</span>
      <span className="flex-1 min-w-0">
        <FanName name={row.name} badges={row.badges} className="block truncate font-medium text-slate-900" />
        <span className="block text-xs text-slate-500">
          {record}{row.bonus ? ` · +${fmtPoints(row.bonus)} score bonus` : ""}
        </span>
      </span>
      <span className="text-right">
        <span className="block font-bold tabular-nums text-slate-900">{fmtPoints(row.points)}</span>
        <span className="block text-[10px] uppercase text-slate-400">pts</span>
      </span>
    </li>
  );
}

// ---------------------------------------------------------------------------
// Leagues
// ---------------------------------------------------------------------------

function LeaguesView({ info, isAuthenticated, joinCode }) {
  const [lists, setLists] = useState(null);
  const [query, setQuery] = useState("");
  const [openId, setOpenId] = useState(null);
  const [invite, setInvite] = useState(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [error, setError] = useState("");

  async function load(q = query) {
    const r = await pickem.leagues(q);
    if (r.ok) setLists(r.data);
  }

  useEffect(() => { load(""); }, []);
  useEffect(() => {
    if (joinCode) pickem.previewInvite(joinCode).then((r) => setInvite(r.ok ? r.data : { missing: true }));
  }, [joinCode]);

  async function joinWith(c) {
    setError("");
    const r = await pickem.joinByCode(c);
    if (!r.ok) return setError(r.data?.detail || "That invite code didn't work.");
    window.history.replaceState(null, "", "?tab=pickem");
    setInvite(null);
    setOpenId(r.data.id);
    load();
  }

  async function create(e) {
    e.preventDefault();
    setError("");
    const r = await pickem.createLeague(name, isPublic);
    if (!r.ok) return setError(r.data?.detail || "Couldn't create that league.");
    setName("");
    setOpenId(r.data.id);
    load();
  }

  async function joinPublic(id) {
    const r = await pickem.leagueAction(id, "join");
    if (!r.ok) return setError(r.data?.detail || "Couldn't join that league.");
    setOpenId(id);
    load();
  }

  if (openId) {
    return <LeagueDetail id={openId} info={info} isAuthenticated={isAuthenticated}
                         onBack={() => { setOpenId(null); load(); }} />;
  }

  return (
    <div className="space-y-5">
      {invite && (
        <div className="rounded-lg border border-blue-300 bg-blue-50 p-3">
          {invite.missing ? (
            <p className="text-sm text-slate-700">That invite link isn't valid anymore. Ask for a new one.</p>
          ) : invite.is_member ? (
            <p className="text-sm">You're already in <strong>{invite.name}</strong>.{" "}
              <button className="!px-2 !py-1 !text-xs" onClick={() => setOpenId(invite.id)}>Open it</button></p>
          ) : (
            <>
              <p className="text-sm text-slate-700">
                You're invited to <strong>{invite.name}</strong> ({invite.member_count} member{invite.member_count === 1 ? "" : "s"}, run by {invite.owner}).
              </p>
              {isAuthenticated
                ? <button className="mt-2 w-full sm:w-auto" onClick={() => joinWith(joinCode)}>Join {invite.name}</button>
                : <p className="mt-1 text-sm font-semibold text-slate-800">Sign in at the top to join.</p>}
            </>
          )}
        </div>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {isAuthenticated ? (
        <>
          <section>
            <h3 className="font-semibold text-slate-800 mb-2">Your leagues</h3>
            {!lists && <p className="text-sm text-slate-400">Loading...</p>}
            {lists && !lists.mine.length && <p className="text-sm text-slate-500">You're not in any leagues yet. Start one for your friends, or join one below.</p>}
            <ul className="space-y-2">
              {lists?.mine.map((lg) => <LeagueRow key={lg.id} league={lg} onOpen={() => setOpenId(lg.id)} />)}
            </ul>
          </section>

          <section className="grid gap-4 md:grid-cols-2">
            <form onSubmit={create} className="rounded-lg border border-slate-200 p-3">
              <h4 className="font-semibold text-slate-800 text-sm mb-2">Start a league</h4>
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40}
                     placeholder="League name" className="w-full mb-2" aria-label="League name" />
              <label className="flex items-center gap-2 text-sm text-slate-600 mb-2">
                <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} />
                Public: anyone can find and join it
              </label>
              <button type="submit" disabled={name.trim().length < 3} className="w-full">Create league</button>
            </form>
            <form onSubmit={(e) => { e.preventDefault(); joinWith(code); }} className="rounded-lg border border-slate-200 p-3">
              <h4 className="font-semibold text-slate-800 text-sm mb-2">Join with an invite code</h4>
              <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} maxLength={12}
                     placeholder="e.g. K7PX2QMR" className="w-full mb-2 tracking-widest placeholder:tracking-normal" aria-label="Invite code"
                     autoCapitalize="characters" autoCorrect="off" />
              <button type="submit" disabled={code.trim().length < 8} className="w-full">Join league</button>
            </form>
          </section>
        </>
      ) : (
        <p className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-sm text-slate-600">
          Sign in to start a league with your friends or join one. You can browse public leagues below.
        </p>
      )}

      <section>
        <h3 className="font-semibold text-slate-800 mb-2">Public leagues</h3>
        <form onSubmit={(e) => { e.preventDefault(); load(query); }} className="flex gap-2 mb-2">
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search leagues"
                 className="flex-1 min-w-0" aria-label="Search public leagues" />
          <button type="submit">Search</button>
        </form>
        {lists && !lists.public.length && <p className="text-sm text-slate-500">No public leagues yet.</p>}
        <ul className="space-y-2">
          {lists?.public.map((lg) => (
            <LeagueRow key={lg.id} league={lg} onOpen={() => setOpenId(lg.id)}
                       action={isAuthenticated && !lg.is_member
                         ? <button className="!px-3 !py-1.5" onClick={(e) => { e.stopPropagation(); joinPublic(lg.id); }}>Join</button>
                         : null} />
          ))}
        </ul>
      </section>
    </div>
  );
}

function LeagueRow({ league, onOpen, action }) {
  return (
    <li className="flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2 cursor-pointer hover:bg-slate-50"
        onClick={onOpen}>
      <span className="flex-1 min-w-0">
        <span className="block truncate font-medium text-slate-900">{league.name}</span>
        <span className="block text-xs text-slate-500">
          {league.member_count} member{league.member_count === 1 ? "" : "s"} · {league.is_public ? "public" : "private"}
          {league.is_owner ? " · you run it" : ""}
        </span>
      </span>
      {action}
      <span className="text-slate-400" aria-hidden="true">›</span>
    </li>
  );
}

function LeagueDetail({ id, info, isAuthenticated, onBack }) {
  const [league, setLeague] = useState(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [rename, setRename] = useState("");

  async function load() {
    const r = await pickem.league(id);
    if (r.ok) { setLeague(r.data); setRename(r.data.name); } else setError(r.data?.detail || "League not found.");
  }
  useEffect(() => { load(); }, [id]);

  async function act(action, body) {
    setError("");
    const r = await pickem.leagueAction(id, action, body);
    if (!r.ok) return setError(r.data?.detail || "That didn't work.");
    if (action === "leave") return onBack();
    setLeague(r.data);
  }

  async function save(body) {
    const r = await pickem.updateLeague(id, body);
    if (r.ok) setLeague(r.data); else setError(r.data?.detail || "Couldn't save.");
  }

  async function remove() {
    if (!window.confirm(`Delete ${league.name} for everyone? This can't be undone.`)) return;
    const r = await pickem.deleteLeague(id);
    if (r.ok) onBack(); else setError(r.data?.detail || "Couldn't delete.");
  }

  const link = league?.invite_code ? `${window.location.origin}/?tab=pickem&join=${league.invite_code}` : "";

  async function share() {
    if (navigator.share) {
      try { await navigator.share({ title: `Join ${league.name} on NFLArmchairGM Pick'em`, url: link }); return; } catch { /* closed */ }
    }
    await navigator.clipboard.writeText(link);
    setCopied(true);
  }

  return (
    <div className="space-y-4">
      <button onClick={onBack} className="!bg-white !text-slate-600 border border-slate-300 hover:!bg-slate-100">← Leagues</button>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {league && (
        <>
          <div>
            <h3 className="text-lg font-bold text-slate-900">{league.name}</h3>
            <p className="text-xs text-slate-500">
              {league.member_count} member{league.member_count === 1 ? "" : "s"} · {league.is_public ? "public" : "private"} · run by {league.owner}
            </p>
          </div>

          {league.is_member && league.invite_code && (
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
              <p className="text-sm text-slate-700 mb-2">
                Invite friends with code <strong className="tracking-widest">{league.invite_code}</strong> or the link.
              </p>
              <button onClick={share} className="w-full sm:w-auto">{copied ? "Link copied" : "Share invite link"}</button>
            </div>
          )}
          {!league.is_member && isAuthenticated && league.is_public && (
            <button onClick={() => act("join")} className="w-full sm:w-auto">Join this league</button>
          )}

          <Board info={info} load={(p) => pickem.standings(id, { season: info.season, ...p })} />

          {league.members && (
            <details className="rounded-lg border border-slate-200 p-3">
              <summary className="cursor-pointer text-sm font-semibold text-slate-800">Members ({league.members.length})</summary>
              <ul className="mt-2 divide-y divide-slate-100">
                {league.members.map((m) => (
                  <li key={m.id} className="flex items-center justify-between py-1.5 text-sm">
                    <span>{m.name}{m.is_owner && <span className="ml-1 text-xs text-slate-500">(owner)</span>}</span>
                    {league.is_owner && !m.is_owner && (
                      <button className="!px-2 !py-0.5 !text-xs !bg-white !text-red-600 border border-red-200 hover:!bg-red-50"
                              onClick={() => window.confirm(`Remove ${m.name}?`) && act("remove", { member: m.id })}>
                        Remove
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          )}

          {league.is_owner ? (
            <details className="rounded-lg border border-slate-200 p-3">
              <summary className="cursor-pointer text-sm font-semibold text-slate-800">League settings</summary>
              <div className="mt-2 space-y-3 text-sm">
                <form onSubmit={(e) => { e.preventDefault(); save({ name: rename }); }} className="flex gap-2">
                  <input value={rename} onChange={(e) => setRename(e.target.value)} maxLength={40} className="flex-1 min-w-0" aria-label="League name" />
                  <button type="submit">Rename</button>
                </form>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={league.is_public} onChange={(e) => save({ is_public: e.target.checked })} />
                  Public: anyone can find and join it
                </label>
                <div className="flex flex-wrap gap-2">
                  <button className="!bg-slate-700" onClick={() => act("new-code")}>New invite code</button>
                  <button className="!bg-red-600 hover:!bg-red-700" onClick={remove}>Delete league</button>
                </div>
                <p className="text-xs text-slate-500">A new code stops the old invite link from working.</p>
              </div>
            </details>
          ) : league.is_member && (
            <button className="!bg-white !text-slate-600 border border-slate-300 hover:!bg-slate-100"
                    onClick={() => window.confirm(`Leave ${league.name}?`) && act("leave")}>
              Leave league
            </button>
          )}
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Rules
// ---------------------------------------------------------------------------

function RulesBox({ rules }) {
  return (
    <details className="mt-6 rounded-lg border border-slate-200 p-3 text-sm text-slate-700">
      <summary className="cursor-pointer font-semibold text-slate-800">How scoring works</summary>
      <ul className="mt-2 list-disc pl-5 space-y-1">
        <li><strong>{rules.winner_points} points</strong> for each correct winner.</li>
        <li>
          <strong>Score bonus</strong> (optional guess, only if your winner is right), by how far off you are
          in total across both teams:{" "}
          {rules.score_bonus_tiers.map((t, i) => (
            <span key={i}>{i ? ", " : ""}{t.max_combined_miss === 0 ? "exact" : `within ${t.max_combined_miss}`} +{t.bonus}</span>
          ))}. Further off is +0, so a guess never costs you points.
        </li>
        <li><strong>Ties</strong> count as a push and give everyone who picked the game {rules.tie_points} points.</li>
        <li><strong>Playoffs</strong> are worth {rules.playoff_multiplier}× points through the Super Bowl.</li>
        <li>Picks lock at each game's kickoff. Most points after the Super Bowl wins the season and the trophy badge.</li>
      </ul>
    </details>
  );
}
