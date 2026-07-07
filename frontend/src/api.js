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
