import { bindDiscordSettings } from "/static/discord-settings.js";

const FRESH_MS = 6000;
const byId = (id) => document.getElementById(id);
const track = byId("track");
const car = byId("car");
const driverSearch = byId("driver-search");
const rows = byId("rows");
const freshAt = new Map();
let password = "";
let snapshot = { layouts: [], current_layout: null, server_name: "" };
let standings = [];
let freshTimer = 0;
const selectedLayout = () => snapshot.layouts[track.selectedIndex];

const lapTime = (ms) =>
  Math.floor(ms / 60000) +
  ":" +
  String(Math.floor(ms / 1000) % 60).padStart(2, "0") +
  "." +
  String(ms % 1000).padStart(3, "0");
const gapTime = (ms) => (ms ? "+" + (ms / 1000).toFixed(3) : "—");

function addCell(row, className, value) {
  const cell = row.insertCell();
  cell.className = className;
  if (value !== undefined) cell.textContent = value;
  return cell;
}
function span(className, text) {
  const element = document.createElement("span");
  element.className = className;
  element.textContent = text;
  return element;
}
function carLabel(entry, className) {
  const label = span(className, entry.car);
  if (entry.is_mod) label.append(span("mod", "MOD"));
  return label;
}

function render() {
  const query = driverSearch.value.trim().toLowerCase();
  const now = Date.now();
  byId("server-name").textContent = snapshot.server_name;
  document.title = [snapshot.server_name, "Leaderboard"].filter(Boolean).join(" · ");
  for (const element of document.querySelectorAll(".admin")) element.hidden = !password;
  byId("reset").hidden = !password || !selectedLayout()?.entries.length;

  rows.replaceChildren();
  let rank = 0;
  standings.forEach((entry, i) => {
    if (i === 0 || entry.lap_ms !== standings[i - 1].lap_ms) rank = i + 1;
    if (!entry.nickname.toLowerCase().includes(query)) return;
    const row = rows.insertRow();
    if (rank <= 3) row.classList.add("p" + rank);
    addCell(row, "pos").append(span("rank", rank));

    const driver = addCell(row, "driver", entry.nickname);
    const age = now - (freshAt.get(entry.id) ?? -Infinity);
    const fresh = age < FRESH_MS;
    if (fresh) driver.append(span("tag", "New best"));
    driver.append(carLabel(entry, "mobile-car"));
    addCell(row, "car-col").append(carLabel(entry, "car"));
    addCell(row, "num lap", lapTime(entry.lap_ms));
    addCell(row, "num gap", gapTime(entry.lap_ms - standings[0].lap_ms));
    if (password) {
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "icon-button";
      remove.title = "Remove entry";
      remove.setAttribute("aria-label", "Remove " + entry.nickname + ", " + entry.car);
      remove.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM8 9h8v10H8V9zm7.5-5-1-1h-5l-1 1H5v2h14V4h-3.5z"/></svg>';
      remove.addEventListener("click", () => writeResult("remove", { id: entry.id }));
      addCell(row, "act").append(remove);
    }
    if (fresh) {
      row.classList.add("fresh");
    }
  });
  byId("table").hidden = !rows.rows.length;
  byId("empty").hidden = Boolean(standings.length);
  byId("no-match").hidden = !standings.length || Boolean(rows.rows.length);
}

function selectCar() {
  standings = (selectedLayout()?.entries ?? [])
    .filter((entry) => !car.value || entry.car === car.value)
    .sort((a, b) => a.lap_ms - b.lap_ms || a.nickname.localeCompare(b.nickname));
  const names = [...new Set(standings.map((entry) => entry.nickname))].sort((a, b) => a.localeCompare(b));
  const options = document.createDocumentFragment();
  for (const name of names) options.append(new Option(name, name));
  byId("driver-names").replaceChildren(options);
  render();
}

function selectLayout(previous) {
  const models = [...new Set((selectedLayout()?.entries ?? []).map((entry) => entry.car))].sort();
  car.replaceChildren(new Option("All cars", ""));
  for (const model of models) car.add(new Option(model, model));
  car.value = models.includes(previous) ? previous : "";
  car.disabled = !models.length;
  selectCar();
}

const themeSwitch = byId("theme-switch");
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  themeSwitch.checked = theme === "dark";
}
let theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
try {
  const saved = localStorage.getItem("acevo-theme");
  if (saved === "dark" || saved === "light") theme = saved;
} catch {
  /* Storage is optional. */
}
setTheme(theme);
themeSwitch.addEventListener("change", () => {
  const selected = themeSwitch.checked ? "dark" : "light";
  setTheme(selected);
  try {
    localStorage.setItem("acevo-theme", selected);
  } catch {
    /* Storage is optional. */
  }
});

function useSelection() {
  const params = new URLSearchParams(location.hash.slice(1));
  const preferred = params.has("track") ? [params.get("track"), params.get("layout")] : snapshot.current_layout;
  track.replaceChildren();
  for (const [i, layout] of snapshot.layouts.entries()) {
    const current = matches(layout, snapshot.current_layout);
    track.add(new Option(layout.track + " · " + layout.layout + (current ? " (current)" : "")));
    if (matches(layout, preferred)) track.selectedIndex = i;
  }
  track.disabled = !snapshot.layouts.length;
  const query = params.get("driver") || "";
  if (driverSearch.value !== query) driverSearch.value = query;
  selectLayout(params.get("car") || "");
}
function matches(layout, pair) {
  return pair && layout.track === pair[0] && layout.layout === pair[1];
}
function saveSelection() {
  const selected = selectedLayout();
  const params = new URLSearchParams(selected ? { track: selected.track, layout: selected.layout } : {});
  if (car.value) params.set("car", car.value);
  if (driverSearch.value) params.set("driver", driverSearch.value);
  history.replaceState(null, "", "#" + params);
}
track.addEventListener("change", () => {
  selectLayout("");
  saveSelection();
});
car.addEventListener("change", () => {
  selectCar();
  saveSelection();
});
driverSearch.addEventListener("input", () => {
  render();
  saveSelection();
});
window.addEventListener("hashchange", useSelection);

