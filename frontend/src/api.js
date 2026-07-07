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

export function fetchMe() {
  return apiGet("/api/accounts/me/");
}

export function logout() {
  return apiPost("/api/accounts/logout/");
}

// Classic allauth redirect flow (see webapp/urls.py) — full page
// navigation, not a fetch call, since it's a real OAuth handshake.
export function loginUrl(provider) {
  return `/accounts/${provider}/login/`;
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
