/**
 * Thin fetch wrapper for the Django API. Session auth means every call
 * needs credentials: "include" so the sessionid/csrftoken cookies ride
 * along — without this every request looks like a fresh Guest.
 */

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

export async function apiGet(path) {
  const res = await fetch(path, { credentials: "include" });
  return res.json();
}

export async function apiPost(path, body) {
  const res = await fetch(path, {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCookie("csrftoken") || "",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

/**
 * Like apiGet/apiPost, but for any method and without hiding failures:
 * resolves to { ok, status, data } so callers can show the server's
 * "detail" message (Phase 12.6 mock draft: 400 rule errors, 403 beta, 404).
 */
export async function apiRequest(method, path, body) {
  const res = await fetch(path, {
    method,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCookie("csrftoken") || "",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  return { ok: res.ok, status: res.status, data };
}

export function fetchMe() {
  return apiGet("/api/accounts/me/");
}

export function logout() {
  return apiPost("/api/accounts/logout/");
}

// Classic allauth redirect flow (see webapp/urls.py) — full page
// navigation, not a fetch call, since it's a real OAuth handshake.
// ?next= brings you back to the tab you were on (e.g. a Pick'em invite link).
export function loginUrl(provider) {
  const here = window.location.pathname + window.location.search;
  return `/accounts/${provider}/login/?next=${encodeURIComponent(here)}`;
}

// --- Phase 2: Guest read-only content -----------------------------------

export function getClassQuality({ position, start, end } = {}) {
  const q = new URLSearchParams();
  if (position) q.set("position", position);
  if (start) q.set("start", start);
  if (end) q.set("end", end);
  return apiGet(`/api/draft/class-quality/?${q}`);
}

export function getClassQualityDetail(year, position) {
  const q = position ? `?position=${position}` : "";
  return apiGet(`/api/draft/class-quality/${year}/${q}`);
}

export function getPickValue(pick) {
  return apiGet(`/api/draft/pick-value/${pick}/`);
}

export function getMarketBenchmarks() {
  return apiGet("/api/market/benchmark/");
}

export function getMarketPosition(position, n = 15) {
  return apiGet(`/api/market/benchmark/${position}/?n=${n}`);
}

export function getContracts({ position, team, playerName } = {}) {
  const q = new URLSearchParams();
  if (position) q.set("position", position);
  if (team) q.set("team", team);
  if (playerName) q.set("player_name", playerName);
  return apiGet(`/api/contracts/?${q}`);
}

export function getPlayerValueReport({ name, position, age, gamesPct, tier }) {
  const q = new URLSearchParams({ name, position, age });
  if (gamesPct) q.set("games_pct", gamesPct);
  if (tier) q.set("tier", tier);
  return apiGet(`/api/players/value-report/?${q}`);
}

export function evaluateTrade(sideA, sideB) {
  return apiPost("/api/trade/evaluate/", { side_a: sideA, side_b: sideB });
}

// --- Phase 4/5: Armchair GM (User tier — requires login) -----------------

export function getTeams() {
  return apiGet("/api/teams/");
}

export function listBuilds() {
  return apiGet("/api/rosters/builds/");
}

export function createBuild(teamId, leagueYear, label) {
  return apiPost("/api/rosters/builds/", { team: teamId, league_year: leagueYear, label });
}

export function getBuild(buildId) {
  return apiGet(`/api/rosters/builds/${buildId}/`);
}

export function signPlayer(buildId, playerName, position, age, aav, years, guaranteedYears = 0) {
  return apiPost(`/api/rosters/builds/${buildId}/sign/`, {
    player_name: playerName, position, age, aav, years, guaranteed_years: guaranteedYears,
  });
}

export function releasePlayer(buildId, playerName, postJune1 = false) {
  return apiPost(`/api/rosters/builds/${buildId}/release/`, { player_name: playerName, post_june_1: postJune1 });
}

export function restructurePlayer(buildId, playerName, amount) {
  return apiPost(`/api/rosters/builds/${buildId}/restructure/`, { player_name: playerName, amount });
}

export function tradeInBuild(buildId, givePlayers, givePickIds, receivePlayers, receivePickRounds) {
  return apiPost(`/api/rosters/builds/${buildId}/trade/`, {
    give_players: givePlayers, give_pick_ids: givePickIds,
    receive_players: receivePlayers, receive_pick_rounds: receivePickRounds,
  });
}

export function getWeaknesses(buildId, topN = 5) {
  return apiGet(`/api/rosters/builds/${buildId}/weaknesses/?top_n=${topN}`);
}

export function getDepthChart(buildId) {
  return apiGet(`/api/rosters/builds/${buildId}/depth-chart/`);
}

// --- Phase 6: Forum (Guest reads, User posts/comments/votes) -------------

export function listPosts(sort = "recent", team) {
  const q = new URLSearchParams({ sort });
  if (team) q.set("team", team);
  return apiGet(`/api/forum/posts/?${q}`);
}

export function getPost(postId) {
  return apiGet(`/api/forum/posts/${postId}/`);
}

export function publishBuild(buildId, title) {
  return apiPost("/api/forum/posts/", { build_id: buildId, title });
}

export function addComment(postId, body) {
  return apiPost(`/api/forum/posts/${postId}/comment/`, { body });
}

export function votePost(postId, value) {
  return apiPost(`/api/forum/posts/${postId}/vote/`, { value });
}

// --- Phase 7: Admin tier (sitecontrol) ------------------------------------

export function getAnnouncements() {
  return apiGet("/api/sitecontrol/announcements/");
}

export function postAnnouncement(title, body) {
  return apiPost("/api/sitecontrol/announcements/", { title, body });
}

export function getDashboard(days = 7) {
  return apiGet(`/api/sitecontrol/dashboard/?days=${days}`);
}

export function getAuditLog() {
  return apiGet("/api/sitecontrol/audit-log/");
}

export function hidePost(postId) {
  return apiPost("/api/sitecontrol/moderation/hide-post/", { post_id: postId });
}

export function unhidePost(postId) {
  return apiPost("/api/sitecontrol/moderation/unhide-post/", { post_id: postId });
}

export function banUser(userId) {
  return apiPost("/api/sitecontrol/moderation/ban-user/", { user_id: userId });
}

// --- Phase 9: GM Tracker (beta — admin-only, IsAdminUser server-side) ---

export function getGMLeaderboard({ index = "draft", specialistsOnly = false, limit } = {}) {
  const q = new URLSearchParams({ index });
  if (specialistsOnly) q.set("specialists_only", "true");
  if (limit) q.set("limit", limit);
  return apiGet(`/api/gm/leaderboard/?${q}`);
}

export function getGMDetail(gmId) {
  return apiGet(`/api/gm/${gmId}/`);
}

export function getGMPositions(gmId, domain = "draft") {
  return apiGet(`/api/gm/${gmId}/positions/?domain=${domain}`);
}

// --- Phase 10: Coach Tracker (beta — admin-only, IsAdminUser server-side) --

export function getCoachTreeLeaderboard({ eliteOnly = false, limit } = {}) {
  const q = new URLSearchParams();
  if (eliteOnly) q.set("elite_only", "true");
  if (limit) q.set("limit", limit);
  return apiGet(`/api/coach/tree-leaderboard/?${q}`);
}

export function getCoachDetail(coachId) {
  return apiGet(`/api/coach/${coachId}/`);
}

export function getCoachTreeDetail(coachId) {
  return apiGet(`/api/coach/${coachId}/tree/`);
}

// --- Phase 11: Fantasy rankings/projections (Guest tier) ------------------

export function getFantasyScoringFormats() {
  return apiGet("/api/fantasy/scoring-formats/");
}

export function getFantasyRankings({ season, scoring = "ppr", position } = {}) {
  const q = new URLSearchParams({ scoring });
  if (season) q.set("season", season);
  if (position) q.set("position", position);
  return apiGet(`/api/fantasy/rankings/?${q}`);
}

export function getFantasyProjections({ scoring = "ppr", position } = {}) {
  const q = new URLSearchParams({ scoring });
  if (position) q.set("position", position);
  return apiGet(`/api/fantasy/projections/?${q}`);
}

// Phase 13.3: the name other fans see (leaderboards, forum).
export function setDisplayName(name) {
  return apiRequest("PATCH", "/api/accounts/me/", { display_name: name });
}

// --- Phase 13: Weekly Pick'em (Guest tier; seasons gated by the beta switch) ---

const PK = "/api/pickem";
const qs = (params) => {
  const q = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && q.set(k, v));
  const s = q.toString();
  return s ? `?${s}` : "";
};
export const pickem = {
  rules: () => apiRequest("GET", `${PK}/rules/`),
  seasons: () => apiRequest("GET", `${PK}/seasons/`),
  setSeasonPublic: (year, isPublic) => apiRequest("PATCH", `${PK}/seasons/${year}/`, { is_public: isPublic }),
  week: (season, seasonType, week) => apiRequest("GET", `${PK}/week/${qs({ season, season_type: seasonType, week })}`),
  pick: (game, team, guessHome, guessAway) =>
    apiRequest("POST", `${PK}/picks/`, { game, team, guess_home: guessHome, guess_away: guessAway }),
  clearPick: (game) => apiRequest("DELETE", `${PK}/picks/${game}/`),
  me: (season) => apiRequest("GET", `${PK}/me/${qs({ season })}`),
  leaderboard: (p) => apiRequest("GET", `${PK}/leaderboard/${qs(p)}`),
  leagues: (q) => apiRequest("GET", `${PK}/leagues/${qs({ q })}`),
  createLeague: (name, isPublic) => apiRequest("POST", `${PK}/leagues/`, { name, is_public: isPublic }),
  league: (id) => apiRequest("GET", `${PK}/leagues/${id}/`),
  updateLeague: (id, body) => apiRequest("PATCH", `${PK}/leagues/${id}/`, body),
  deleteLeague: (id) => apiRequest("DELETE", `${PK}/leagues/${id}/`),
  previewInvite: (code) => apiRequest("GET", `${PK}/leagues/invite/${qs({ code })}`),
  joinByCode: (code) => apiRequest("POST", `${PK}/leagues/invite/`, { code }),
  leagueAction: (id, action, body) => apiRequest("POST", `${PK}/leagues/${id}/${action}/`, body),
  standings: (id, p) => apiRequest("GET", `${PK}/leagues/${id}/standings/${qs(p)}`),
};

// --- Phase 12: Mock Draft Simulator (Guest tier; years gated by the beta switch) ---

const MD = "/api/mockdraft";
export const mockDraft = {
  years: () => apiRequest("GET", `${MD}/years/`),
  setYearPublic: (year, isPublic) => apiRequest("PATCH", `${MD}/years/${year}/`, { is_public: isPublic }),
  needs: (team) => apiRequest("GET", `${MD}/needs/${team ? `?team=${team}` : ""}`),
  list: () => apiRequest("GET", `${MD}/drafts/`),
  create: (body) => apiRequest("POST", `${MD}/drafts/`, body),
  get: (id) => apiRequest("GET", `${MD}/drafts/${id}/`),
  remove: (id) => apiRequest("DELETE", `${MD}/drafts/${id}/`),
  board: (id) => apiRequest("GET", `${MD}/drafts/${id}/board/`),
  pick: (id, espnId) => apiRequest("POST", `${MD}/drafts/${id}/pick/`, { espn_id: espnId }),
  advance: (id, opts) => apiRequest("POST", `${MD}/drafts/${id}/advance/`, opts || {}),
  trade: (id, body) => apiRequest("POST", `${MD}/drafts/${id}/trade/`, body),
  grade: (id) => apiRequest("GET", `${MD}/drafts/${id}/grade/`),
  shared: (id) => apiRequest("GET", `${MD}/shared/${id}/`),
};