let etag = "";
let lastSuccess = Date.now();
let polling = false;
function setOnline(online) {
  byId("status").className = "chip " + (online ? "live" : "stale");
  byId("status-text").textContent = online ? "Live" : "Reconnecting";
  byId("stale").hidden = online;
  byId("board").classList.toggle("dim", !online);
}
async function refresh() {
  if (document.hidden || polling) return;
  polling = true;
  try {
    const response = await fetch("/api/leaderboard", {
      cache: "no-store",
      headers: etag ? { "If-None-Match": etag } : {},
      signal: AbortSignal.timeout(3000),
    });
    if (response.status !== 304) {
      if (!response.ok) throw new Error();
      const next = await response.json();
      const previous = new Map(snapshot.layouts.flatMap((l) => l.entries.map((e) => [e.id, e.lap_ms])));
      if (etag) {
        const now = Date.now();
        for (const layout of next.layouts)
          for (const entry of layout.entries) {
            if (!previous.has(entry.id) || entry.lap_ms < previous.get(entry.id)) freshAt.set(entry.id, now);
          }
        for (const [id, at] of freshAt) if (now - at >= FRESH_MS) freshAt.delete(id);
        clearTimeout(freshTimer);
        if (freshAt.size)
          freshTimer = setTimeout(() => {
            freshAt.clear();
            render();
          }, FRESH_MS);
      }
      snapshot = next;
      etag = response.headers.get("ETag");
      byId("board").hidden = false;
      byId("admin-toggle").hidden = !next.moderation;
      if (!next.moderation) setAdmin("");
      useSelection();
    }
    lastSuccess = Date.now();
    setOnline(true);
  } catch {
    if (Date.now() - lastSuccess >= 3000) setOnline(false);
  } finally {
    polling = false;
  }
}
setInterval(() => {
  if (document.hidden) return;
  if (Date.now() - lastSuccess >= 3000) setOnline(false);
  refresh();
}, 1000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});

const login = byId("login");
function setAdmin(value) {
  password = value;
  const on = Boolean(value);
  const toggle = byId("admin-toggle");
  toggle.classList.toggle("on", on);
  toggle.setAttribute("aria-label", on ? "Sign out of admin" : "Admin sign-in");
  toggle.title = on ? "Sign out" : "Admin";
  byId("lock-icon").toggleAttribute("hidden", on);
  byId("unlock-icon").toggleAttribute("hidden", !on);
  byId("admin-label").hidden = !on;
  render();
}
function requestAdmin(route, credential, body) {
  return fetch("/api/admin/" + route, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Leaderboard-Admin": String.fromCharCode(...new TextEncoder().encode(credential)),
    },
    body: JSON.stringify(body),
    cache: "no-store",
  });
}
function setReveal(on) {
  const button = byId("reveal");
  const label = on ? "Hide password" : "Show password";
  byId("password").type = on ? "text" : "password";
  button.setAttribute("aria-pressed", String(on));
  button.setAttribute("aria-label", label);
  button.title = label;
  byId("eye-icon").toggleAttribute("hidden", on);
  byId("eye-off-icon").toggleAttribute("hidden", !on);
}
bindDiscordSettings(async (changes) => {
  const response = await requestAdmin("discord", password, changes);
  if (response.status === 403) {
    setAdmin("");
    throw new Error("Sign in again.");
  }
  return response.json();
});
byId("reveal").addEventListener("click", () => {
  setReveal(byId("password").type === "password");
  byId("password").focus();
});
byId("admin-toggle").addEventListener("click", () => {
  if (password) {
    setAdmin("");
    return;
  }
  setReveal(false);
  byId("password").value = "";
  byId("login-error").textContent = "";
  login.showModal();
});
login.addEventListener("close", () => {
  setReveal(false);
  byId("password").value = "";
});
byId("login-cancel").addEventListener("click", () => login.close());
byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const field = byId("password");
  const value = field.value;
  const button = event.submitter;
  if (button) button.disabled = true;
  try {
    const response = await requestAdmin("login", value, {});
    if (!login.open || field.value !== value) return;
    if (response.ok) {
      field.value = "";
      login.close();
      setAdmin(value);
    } else {
      byId("login-error").textContent = response.status === 403 ? "Wrong password." : "Sign-in failed.";
      field.select();
    }
  } catch {
    byId("login-error").textContent = "Could not reach the server.";
  } finally {
    if (button) button.disabled = false;
  }
});
async function writeResult(route, body) {
  const error = byId("action-error");
  error.hidden = true;
  try {
    const response = await requestAdmin(route, password, body);
    if (!response.ok) {
      if (response.status === 403) setAdmin("");
      throw new Error();
    }
    await refresh();
  } catch {
    error.textContent = "Could not update the leaderboard.";
    error.hidden = false;
  }
}
byId("reset").addEventListener("click", () => {
  const selected = selectedLayout();
  if (selected) writeResult("reset", { track: selected.track, layout: selected.layout });
});
refresh();
