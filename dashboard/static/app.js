// AC EVO Server Dashboard — frontend logic.
// Imports the vendored Material Web bundle (registers all md-* components), fetches metadata +
// saved config, renders the form, validates live, and drives the server via the API.

import "./vendor/material-web.js";
import { bindDiscordSettings } from "./discord-settings.js";
import {
  MOD_UPLOAD_PROXY_LIMIT_MESSAGE,
  carPerformanceLabel,
  carCategoryLabel,
  categoryFilterDefaults,
  deselectCarsInCategory,
  formatLapDelta,
  formatLapTime,
  formatSessionTime,
  GAME_PORT_HELP,
  gamePorts,
  liveCarDisplayName,
  matchesCarSearch,
  matchesCategoryFilters,
  matchesPiFilter,
  parseMobileSectionState,
  parseSessionTime,
  preferredCarCategory,
  preferredTrack,
  resumableUploadError,
  setVisibleCarSelection,
  sortCarsByDisplayName,
  uploadPercent,
} from "./dashboard_logic.mjs";

const api = {
  async get(path, options) {
    const res = await fetch(path, { headers: { Accept: "application/json" }, ...options });
    return res.json();
  },
  async post(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    return res.json();
  },
};

let META = null;
let MODS = { mods: [], total_size: 0, running: false };
let modMutationActive = false;
const state = { server: {}, event: {}, sessions: {} };
const carState = new Map(); // internal_name -> { is_selected, ballast, restrictor }
const carFilters = {
  text: "",
  types: new Set(),
  eras: new Set(),
  engines: new Set(),
  classes: new Set(),
  mods: false,
  piMin: 0,
  piMax: 100,
  onlySelected: false, // View-only filter; it never changes the saved car selection.
};
let carFiltersInitialized = false;
let validateTimer = null;
let logsTimer = null;
let logTailTimer = null;
let liveTimer = null;
let liveRequestPending = false;
let activeView = "config";
let sessionTimeFormat = "sec";
let lastPreview = null;
let activeConfigPath = "";
let effectivePorts = {};
let configSource = "env";
let configSourceWarning = "";
let configSourceSwitchAvailable = false;

const LOG_TAIL_DEFAULT = 200;
const LOG_TAIL_MAX = 50000;
const MOBILE_SECTION_STORAGE_KEY = "acevo-mobile-sections";
const CAR_WORKSPACE_STORAGE_KEY = "acevo-car-workspace";
const mobileLayoutQuery = window.matchMedia("(max-width: 600px)");
const mobileSectionState = (() => {
  try {
    return parseMobileSectionState(localStorage.getItem(MOBILE_SECTION_STORAGE_KEY));
  } catch {
    return {};
  }
})();

// --- small helpers --------------------------------------------------------------------------

const byId = (id) => document.getElementById(id);
const isRace = () => /RACE_WEEKEND/i.test(state.event.type || "");
const isFreeRoam = () => state.event.type === "GameModeType_FREEROAM";
const trackList = () =>
  isFreeRoam() ? META.tracks.freeroam : isRace() ? META.tracks.race_weekend : META.tracks.practice;
const allTracks = () => Object.values(META.tracks).flat();
const lastTrackPerMode = new Map();

function persistCarWorkspace() {
  if (!activeConfigPath) return;
  try {
    sessionStorage.setItem(
      CAR_WORKSPACE_STORAGE_KEY,
      JSON.stringify({
        configPath: activeConfigPath,
        categories: {
          types: [...carFilters.types],
          eras: [...carFilters.eras],
          engines: [...carFilters.engines],
          classes: [...carFilters.classes],
          mods: carFilters.mods,
        },
        cars: [...carState.entries()].map(([name, value]) => ({ name, ...value })),
      }),
    );
  } catch {
    /* Session storage can be unavailable in private or locked-down browser contexts. */
  }
}

function restoreCarWorkspace(configPath) {
  if (!configPath) return false;
  try {
    const workspace = JSON.parse(sessionStorage.getItem(CAR_WORKSPACE_STORAGE_KEY) || "null");
    if (!workspace || workspace.configPath !== configPath) return false;
    const categories = workspace.categories;
    const keys = ["types", "eras", "engines", "classes"];
    if (!categories || !keys.every((key) => Array.isArray(categories[key]))) return false;
    const allowed = categoryFilterDefaults(META.categories, META.cars);
    for (const key of keys) {
      carFilters[key] = new Set(categories[key].filter((value) => allowed[key].has(value)));
    }
    carFilters.mods = allowed.mods && !!categories.mods;

    for (const saved of Array.isArray(workspace.cars) ? workspace.cars : []) {
      const current = carState.get(saved.name);
      if (!current) continue;
      current.is_selected = !!saved.is_selected;
      current.ballast = Number(saved.ballast) || 0;
      current.restrictor = Number(saved.restrictor) || 0;
    }
    return true;
  } catch {
    return false;
  }
}

function clearCarWorkspace() {
  try {
    sessionStorage.removeItem(CAR_WORKSPACE_STORAGE_KEY);
  } catch {
    /* Session storage can be unavailable in private or locked-down browser contexts. */
  }
}

function trackPit(token) {
  const found = allTracks().find((t) => t.token === token);
  return found ? found.max_pit_slot : 50;
}

function trackDisplay(token) {
  const found = allTracks().find((t) => t.token === token);
  return found ? found.display : token;
}

function enumLabel(value) {
  if (!value) return "";
  for (const list of Object.values(META.enums)) {
    const hit = list.find((o) => o.value === value);
    if (hit) return hit.label;
  }
  const tail = String(value).split(/[_|]/).pop();
  return tail.charAt(0).toUpperCase() + tail.slice(1).toLowerCase();
}

function full(node) {
  node.classList.add("full");
  return node;
}

function textField({ label, value, type = "text", oninput, onchange, suffix, min, max, step, disabled = false }) {
  const field = document.createElement("md-outlined-text-field");
  field.label = label;
  field.value = value == null ? "" : String(value);
  field.type = type;
  if (suffix != null) field.setAttribute("suffix-text", suffix);
  if (min != null) field.min = min;
  if (max != null) field.max = max;
  if (step != null) field.step = step;
  field.disabled = disabled;
  if (oninput) field.addEventListener("input", () => oninput(field.value, field));
  if (onchange) field.addEventListener("change", () => onchange(field.value, field));
  return field;
}

function numberField(opts) {
  return textField({ ...opts, type: "number" });
}

function hideGamePortHelp() {
  const open = document.querySelector('.game-port-help [role="tooltip"]:not([hidden])');
  if (open) open.hidden = true;
}

function gamePortField(protocol, value) {
  const row = document.createElement("div");
  row.className = "game-port-field";
  const field = document.createElement("input");
  field.id = `server-${protocol.toLowerCase()}-port`;
  field.value = value ?? "";
  field.disabled = true;

  const label = document.createElement("label");
  label.htmlFor = field.id;
  label.textContent = `${protocol} Port`;

  const help = document.createElement("span");
  help.className = "game-port-help";
  const button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", `About ${label.textContent}`);
  const tip = document.createElement("span");
  tip.id = `${field.id}-help`;
  tip.setAttribute("role", "tooltip");
  tip.textContent = GAME_PORT_HELP;
  button.setAttribute("aria-describedby", tip.id);
  tip.hidden = true;
  const show = () => {
    hideGamePortHelp();
    tip.hidden = false;
  };
  help.addEventListener("pointerenter", show);
  help.addEventListener("pointerleave", () => {
    if (!button.matches(":focus-visible")) tip.hidden = true;
  });
  button.addEventListener("focus", show);
  button.addEventListener("blur", () => (tip.hidden = true));
  button.addEventListener("click", () => {
    button.focus();
    show();
  });
  help.append(button, tip);
  row.append(label, help, field);
  return row;
}

function sessionTimeField({ label, value, min = 0, max, disabled, oninput, onchange }) {
  let committed = value;
  const field = textField({
    label: `${label} [${sessionTimeFormat}]`,
    value: formatSessionTime(value, sessionTimeFormat),
    type: sessionTimeFormat === "sec" ? "number" : "text",
    min,
    max,
    disabled,
  });
  field.addEventListener("input", () => {
    const seconds = parseSessionTime(field.value, sessionTimeFormat);
    field.toggleAttribute("error", seconds === null || seconds < min || (max != null && seconds > max));
    if (field.error) {
      field.errorText =
        seconds === null
          ? sessionTimeFormat === "sec"
            ? "Enter whole seconds."
            : "Use minutes or m:ss, e.g. 5 or 5:30."
          : `Enter a time from ${formatSessionTime(min, sessionTimeFormat)} to ${formatSessionTime(max, sessionTimeFormat)}.`;
      oninput(committed);
      return;
    }
    oninput(seconds);
  });
  field.addEventListener("change", () => {
    if (field.error) return;
    const seconds = parseSessionTime(field.value, sessionTimeFormat);
    if (seconds === null) return;
    committed = seconds;
    field.value = formatSessionTime(seconds, sessionTimeFormat);
    onchange?.(seconds);
  });
  return field;
}

function invalidSessionTime() {
  return byId("sessions-container").querySelector("md-outlined-text-field[error]");
}

function selectField({ label, value, options, onchange }) {
  const select = document.createElement("md-outlined-select");
  select.label = label;
  for (const opt of options) {
    const option = document.createElement("md-select-option");
    option.value = String(opt.value);
    if (String(opt.value) === String(value)) option.selected = true;
    option.disabled = !!opt.disabled;
    option.textContent = opt.label;
    select.appendChild(option);
  }
  select.addEventListener("change", () => onchange(select.value));
  return select;
}

function switchRow(label, checked, onchange, { disabled = false } = {}) {
  const row = document.createElement("div");
  row.className = "switch-row full";
  const span = document.createElement("span");
  span.textContent = label;
  const sw = document.createElement("md-switch");
  sw.selected = !!checked;
  sw.disabled = disabled;
  sw.addEventListener("change", () => onchange(sw.selected));
  row.append(span, sw);
  return row;
}

function passwordField(label, value, oninput) {
  const row = document.createElement("div");
  row.className = "password-row full";
  const field = textField({ label, value, type: "password", oninput });
  const btn = document.createElement("md-icon-button");
  const icon = document.createElement("md-icon");
  icon.textContent = "visibility";
  btn.appendChild(icon);
  let shown = false;
  btn.addEventListener("click", () => {
    shown = !shown;
    field.type = shown ? "text" : "password";
    icon.textContent = shown ? "visibility_off" : "visibility";
  });
  row.append(field, btn);
  return row;
}

function toast(message) {
  const el = byId("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove("show"), 3200);
}

function formatBytes(value) {
  const bytes = Number(value) || 0;
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let amount = bytes;
  let unit = "B";
  for (const next of units) {
    amount /= 1024;
    unit = next;
    if (amount < 1024) break;
  }
  return `${amount.toFixed(amount >= 10 ? 1 : 2)} ${unit}`;
}

function confirmDialog(message, headline = "Confirm", confirmLabel = "Confirm") {
  return new Promise((resolve) => {
    const dialog = byId("confirm-dialog");
    byId("confirm-message").textContent = message;
    byId("confirm-headline").textContent = headline;
    byId("confirm-ok").textContent = confirmLabel;
    const cancel = (event) => {
      event.preventDefault();
      cleanup(false);
    };
    const cleanup = (result) => {
      dialog.removeEventListener("cancel", cancel);
      byId("confirm-ok").onclick = null;
      byId("confirm-cancel").onclick = null;
      dialog.close();
      resolve(result);
    };
    byId("confirm-ok").onclick = () => cleanup(true);
    byId("confirm-cancel").onclick = () => cleanup(false);
    dialog.addEventListener("cancel", cancel);
    dialog.show();
  });
}

function connectedDriverCount(data) {
  return Math.max(Number(data.players) || 0, Array.isArray(data.drivers) ? data.drivers.length : 0);
}

let checkingRestart = false;
async function confirmRestart(message, headline, confirmLabel) {
  if (checkingRestart) return false;
  checkingRestart = true;
  let notice = "Any connected drivers will be disconnected. ";
  try {
    const live = await api.get("/api/server/live", { cache: "no-store", signal: AbortSignal.timeout(1500) });
    if (typeof live?.running === "boolean" && Number.isInteger(live.players) && Array.isArray(live.drivers)) {
      const count = live.running ? connectedDriverCount(live) : 0;
      notice = count ? `${count} ${count === 1 ? "driver" : "drivers"} will be disconnected. ` : "";
    }
  } catch {
    // Keep the generic warning if the live count is unavailable.
  } finally {
    checkingRestart = false;
  }
  if (byId("confirm-dialog").open) return false;
  return confirmDialog(notice + message, headline, confirmLabel);
}

function saveMobileSectionState() {
  try {
    localStorage.setItem(MOBILE_SECTION_STORAGE_KEY, JSON.stringify(mobileSectionState));
  } catch {
    /* Storage can be unavailable in private or locked-down browser contexts. */
  }
}

function syncMobileCard(card) {
  const key = card.dataset.mobileSection;
  const button = card.querySelector(":scope > h2 > .mobile-card-toggle");
  const content = card.querySelector(":scope > .mobile-card-content");
  if (!key || !button || !content) return;

  const mobile = mobileLayoutQuery.matches;
  const open = mobileSectionState[key] !== false;
  button.disabled = !mobile;
  button.tabIndex = mobile ? 0 : -1;
  button.setAttribute("aria-expanded", String(mobile ? open : true));
  content.hidden = mobile && !open;
  card.classList.toggle("mobile-collapsed", mobile && !open);
  const icon = button.querySelector(".mobile-card-toggle-icon");
  if (icon) icon.textContent = open ? "expand_less" : "expand_more";
}

function enhanceMobileCard(card) {
  if (card.dataset.mobileEnhanced === "true") {
    syncMobileCard(card);
    return;
  }
  const key = card.dataset.mobileSection;
  const heading = card.querySelector(":scope > h2");
  if (!key || !heading) return;

  const button = document.createElement("button");
  button.type = "button";
  button.className = "mobile-card-toggle";
  button.setAttribute("aria-controls", `mobile-section-${key}`);

  const label = document.createElement("span");
  label.textContent = heading.textContent.trim();
  const icon = document.createElement("md-icon");
  icon.className = "mobile-card-toggle-icon";
  icon.setAttribute("aria-hidden", "true");
  button.append(label, icon);
  heading.replaceChildren(button);

  const content = document.createElement("div");
  content.id = `mobile-section-${key}`;
  content.className = "mobile-card-content";
  while (heading.nextSibling) content.append(heading.nextSibling);
  card.append(content);
  card.classList.add("mobile-collapsible");
  card.dataset.mobileEnhanced = "true";

  button.addEventListener("click", () => {
    if (!mobileLayoutQuery.matches) return;
    mobileSectionState[key] = content.hidden;
    saveMobileSectionState();
    syncMobileCard(card);
  });
  syncMobileCard(card);
}

function setupMobileCollapsibles() {
  document.querySelectorAll("#config-view .card[data-mobile-section]").forEach(enhanceMobileCard);
}

function syncMobileCollapsibles() {
  document.querySelectorAll("#config-view .card[data-mobile-section]").forEach(syncMobileCard);
}

// --- rendering ------------------------------------------------------------------------------

function renderServer() {
  const grid = byId("server-fields");
  grid.innerHTML = "";
  const s = state.server;
  const pit = trackPit(state.event.track);
  grid.append(
    full(textField({ label: "Server Name", value: s.server_name, oninput: (v) => set(s, "server_name", v) })),
    gamePortField("TCP", s.tcp_port),
    gamePortField("UDP", s.udp_port),
    numberField({
      label: "HTTP Port",
      value: s.http_port,
      min: 1,
      max: 65535,
      oninput: (v) => set(s, "http_port", +v),
    }),
    numberField({
      label: `Max Players (≤ ${pit})`,
      value: s.max_players,
      min: 1,
      max: pit,
      oninput: (v) => set(s, "max_players", +v),
    }),
    switchRow("Cycle sessions", s.cycle_enabled, (v) => set(s, "cycle_enabled", v)),
    switchRow("Local Server", s.local, (v) => set(s, "local", v)),
    selectField({
      label: "Server Type",
      value: s.server_type,
      options: META.enums.server_type,
      onchange: (v) => set(s, "server_type", v),
    }),
    selectField({
      label: "Tuning Type",
      value: s.tuning_type,
      options: META.enums.tuning_type,
      onchange: (v) => set(s, "tuning_type", v),
    }),
    passwordField("Driver Password", s.driver_password, (v) => set(s, "driver_password", v)),
    passwordField("Admin Password", s.admin_password, (v) => set(s, "admin_password", v)),
    passwordField("Spectator Password", s.spectator_password, (v) => set(s, "spectator_password", v)),
    full(
      textField({ label: "Entry List Path", value: s.entry_list_path, oninput: (v) => set(s, "entry_list_path", v) }),
    ),
    full(textField({ label: "Results Path", value: s.results_path, oninput: (v) => set(s, "results_path", v) })),
    full(
      textField({
        label: "Extra parameters",
        value: s.extra_parameters,
        oninput: (v) => set(s, "extra_parameters", v),
      }),
    ),
  );
}

function renderAdvanced() {
  const grid = byId("advanced-fields");
  grid.innerHTML = "";
  const s = state.server;
  grid.append(
    full(
      textField({
        label: "Entry List URL",
        value: s.entry_list_url,
        oninput: (v) => set(s, "entry_list_url", v),
      }),
    ),
    full(
      textField({
        label: "Results POST URL",
        value: s.results_post_url,
        oninput: (v) => set(s, "results_post_url", v),
      }),
    ),
  );
}

function renderEvent() {
  const grid = byId("event-fields");
  grid.innerHTML = "";
  const e = state.event;
  grid.append(
    selectField({
      label: "Type",
      value: e.type,
      options: META.enums.event_type,
      onchange: (v) => {
        lastTrackPerMode.set(e.type, e.track);
        const previousTrack = e.track;
        e.type = v;
        if (isFreeRoam() && e.weather === "GameModeSelectionWeatherType_DAMP") e.weather = META.enums.weather[0].value;
        if (!/RACE_WEEKEND/i.test(v)) state.sessions.race.mandatory_pitstop_enabled = false;
        const tracks = trackList();
        const remembered = lastTrackPerMode.get(v);
        e.track = preferredTrack(tracks, previousTrack, remembered);
        lastTrackPerMode.set(v, e.track);
        const pit = trackPit(e.track);
        if (state.server.max_players > pit) state.server.max_players = pit;
        renderEvent();
        renderServer();
        renderSessions();
        scheduleValidate();
      },
    }),
    selectField({
      label: "Initial Grip",
      value: e.initial_grip,
      options: META.enums.initial_grip,
      onchange: (v) => set(e, "initial_grip", v),
    }),
    selectField({
      label: "Weather Behaviour",
      value: e.weather_behaviour,
      options: META.enums.weather_behaviour,
      onchange: (v) => set(e, "weather_behaviour", v),
    }),
    selectField({
      label: "Weather",
      value: e.weather,
      options:
        e.weather === "GameModeSelectionWeatherType_DAMP" && !isFreeRoam()
          ? [...META.enums.weather, { label: "Damp (legacy)", value: e.weather, disabled: true }]
          : META.enums.weather,
      onchange: (v) => {
        const legacy = e.weather === "GameModeSelectionWeatherType_DAMP";
        set(e, "weather", v);
        if (legacy) renderEvent();
      },
    }),
    full(
      selectField({
        label: "Track",
        value: e.track,
        options: trackList().map((t) => ({ value: t.token, label: t.display })),
        onchange: (v) => {
          e.track = v;
          lastTrackPerMode.set(e.type, v);
          // clamp max players to the new track's pit count
          const pit = trackPit(v);
          if (state.server.max_players > pit) state.server.max_players = pit;
          renderServer();
          renderSessions();
          scheduleValidate();
        },
      }),
    ),
  );
}

function rangeField(label, obj, key, min, max, unit, disabled = false) {
  const wrap = document.createElement("label");
  const caption = document.createElement("span");
  const slider = document.createElement("input");
  slider.type = "range";
  Object.assign(slider, { min, max, value: obj[key], disabled });
  slider.setAttribute("aria-label", label);
  const show = () => {
    caption.textContent = label + " " + slider.value + unit;
  };
  slider.addEventListener("input", () => {
    set(obj, key, Number(slider.value));
    show();
  });
  show();
  wrap.className = "launcher-range";
  wrap.append(caption, slider);
  return wrap;
}

function renderAssists() {
  const e = state.event;
  const grid = byId("assist-fields");
  grid.replaceChildren();
  const labels = {
    automatic_ignition: "Automatic Ignition",
    automatic_gearbox: "Automatic Gearbox",
    automatic_pit_limiter: "Automatic Pit Limiter",
    automatic_clutch: "Automatic Clutch",
    automatic_clutch_on_start: "Auto Clutch On Start",
    standing_start_assist: "Standing Start Assist",
    automatic_blip: "Automatic Throttle Blip",
    automatic_lights: "Automatic Headlights",
    automatic_wipers: "Automatic Wipers",
  };
  for (const [key, label] of Object.entries(labels)) {
    grid.append(selectField({ label, value: e[key], options: META.enums.assist, onchange: (v) => set(e, key, v) }));
  }
  grid.append(
    switchRow("Bypass stability control", e.stability_control_bypass, (v) => {
      set(e, "stability_control_bypass", v);
      renderAssists();
    }),
    rangeField("Stability Control", e, "stability_control", 0, 100, "%", e.stability_control_bypass),
    rangeField("Damage Rate", e, "damage_rate", 0, 100, "%"),
  );
}

function wireEventTabs() {
  const tabs = [...byId("event-tabs").querySelectorAll('[role="tab"]')];
  function activate(selected) {
    for (const tab of tabs) {
      const on = tab === selected;
      tab.tabIndex = on ? 0 : -1;
      tab.setAttribute("aria-selected", String(on));
      byId(tab.getAttribute("aria-controls")).hidden = !on;
    }
  }
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => activate(tab));
    tab.addEventListener("keydown", (event) => {
      const next = {
        ArrowLeft: (i + tabs.length - 1) % tabs.length,
        ArrowRight: (i + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      activate(tabs[next]);
      tabs[next].focus();
    });
  });
}

function categoryGroup() {
  const wrap = document.createElement("div");
  wrap.className = "category-group";
  const groups = [
    ["type", META.categories.type, carFilters.types],
    ["era", META.categories.era, carFilters.eras],
    ["engine", META.categories.engine, carFilters.engines],
    ["class", META.categories.class, carFilters.classes],
  ];
  for (const [kind, options, selected] of groups) {
    for (const opt of options) {
      const label = document.createElement("label");
      label.className = "cat";
      const cb = document.createElement("md-checkbox");
      cb.checked = selected.has(opt.value);
      cb.addEventListener("change", () => {
        if (cb.checked) selected.add(opt.value);
        else {
          selected.delete(opt.value);
          deselectCarsInCategory(META.cars, carState, kind, opt.value);
          scheduleValidate();
        }
        persistCarWorkspace();
        renderCarList();
      });
      const span = document.createElement("span");
      span.textContent = opt.label;
      label.append(cb, span);
      wrap.append(label);
    }
  }
  if (META.cars.some((car) => car.is_mod)) {
    const label = document.createElement("label");
    label.className = "cat";
    const cb = document.createElement("md-checkbox");
    cb.checked = carFilters.mods;
    cb.addEventListener("change", () => {
      carFilters.mods = cb.checked;
      if (!cb.checked) {
        deselectCarsInCategory(META.cars, carState, "mod", "mod");
        scheduleValidate();
      }
      persistCarWorkspace();
      renderCarList();
    });
    const span = document.createElement("span");
    span.textContent = "Mod";
    label.append(cb, span);
    wrap.append(label);
  }
  return wrap;
}

function searchActive() {
  return !!carFilters.text.trim();
}

function ensureCarCategoryVisible(car) {
  if (matchesCategoryFilters(car, carFilters)) return false;
  const category = preferredCarCategory(car);
  if (!category) return false;
  if (category.filter === "mods") carFilters.mods = true;
  else carFilters[category.filter].add(category.value);
  return true;
}

function updateSearchModeControls() {
  const searching = searchActive();
  document.querySelectorAll(".category-group md-checkbox").forEach((checkbox) => {
    checkbox.disabled = searching;
  });
  for (const slider of document.querySelectorAll(".pi-row input")) slider.disabled = searching;
  const onlySelected = byId("cars-only-selected");
  if (onlySelected) onlySelected.disabled = searching;
  const label = document.querySelector(".cars-category-label");
  if (label) {
    label.textContent = searching ? "Categories · search covers all cars" : "Categories · hiding clears selection";
  }
}

function piRow() {
  const row = document.createElement("div");
  row.className = "pi-row";
  for (const [key, caption] of [
    ["piMin", "Minimum PI"],
    ["piMax", "Maximum PI"],
  ]) {
    const field = document.createElement("label");
    const label = document.createElement("span");
    const slider = document.createElement("input");
    Object.assign(slider, {
      type: "range",
      min: META.pi_min.toFixed(1),
      max: META.pi_max.toFixed(1),
      step: 0.1,
      value: carFilters[key],
    });
    const update = () => {
      label.textContent = caption + " " + Number(slider.value).toFixed(1);
    };
    slider.addEventListener("input", () => {
      const value = Number(slider.value);
      carFilters[key] = key === "piMin" ? Math.min(value, carFilters.piMax) : Math.max(value, carFilters.piMin);
      slider.value = carFilters[key];
      update();
      renderCarList();
    });
    update();
    field.className = "launcher-range";
    field.append(label, slider);
    row.append(field);
  }
  return row;
}

function renderCars() {
  const container = byId("cars-container");
  container.innerHTML = "";
  const toolbar = document.createElement("div");
  toolbar.className = "cars-toolbar";

  toolbar.append(
    textField({
      label: "Search cars",
      value: carFilters.text,
      oninput: (v) => {
        carFilters.text = v;
        renderCarList();
        updateSearchModeControls();
      },
    }),
  );
  const categoryFilter = document.createElement("div");
  categoryFilter.className = "cars-category-filter";
  const categoryLabel = document.createElement("span");
  categoryLabel.className = "cars-category-label";
  categoryLabel.textContent = "Categories · hiding clears selection";
  categoryFilter.append(categoryLabel, categoryGroup());
  toolbar.append(piRow(), categoryFilter);

  const filterRow = document.createElement("div");
  filterRow.className = "cars-filter-row";
  const onlyWrap = document.createElement("label");
  onlyWrap.className = "cat";
  const onlyCb = document.createElement("md-checkbox");
  onlyCb.id = "cars-only-selected";
  onlyCb.checked = carFilters.onlySelected;
  onlyCb.addEventListener("change", () => {
    carFilters.onlySelected = onlyCb.checked;
    renderCarList();
  });
  const onlySpan = document.createElement("span");
  onlySpan.textContent = "Show only selected";
  onlyWrap.append(onlyCb, onlySpan);
  const official = document.createElement("button");
  official.type = "button";
  official.className = "official-cars";
  official.textContent = "Select only official cars";
  official.addEventListener("click", () => {
    for (const car of META.cars) {
      carState.get(car.internal_name).is_selected = !car.is_mod;
      if (!car.is_mod) ensureCarCategoryVisible(car);
    }
    persistCarWorkspace();
    renderCars();
    scheduleValidate();
  });
  filterRow.append(onlyWrap, official);
  toolbar.append(filterRow);

  container.append(toolbar);

  const header = document.createElement("div");
  header.className = "cars-list-header";
  const allVisibleWrap = document.createElement("label");
  allVisibleWrap.className = "cat cars-select-all";
  const allVisibleCb = document.createElement("md-checkbox");
  allVisibleCb.id = "cars-all-visible";
  allVisibleCb.addEventListener("change", () => setAllVisible(allVisibleCb.checked));
  allVisibleCb.setAttribute("aria-label", "Select all shown");
  allVisibleWrap.title = "Select all shown";
  allVisibleWrap.append(allVisibleCb);
  header.append(allVisibleWrap);
  for (const label of ["Car", "Category", "PI", "Ballast", "Restr."]) {
    const column = document.createElement("span");
    column.textContent = label;
    header.append(column);
  }
  const table = document.createElement("div");
  table.className = "car-table";
  const contents = document.createElement("div");
  contents.className = "car-table-content";
  contents.append(header);
  table.append(contents);
  container.append(table);
  const list = document.createElement("div");
  list.className = "cars-list";
  list.id = "cars-list";
  contents.append(list);

  const meta = document.createElement("div");
  meta.className = "cars-meta";
  meta.id = "cars-meta";
  container.append(meta);

  renderCarList();
  updateSearchModeControls();
}

function carMatches(car) {
  if (searchActive()) return matchesCarSearch(car, carFilters.text);
  if (!matchesCategoryFilters(car, carFilters)) return false;
  if (!matchesPiFilter(car, carFilters.piMin, carFilters.piMax)) return false;
  if (carFilters.onlySelected && !carState.get(car.internal_name).is_selected) return false;
  return true;
}

function visibleCars() {
  return sortCarsByDisplayName(META.cars.filter(carMatches));
}

function renderCarList() {
  const list = byId("cars-list");
  if (!list) return;
  list.innerHTML = "";
  const shown = visibleCars();
  if (!shown.length) {
    const empty = document.createElement("div");
    empty.className = "cars-empty";
    empty.textContent = searchActive()
      ? "No cars match this search."
      : carFilters.onlySelected
        ? "No selected cars match the current filters."
        : "No cars match the current filters.";
    list.append(empty);
  }
  for (const car of shown) {
    const cs = carState.get(car.internal_name);
    const row = document.createElement("div");
    row.className = "car-row";

    const cb = document.createElement("md-checkbox");
    cb.checked = cs.is_selected;
    cb.dataset.name = car.internal_name;
    cb.addEventListener("change", () => {
      cs.is_selected = cb.checked;
      const categoriesChanged = cb.checked && ensureCarCategoryVisible(car);
      persistCarWorkspace();
      if (categoriesChanged) renderCars();
      else if (carFilters.onlySelected && !cb.checked) renderCarList();
      else updateCarMeta();
      scheduleValidate();
    });

    const nameWrap = document.createElement("div");
    nameWrap.className = "car-info";
    const name = document.createElement("div");
    name.className = "car-name";
    const nameText = document.createElement("span");
    nameText.className = "car-name-text";
    nameText.textContent = car.display_name;
    name.append(nameText);
    if (car.is_mod) {
      const badge = document.createElement("span");
      badge.className = "car-mod-badge";
      badge.textContent = "MOD";
      name.append(badge);
    }
    name.title = car.display_name;
    const pi = document.createElement("div");
    pi.className = "car-pi";
    pi.textContent = car.is_mod ? "—" : Number(car.pi).toFixed(1);
    pi.title = carPerformanceLabel(car, META.categories);
    const category = document.createElement("span");
    category.textContent = carCategoryLabel(car, META.categories);
    nameWrap.append(name);

    const ballast = textField({
      label: "Ballast",
      value: cs.ballast,
      type: "number",
      min: 0,
      oninput: (v) => {
        cs.ballast = +v || 0;
        persistCarWorkspace();
        scheduleValidate();
      },
    });
    const restrictor = textField({
      label: "Restr.",
      value: cs.restrictor,
      type: "number",
      min: 0,
      step: 0.1,
      oninput: (v) => {
        cs.restrictor = +v || 0;
        persistCarWorkspace();
        scheduleValidate();
      },
    });

    row.append(cb, nameWrap, category, pi, ballast, restrictor);
    list.append(row);
  }
  updateCarMeta(shown);
}

function updateCarMeta(shownCars) {
  const meta = byId("cars-meta");
  if (!meta) return;
  const shown = Array.isArray(shownCars) ? shownCars : visibleCars();
  const selected = [...carState.values()].filter((c) => c.is_selected).length;
  meta.textContent = searchActive()
    ? `${selected} of ${META.cars.length} selected · ${shown.length} search result(s) across all categories`
    : `${selected} of ${META.cars.length} selected · ${shown.length} shown`;
  updateAllVisibleControl(shown);
}

function updateAllVisibleControl(shownCars) {
  const cb = byId("cars-all-visible");
  if (!cb) return;
  const shown = Array.isArray(shownCars) ? shownCars : visibleCars();
  const selectedShown = shown.filter((car) => carState.get(car.internal_name).is_selected).length;
  cb.disabled = shown.length === 0;
  cb.checked = shown.length > 0 && selectedShown === shown.length;
  cb.indeterminate = selectedShown > 0 && selectedShown < shown.length;
}

function setAllVisible(value) {
  const shown = visibleCars();
  setVisibleCarSelection(shown, carState, value);
  let categoriesChanged = false;
  if (value) {
    for (const car of shown) {
      if (ensureCarCategoryVisible(car)) categoriesChanged = true;
    }
  }
  persistCarWorkspace();
  if (categoriesChanged) renderCars();
  else renderCarList();
  scheduleValidate();
}

function sessionClock(session) {
  const group = document.createElement("fieldset");
  group.className = "session-clock";
  const title = document.createElement("legend");
  title.textContent = "Hour of the day";
  group.append(title);
  for (const [part, maximum] of [
    ["hour", 23],
    ["minute", 59],
  ]) {
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "numeric";
    input.maxLength = 2;
    input.setAttribute("aria-label", part);
    const display = () => {
      input.value = String(session[part]).padStart(2, "0");
    };
    display();
    input.addEventListener("change", () => {
      if (/^\d{1,2}$/.test(input.value) && Number(input.value) <= maximum) set(session, part, Number(input.value));
      else toast("Enter a valid 24-hour time.");
      display();
    });
    if (part === "minute") group.append(":");
    group.append(input);
  }
  return group;
}

function sessionCard(key, title) {
  const card = document.createElement("div");
  card.className = "card";
  card.dataset.session = key;
  card.dataset.mobileSection = `session-${key}`;
  const h = document.createElement("h2");
  h.textContent = title;
  const grid = document.createElement("div");
  grid.className = "field-grid";
  const s = state.sessions[key];

  if (key === "freeroam") {
    const track = trackList().find((t) => t.token === state.event.track) || trackList()[0];
    const spawns = track.spawns.map((p) => ({ label: p.name + " [" + p.max_pit_slot + "]", value: p.name }));
    if (META.random_spawn) spawns.unshift({ label: META.random_spawn, value: META.random_spawn });
    grid.append(
      sessionClock(s),
      rangeField("Time Multiplier", s, "time_multiplier", 1, 48, "×"),
      selectField({
        label: "Traffic behaviour",
        value: s.traffic_mode,
        options: META.enums.traffic_mode,
        onchange: (v) => set(s, "traffic_mode", v),
      }),
      selectField({
        label: "Traffic quantity",
        value: s.traffic_quantity,
        options: META.enums.traffic_quantity,
        onchange: (v) => set(s, "traffic_quantity", v),
      }),
      switchRow("Enable traffic collisions", s.enable_traffic_collisions, (v) =>
        set(s, "enable_traffic_collisions", v),
      ),
      full(selectField({ label: "Spawn", value: s.spawn, options: spawns, onchange: (v) => set(s, "spawn", v) })),
    );
    card.append(h, grid);
    return card;
  }
  if (key === "race") {
    grid.append(
      selectField({
        label: "Duration Type",
        value: s.duration_type,
        options: META.enums.duration_type,
        onchange: (v) => {
          s.duration_type = v;
          if (/LAPS/i.test(v)) s.mandatory_pitstop_enabled = false;
          renderSessions();
          scheduleValidate();
        },
      }),
    );
    if (/LAPS/i.test(s.duration_type)) {
      grid.append(numberField({ label: "Laps", value: s.laps, min: 1, oninput: (v) => set(s, "laps", +v) }));
    } else {
      grid.append(
        sessionTimeField({
          label: "Duration",
          value: s.length_sec,
          oninput: (v) => set(s, "length_sec", v),
          onchange: (v) => {
            if (v <= 1200) s.mandatory_pitstop_enabled = false;
            if (v > 0) s.mandatory_pitstop_window_seconds = Math.min(s.mandatory_pitstop_window_seconds, v);
            renderSessions();
            scheduleValidate();
          },
        }),
      );
    }
  } else {
    grid.append(
      full(sessionTimeField({ label: "Duration", value: s.length_sec, oninput: (v) => set(s, "length_sec", v) })),
    );
  }

  grid.append(
    sessionClock(s),
    rangeField("Time Multiplier", s, "time_multiplier", 1, Math.max(48, s.time_multiplier), "×"),
    sessionTimeField({
      label: "Max wait to box",
      value: s.max_wait_to_box,
      oninput: (v) => set(s, "max_wait_to_box", v),
    }),
    sessionTimeField({
      label: "Overtime wait next session",
      value: s.overtime_waiting_next_session,
      oninput: (v) => set(s, "overtime_waiting_next_session", v),
    }),
  );

  if (key === "race") {
    const rolling = trackList().find((t) => t.token === state.event.track)?.is_rolling_start_allowed;
    grid.append(
      selectField({
        label: "Start mode",
        value: s.start_mode,
        options: META.enums.start_mode.map((o) => ({ ...o, disabled: !rolling && o.value !== "Standing_Grid" })),
        onchange: (v) => set(s, "start_mode", v),
      }),
    );
    const timedRace = !/LAPS/i.test(s.duration_type);
    const mandatoryEligible = timedRace && Number(s.length_sec) > 1200;
    if (!mandatoryEligible) s.mandatory_pitstop_enabled = false;
    const mandatoryEnabled = mandatoryEligible && !!s.mandatory_pitstop_enabled;
    grid.append(
      sessionTimeField({
        label: "Min waiting players",
        value: s.min_waiting_for_players,
        oninput: (v) => set(s, "min_waiting_for_players", v),
      }),
      sessionTimeField({
        label: "Max waiting players",
        value: s.max_waiting_for_players,
        oninput: (v) => set(s, "max_waiting_for_players", v),
      }),
      switchRow(
        "Mandatory pitstop (timed races over 20 minutes)",
        mandatoryEnabled,
        (v) => {
          s.mandatory_pitstop_enabled = v;
          renderSessions();
          scheduleValidate();
        },
        { disabled: !mandatoryEligible },
      ),
      switchRow(
        "Mandatory pitstop requires refuelling",
        s.mandatory_pitstop_refuel,
        (v) => set(s, "mandatory_pitstop_refuel", v),
        { disabled: !mandatoryEnabled },
      ),
      switchRow(
        "Mandatory pitstop requires tyre change",
        s.mandatory_pitstop_tyre_change,
        (v) => set(s, "mandatory_pitstop_tyre_change", v),
        { disabled: !mandatoryEnabled },
      ),
      full(
        sessionTimeField({
          label: "Mandatory pitstop window",
          value: s.mandatory_pitstop_window_seconds,
          min: 1,
          max: Math.max(1, Number(s.length_sec) || 1),
          disabled: !mandatoryEnabled,
          oninput: (v) => set(s, "mandatory_pitstop_window_seconds", v),
        }),
      ),
    );
  }

  card.append(h, grid);
  return card;
}

function renderSessions() {
  const container = byId("sessions-container");
  container.innerHTML = "";
  if (isFreeRoam()) container.append(sessionCard("freeroam", "FreeRoam"));
  else container.append(sessionCard("practice", "Practice"));
  if (isRace()) {
    container.append(sessionCard("qualify", "Qualify"));
    container.append(sessionCard("warmup", "Warmup"));
    container.append(sessionCard("race", "Race"));
  }
  setupMobileCollapsibles();
}

function renderAll() {
  renderServer();
  renderAdvanced();
  renderAssists();
  renderEvent();
  renderCars();
  renderSessions();
}

function renderPreview(result) {
  lastPreview = result;
  const panel = byId("preview");
  panel.innerHTML = "";
  if (!result || result.error) {
    const err = document.createElement("div");
    err.className = "warning-item";
    err.textContent = result && result.error ? result.error : "Validation unavailable";
    panel.append(err);
    return;
  }
  const report = result.report || {};
  const ss = report.server_summary || {};
  const se = report.season_summary || {};
  const grid = document.createElement("div");
  grid.className = "summary-grid";
  const add = (k, v) => {
    if (v == null || v === "") return;
    const kEl = document.createElement("div");
    kEl.className = "k";
    kEl.textContent = k;
    const vEl = document.createElement("div");
    vEl.textContent = v;
    grid.append(kEl, vEl);
  };
  add("Name", ss.server_name);
  if (ss.ports) add("Ports", `${ss.ports.tcp}/${ss.ports.udp} · http ${ss.ports.http}`);
  add("Max players", ss.max_players);
  add("Cars selected", ss.car_count);
  add("Cycle", ss.cycle ? "on" : "off");
  add("Mode", enumLabel(se.game_type));
  add("Track", trackDisplay(se.track));
  add("Weather", enumLabel(se.weather));
  add("Grip", enumLabel(se.initial_grip));
  if (se.freeroam?.freeroam_time_of_day) {
    const t = se.freeroam.freeroam_time_of_day;
    add("Clock", String(t.hour).padStart(2, "0") + ":" + String(t.minute).padStart(2, "0") + " ×" + t.time_multiplier);
    add("Spawn", state.sessions.freeroam.spawn);
    add(
      "Traffic",
      enumLabel(se.freeroam.freeroam_traffic_mode) + " · " + enumLabel(se.freeroam.freeroam_traffic_quantity),
    );
  }
  if (se.race_start_mode) add("Start", enumLabel(se.race_start_mode));
  if (se.durations && Object.hasOwn(se.durations, "practice")) {
    const d = se.durations;
    const duration = (s) => formatSessionTime(s, sessionTimeFormat) + (sessionTimeFormat === "sec" ? "s" : "");
    const parts = [`P ${duration(d.practice)}`];
    if (isRace()) {
      const race = /LAPS/i.test(state.sessions.race.duration_type) ? `${d.race} laps` : duration(d.race);
      parts.push(`Q ${duration(d.qualify)}`, `W ${duration(d.warmup)}`, `R ${race}`);
    }
    add("Durations", parts.join(" · "));
  }
  panel.append(grid);

  const warnings = result.warnings || [];
  const wrap = document.createElement("div");
  wrap.className = "warnings";
  if (!warnings.length) {
    const ok = document.createElement("div");
    ok.className = "ok-badge";
    ok.textContent = "✓ Configuration valid";
    wrap.append(ok);
  } else {
    for (const msg of warnings) {
      const item = document.createElement("div");
      item.className = "warning-item";
      item.textContent = msg;
      wrap.append(item);
    }
  }
  panel.append(wrap);
}

// --- data flow ------------------------------------------------------------------------------

function set(target, key, value) {
  target[key] = value;
  scheduleValidate();
}

function buildForm() {
  return {
    server: state.server,
    event: state.event,
    sessions: state.sessions,
    cars: [...carState.entries()].map(([name, v]) => ({
      name,
      is_selected: v.is_selected,
      ballast: v.ballast,
      restrictor: v.restrictor,
    })),
  };
}

function loadForm(saved) {
  const d = META.defaults;
  state.server = { ...d.server, ...(saved?.server || {}), ...effectivePorts };
  state.event = { show_only_selected: false, ...d.event, ...(saved?.event || {}) };
  state.sessions = {
    practice: { ...d.sessions.practice, ...(saved?.sessions?.practice || {}) },
    qualify: { ...d.sessions.qualify, ...(saved?.sessions?.qualify || {}) },
    warmup: { ...d.sessions.warmup, ...(saved?.sessions?.warmup || {}) },
    freeroam: { ...d.sessions.freeroam, ...(saved?.sessions?.freeroam || {}) },
    race: { ...d.sessions.race, ...(saved?.sessions?.race || {}) },
  };
  if (!state.event.track || !allTracks().some((t) => t.token === state.event.track)) {
    state.event.track = trackList()[0] ? trackList()[0].token : "";
  }
  lastTrackPerMode.clear();
  lastTrackPerMode.set(state.event.type, state.event.track);

  carState.clear();
  const savedCars = new Map((saved?.cars || []).map((c) => [c.name, c]));
  const hasSaved = !!(saved && saved.cars);
  for (const car of META.cars) {
    const sc = savedCars.get(car.internal_name);
    carState.set(car.internal_name, {
      is_selected: hasSaved ? !!(sc && sc.is_selected) : true,
      ballast: sc ? Number(sc.ballast) || 0 : 0,
      restrictor: sc ? Number(sc.restrictor) || 0 : 0,
    });
  }

  carFilters.piMin = Number(META.pi_min.toFixed(1));
  carFilters.piMax = Number(META.pi_max.toFixed(1));
  if (!carFiltersInitialized) {
    Object.assign(carFilters, categoryFilterDefaults(META.categories, META.cars));
    carFiltersInitialized = true;
  }
}

async function refreshCarCatalog() {
  const previous = new Map(carState);
  const hadMods = META.cars.some((car) => car.is_mod);
  META = await api.get("/api/metadata");
  carState.clear();
  for (const car of META.cars) {
    carState.set(
      car.internal_name,
      previous.get(car.internal_name) || { is_selected: false, ballast: 0, restrictor: 0 },
    );
  }
  // Adding or removing a mod updates the catalog itself. Keep existing unsaved selections.
  if (savedForm !== null) {
    const baseline = JSON.parse(savedForm);
    const savedCars = new Map(baseline.cars.map((car) => [car.name, car]));
    baseline.cars = buildForm().cars.map((car) => savedCars.get(car.name) || car);
    savedForm = JSON.stringify(baseline);
  }
  if (!hadMods && META.cars.some((car) => car.is_mod)) carFilters.mods = true;
  carFilters.piMin = Number(META.pi_min.toFixed(1));
  carFilters.piMax = Number(META.pi_max.toFixed(1));
  persistCarWorkspace();
  renderCars();
  runValidate();
}

// --- mods -----------------------------------------------------------------------------------

function updateModControls() {
  const input = byId("mod-file");
  const button = byId("btn-mod-upload");
  input.disabled = modMutationActive;
  button.disabled = modMutationActive || !input.files?.length;
}

function renderMods() {
  const rows = byId("mods-rows");
  rows.replaceChildren();
  if (!MODS.mods.length) {
    const empty = document.createElement("div");
    empty.className = "mods-empty";
    empty.textContent = "No mods installed yet.";
    rows.append(empty);
  }

  for (const mod of MODS.mods) {
    const row = document.createElement("div");
    row.className = "mods-row";
    row.setAttribute("role", "row");

    const file = document.createElement("div");
    file.className = "mod-file";
    file.textContent = mod.filename;
    file.title = mod.filename;

    const cars = document.createElement("div");
    cars.className = "mod-cars";
    cars.textContent = mod.cars.map((car) => car.display_name).join(", ") || "—";
    cars.title = cars.textContent;

    const variants = document.createElement("div");
    variants.className = "mod-variants";
    variants.textContent = String(mod.variant_count || 0);
    variants.title = (mod.preset_ids || []).join("\n");

    const size = document.createElement("div");
    size.className = "mod-size";
    size.textContent = formatBytes(mod.size);

    const status = document.createElement("div");
    status.className = "mod-state";
    const statusBadge = document.createElement("span");
    statusBadge.className = `mod-status ${mod.status}`;
    statusBadge.textContent = mod.status === "ready" ? "Ready" : mod.status === "conflict" ? "Conflict" : "Invalid";
    statusBadge.title = mod.error || (mod.preset_ids || []).join("\n");
    status.append(statusBadge);

    const actions = document.createElement("div");
    actions.className = "mod-actions";
    const deleteButton = document.createElement("md-icon-button");
    deleteButton.disabled = modMutationActive;
    deleteButton.setAttribute("aria-label", `Delete ${mod.filename}`);
    deleteButton.title = `Delete ${mod.filename}`;
    const deleteIcon = document.createElement("md-icon");
    deleteIcon.textContent = "delete";
    deleteButton.append(deleteIcon);
    deleteButton.addEventListener("click", () => deleteMod(mod.filename));
    actions.append(deleteButton);

    row.append(file, cars, variants, size, status, actions);
    rows.append(row);
  }

  byId("mods-summary").textContent =
    `${MODS.mods.length} mod${MODS.mods.length === 1 ? "" : "s"} · ${formatBytes(MODS.total_size)}`;
  updateModControls();
}

async function refreshMods() {
  try {
    const result = await api.get("/api/mods");
    if (result.error) throw new Error(result.error);
    MODS = result;
    renderMods();
  } catch (error) {
    byId("mods-summary").textContent = `Could not load mods: ${error}`;
  }
}

class ModUploadError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
    this.uploadId = "";
    this.confirmedOffset = 0;
    this.totalSize = 0;
    this.sessionAvailable = false;
  }
}

function parseUploadResponse(responseText) {
  try {
    return JSON.parse(responseText || "{}");
  } catch {
    return {};
  }
}

function setModUploadProgress(offset, total, label) {
  const percent = uploadPercent(offset, total);
  byId("mod-upload-progress").classList.remove("hidden");
  byId("mod-upload-progress-bar").style.width = `${percent}%`;
  byId("mod-upload-label").classList.remove("error");
  byId("mod-upload-label").textContent = label || `Uploading… ${percent}%`;
  return percent;
}

function showModUploadError(message, keepProgress = false) {
  if (!keepProgress) byId("mod-upload-progress").classList.add("hidden");
  byId("mod-upload-label").classList.add("error");
  byId("mod-upload-label").textContent = message;
}

function clearModUploadStatus() {
  byId("mod-upload-progress").classList.add("hidden");
  byId("mod-upload-progress-bar").style.width = "0";
  byId("mod-upload-label").classList.remove("error");
  byId("mod-upload-label").textContent = "";
}

async function startModUpload(file) {
  let response;
  try {
    response = await fetch("/api/mods/upload/start", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ filename: file.name, size: file.size, last_modified: file.lastModified }),
    });
  } catch {
    throw new ModUploadError("network error");
  }
  const body = parseUploadResponse(await response.text());
  if (!response.ok) throw new ModUploadError(body.error || `HTTP ${response.status}`, response.status);
  return body;
}

function uploadModChunk(file, session, offset) {
  return new Promise((resolve, reject) => {
    const end = Math.min(offset + session.chunk_size, file.size);
    const chunk = file.slice(offset, end);
    const request = new XMLHttpRequest();
    request.open("POST", `/api/mods/upload/chunk?upload_id=${encodeURIComponent(session.upload_id)}&offset=${offset}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.addEventListener("progress", (event) => {
      if (!event.lengthComputable) return;
      setModUploadProgress(offset + event.loaded, file.size);
    });
    request.upload.addEventListener("load", () => {
      if (end === file.size) setModUploadProgress(file.size, file.size, "Checking mod…");
    });
    request.addEventListener("load", () => {
      const body = parseUploadResponse(request.responseText);
      if (request.status >= 200 && request.status < 300) resolve(body);
      else if (request.status === 413) reject(new ModUploadError(MOD_UPLOAD_PROXY_LIMIT_MESSAGE, 413));
      else reject(new ModUploadError(body.error || `HTTP ${request.status}`, request.status));
    });
    request.addEventListener("error", () => reject(new ModUploadError("network error")));
    request.addEventListener("abort", () => reject(new ModUploadError("upload aborted")));
    request.send(chunk);
  });
}

async function confirmedModUploadOffset(uploadId, fallback) {
  try {
    const response = await fetch(`/api/mods/upload/status?upload_id=${encodeURIComponent(uploadId)}`, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) return { offset: fallback, available: false };
    const body = parseUploadResponse(await response.text());
    return {
      offset: Number.isSafeInteger(body.offset) ? body.offset : fallback,
      available: Number.isSafeInteger(body.offset),
    };
  } catch {
    return { offset: fallback, available: false };
  }
}

async function uploadModRequest(file) {
  const session = await startModUpload(file);
  if (session.complete) return session;
  let offset = Number(session.offset) || 0;
  const resumed = offset > 0;
  const percent = setModUploadProgress(offset, file.size);
  if (resumed) byId("mod-upload-label").textContent = `Resuming upload at ${percent}%…`;

  while (offset < file.size) {
    try {
      const result = await uploadModChunk(file, session, offset);
      const nextOffset = Number(result.offset);
      if (!Number.isSafeInteger(nextOffset) || nextOffset <= offset || nextOffset > file.size) {
        throw new ModUploadError("server returned an invalid upload offset");
      }
      offset = nextOffset;
      if (result.complete) return result;
      setModUploadProgress(offset, file.size);
    } catch (error) {
      const failure = error instanceof ModUploadError ? error : new ModUploadError(String(error));
      failure.uploadId = session.upload_id;
      const status = await confirmedModUploadOffset(session.upload_id, offset);
      failure.confirmedOffset = status.offset;
      failure.sessionAvailable = status.available;
      failure.totalSize = file.size;
      throw failure;
    }
  }
  throw new ModUploadError("upload ended before the mod was installed");
}

async function modServerIsRunning() {
  try {
    const status = await api.get("/api/server/status");
    MODS.running = !!status.running;
  } catch {
    // Keep the latest known status; the mutation endpoint still performs its own check.
  }
  return MODS.running;
}

async function stopServerForModChange() {
  if (!MODS.running) return true;
  let result;
  try {
    result = await api.post("/api/server/stop");
  } catch (error) {
    toast(`Could not stop server: ${error.message || error}`);
    return false;
  }
  if (!result.ok) {
    toast(`Could not stop server: ${result.error || result.stderr || "unknown error"}`);
    return false;
  }
  MODS.running = false;
  renderMods();
  toast("Server stopped.");
  refreshStatus();
  refreshLiveSoon();
  return true;
}

async function uploadMod() {
  const input = byId("mod-file");
  const file = input.files?.[0];
  if (!file || modMutationActive) return;
  modMutationActive = true;
  let keepUploadStatus = false;
  updateModControls();
  renderMods();
  try {
    const serverRunning = await modServerIsRunning();
    if (
      serverRunning &&
      !(await confirmDialog(
        `The game server is currently running and must be stopped to install ${file.name}. Stop it now and continue? Connected players will be disconnected.`,
        "Stop server and install mod",
      ))
    ) {
      return;
    }
    if (!(await stopServerForModChange())) return;
    clearModUploadStatus();
    setModUploadProgress(0, file.size);
    await uploadModRequest(file);
    toast(`${file.name} installed`);
    input.value = "";
    byId("mod-file-name").textContent = "Choose a .kspkg file…";
    await refreshMods();
    await refreshCarCatalog();
  } catch (error) {
    await refreshMods();
    const installed = MODS.mods.some((mod) => mod.filename.toLowerCase() === file.name.toLowerCase());
    if (installed) {
      toast(`${file.name} installed`);
      input.value = "";
      byId("mod-file-name").textContent = "Choose a .kspkg file…";
      await refreshCarCatalog();
    } else {
      const status = Number(error.status) || 0;
      const confirmed = Number(error.confirmedOffset) || 0;
      const total = Number(error.totalSize) || file.size;
      const resumableMessage = resumableUploadError(status, confirmed, total, error.sessionAvailable);
      if (status === 413) {
        setModUploadProgress(confirmed, total);
        showModUploadError(resumableMessage, true);
        keepUploadStatus = true;
      } else if (resumableMessage && error.uploadId) {
        setModUploadProgress(confirmed, total);
        showModUploadError(resumableMessage, true);
        keepUploadStatus = true;
      } else {
        showModUploadError(`Install failed: ${error.message || error}`);
        keepUploadStatus = true;
      }
      toast(`Install failed: ${error.message || error}`);
    }
  } finally {
    modMutationActive = false;
    if (!keepUploadStatus) clearModUploadStatus();
    updateModControls();
    renderMods();
  }
}

async function deleteMod(filename) {
  if (modMutationActive) return;
  modMutationActive = true;
  renderMods();
  const serverRunning = await modServerIsRunning();
  const message = serverRunning
    ? `The game server is currently running and must be stopped to delete ${filename}. Stop the server and delete the mod? Connected players will be disconnected.`
    : `Delete ${filename}? Its vehicle variants will be removed from the active configuration automatically.`;
  if (!(await confirmDialog(message, serverRunning ? "Stop server and delete mod" : "Delete mod"))) {
    modMutationActive = false;
    renderMods();
    return;
  }

  try {
    if (!(await stopServerForModChange())) return;
    const result = await api.post("/api/mods/delete", { filename });
    if (result.error) {
      toast(`Delete failed: ${result.error}`);
      return;
    }
    const removed = result.deselected?.length || 0;
    toast(
      removed
        ? `${filename} deleted · ${removed} variant${removed === 1 ? "" : "s"} removed from configuration`
        : `${filename} deleted`,
    );
    await refreshMods();
    await refreshCarCatalog();
  } finally {
    modMutationActive = false;
    renderMods();
  }
}

function scheduleValidate() {
  syncSaveButtons();
  clearTimeout(validateTimer);
  validateTimer = setTimeout(runValidate, 350);
}

async function runValidate() {
  syncSaveButtons();
  try {
    const result = await api.post("/api/validate", { form: buildForm() });
    renderPreview(result);
  } catch (err) {
    renderPreview({ error: String(err) });
  }
}

// --- configuration profiles (Profiles tab) --------------------------------------------------

let PROFILES = [];

async function loadProfiles() {
  try {
    const data = await api.get("/api/configs");
    PROFILES = data.profiles || [];
  } catch {
    PROFILES = [];
  }
  renderProfiles();
}

function renderProfiles() {
  const list = byId("profiles-list");
  if (!list) return;
  list.innerHTML = "";
  if (!PROFILES.length) {
    const empty = document.createElement("div");
    empty.className = "profiles-empty";
    empty.textContent = "No saved profiles yet.";
    list.append(empty);
    return;
  }
  for (const profile of PROFILES) {
    const row = document.createElement("div");
    row.className = "profile-row";

    const info = document.createElement("div");
    info.className = "profile-info";
    const name = document.createElement("div");
    name.className = "profile-name";
    name.textContent = profile.name;
    const meta = document.createElement("div");
    meta.className = "profile-meta";
    const parts = [];
    if (profile.server_name) parts.push(profile.server_name);
    if (profile.mode) parts.push(enumLabel(profile.mode));
    if (profile.track) parts.push(trackDisplay(profile.track));
    meta.textContent = parts.join(" · ");
    info.append(name, meta);

    const actions = document.createElement("div");
    actions.className = "profile-actions";
    const loadBtn = document.createElement("md-text-button");
    loadBtn.textContent = "Load";
    loadBtn.addEventListener("click", () => applyProfile(profile.name));
    const delBtn = document.createElement("md-icon-button");
    delBtn.setAttribute("aria-label", `Delete ${profile.name}`);
    const delIcon = document.createElement("md-icon");
    delIcon.textContent = "delete";
    delBtn.append(delIcon);
    delBtn.addEventListener("click", () => deleteProfile(profile.name));
    actions.append(loadBtn, delBtn);

    row.append(info, actions);
    list.append(row);
  }
}

async function applyProfile(name) {
  let res;
  try {
    res = await api.get(`/api/configs/get?name=${encodeURIComponent(name)}`);
  } catch (err) {
    toast("Load failed: " + err);
    return;
  }
  if (!res || res.error || !res.form) {
    toast("Load failed: " + (res && res.error ? res.error : "unknown"));
    return;
  }
  loadForm(res.form);
  persistCarWorkspace();
  renderAll();
  runValidate();
  setActiveView("config");
  toast(`Loaded profile "${name}" — review, then Save & Apply`);
}

async function saveProfile() {
  const field = byId("profile-name");
  const name = (field.value || "").trim();
  if (!name) {
    toast("Enter a profile name first.");
    return;
  }
  const res = await api.post("/api/configs/save", { name, form: buildForm() });
  if (!res.ok) {
    toast("Save failed: " + (res.error || "unknown"));
    return;
  }
  const warned = res.warnings && res.warnings.length ? ` (${res.warnings.length} warning(s))` : "";
  toast(`Profile "${res.name}" saved` + warned);
  field.value = "";
  loadProfiles();
}

async function deleteProfile(name) {
  if (!name) return;
  if (!(await confirmDialog(`Delete profile "${name}"?`, "Delete profile"))) return;
  const res = await api.post("/api/configs/delete", { name });
  if (!res.ok) {
    toast("Delete failed: " + (res.error || "unknown"));
    return;
  }
  toast(`Profile "${name}" deleted`);
  loadProfiles();
}

// --- configuration source -------------------------------------------------------------------

function updateConfigSource(info = {}) {
  if (info.config_source) configSource = info.config_source;
  configSourceWarning = info.source_warning || "";
  configSourceSwitchAvailable = !!info.source_switch_available;
  const chip = byId("config-priority");
  const icon = byId("config-priority-icon");
  const value = byId("config-priority-value");
  const sourceLabel = configSource === "dashboard" ? "Dashboard" : "ENV";
  const targetLabel = configSource === "dashboard" ? "ENV" : "Dashboard";
  chip.classList.toggle("hidden", !configSourceWarning && !configSourceSwitchAvailable);
  chip.classList.toggle("warning", !!configSourceWarning);
  if (configSourceWarning) {
    icon.textContent = "!";
    value.textContent = "Warning";
    chip.title = configSourceWarning;
    chip.setAttribute("aria-label", `Configuration warning: ${configSourceWarning}`);
  } else {
    icon.textContent = "⇄";
    value.textContent = sourceLabel;
    chip.title = `Configuration priority: ${sourceLabel}. Click to use ${targetLabel}.`;
    chip.setAttribute("aria-label", chip.title);
  }
}

async function reloadEffectiveConfig() {
  const cfg = await api.get("/api/config");
  clearCarWorkspace();
  activeConfigPath = cfg.config_path || "";
  effectivePorts = gamePorts(cfg.form);
  loadForm(cfg.form);
  persistCarWorkspace();
  byId("config-path").textContent = cfg.config_path || "—";
  updateConfigSource(cfg);
  renderAll();
  savedForm = JSON.stringify(buildForm());
  runValidate();
}

async function switchConfigSource() {
  const chip = byId("config-priority");
  if (!configSourceSwitchAvailable) {
    if (configSourceWarning) toast(configSourceWarning);
    return;
  }
  const target = configSource === "dashboard" ? "env" : "dashboard";
  const message =
    target === "env"
      ? "Use ENV priority? Your saved Dashboard configuration will be kept. A running server will restart."
      : "Use the saved Dashboard configuration? A running server will restart.";
  const action = target === "env" ? "Use ENV priority" : "Use Dashboard config";
  if (!(await confirmDialog(message, "Change configuration priority", action))) return;
  chip.disabled = true;
  try {
    const result = await api.post("/api/config/source", { source: target });
    if (result.error) {
      toast("Priority change failed: " + result.error);
      return;
    }
    await reloadEffectiveConfig();
    toast(result.restarted ? "Priority changed — server restarting." : "Configuration priority changed.");
    refreshStatus();
    refreshLogsSoon();
    refreshLiveSoon();
  } catch (error) {
    toast("Priority change failed: " + (error?.message || "network error"));
  } finally {
    chip.disabled = false;
  }
}

// --- server control + status ----------------------------------------------------------------

function statusLabel(s) {
  return (
    {
      running: "Running",
      stopped: "Stopped",
      missing: "Not created",
      "docker-missing": "Docker not found",
      error: "Error",
    }[s.state] || "Unknown"
  );
}

let serverStatus = {};
let submittingUpdate = false;
let statusRequest = 0;
let statusTimer;
let savedForm = null;
let saving = false;

function updatingGame() {
  return submittingUpdate || serverStatus.update?.state === "updating";
}

function syncSaveButtons() {
  const invalid = !!invalidSessionTime();
  byId("btn-profile-save").disabled = invalid;
  const clean = invalid || saving || savedForm === null || JSON.stringify(buildForm()) === savedForm;
  byId("btn-save").disabled = clean;
  byId("btn-save-apply").disabled = clean || updatingGame();
}

function renderServerControls() {
  const update = serverStatus.update || {};
  const busy = updatingGame();
  const button = byId("btn-game-update");
  button.disabled = busy || update.state !== "available";
  button.classList.toggle("updating", busy);
  button.setAttribute("aria-busy", String(busy));
  button.title = busy
    ? "Updating the game server…"
    : {
        checking: "Checking Steam for updates.",
        available: `Update the game server to Steam build ${update.latest}.`,
        current: `Installed Steam build ${update.installed} is current.`,
      }[update.state] || "Steam build could not be verified.";
  const message = byId("update-message");
  const error = busy ? "" : update.error || "";
  message.hidden = !error;
  if (message.textContent !== error) message.textContent = error;
  byId("status-chip").className = "status-chip " + (serverStatus.state || "unknown");
  byId("status-text").textContent = busy ? "Updating…" : statusLabel(serverStatus);
  for (const id of ["btn-start", "btn-stop", "btn-restart"]) byId(id).disabled = busy;
  syncSaveButtons();
}

async function doGameUpdate() {
  const { running, update } = serverStatus;
  if (updatingGame() || update?.state !== "available") return;
  if (
    running &&
    !(await confirmRestart(
      `Steam build ${update.installed} → ${update.latest}. The server will restart after the update.`,
      "Update game server?",
      "Update",
    ))
  )
    return;
  submittingUpdate = true;
  renderServerControls();
  try {
    const result = await api.post("/api/server/update", { allow_stop: running });
    if (result.ok) {
      // Keep the spinner until a poll observes the outcome, even for very fast updates.
      serverStatus = { ...serverStatus, update: { ...update, state: "updating" } };
    } else {
      toast(result.error || "Could not start the update.");
    }
  } catch {
    toast("Could not reach the dashboard. Check the connection and try again.");
  } finally {
    submittingUpdate = false;
    await refreshStatus();
  }
}

async function refreshStatus() {
  clearTimeout(statusTimer);
  const request = ++statusRequest;
  try {
    const s = await api.get("/api/server/status");
    if (request !== statusRequest) return;
    if (serverStatus.update?.state === "updating" && s.update?.state === "current" && !s.update.error) {
      toast("Game server updated.");
    }
    serverStatus = s;
    if (activeView === "mods" && MODS.running !== !!s.running) refreshMods();
  } catch {
    if (request !== statusRequest) return;
    serverStatus = serverStatus.update?.state === "updating" ? { update: serverStatus.update } : {};
  }
  renderServerControls();
  statusTimer = setTimeout(refreshStatus, updatingGame() ? 1000 : 6000);
}

async function doStart() {
  const r = await api.post("/api/server/start");
  toast(r.ok ? "Server starting…" : "Start failed: " + (r.error || r.stderr || ""));
  refreshStatus();
  refreshLogsSoon();
  refreshLiveSoon();
}

async function doStop() {
  if (!(await confirmDialog("Stop the server? Connected players will be disconnected.", "Stop server"))) return;
  const r = await api.post("/api/server/stop");
  toast(r.ok ? "Server stopped." : "Stop failed: " + (r.error || r.stderr || ""));
  refreshStatus();
  refreshLiveSoon();
}

async function doRestart() {
  if (!(await confirmRestart("Restart the server?", "Restart server"))) return;
  const r = await api.post("/api/server/restart");
  toast(r.ok ? "Restarting…" : "Restart failed: " + (r.error || r.stderr || ""));
  refreshStatus();
  refreshLogsSoon();
  refreshLiveSoon();
}

async function saveConfiguration(apply) {
  if (saving || (apply && updatingGame())) return;
  const snapshot = JSON.stringify(buildForm());
  if (snapshot === savedForm) return;
  saving = true;
  syncSaveButtons();
  try {
    const form = JSON.parse(snapshot);
    const result = apply ? await applyForm(form) : await api.post("/api/save", { form });
    if (!result) return;
    if (!result.ok || result.error) {
      toast((apply ? "Apply failed: " : "Save failed: ") + (result.error || "Try again."));
      return;
    }
    savedForm = snapshot;
    activeConfigPath = result.path || activeConfigPath;
    persistCarWorkspace();
    renderPreview(result);
    updateConfigSource(result);
    if (apply) {
      toast(result.restarted ? "Applied — server restarting." : "Applied. Dashboard priority is active.");
      refreshStatus();
      refreshLogsSoon();
      refreshLiveSoon();
    } else {
      toast("Saved to " + result.path);
    }
  } catch {
    toast("Could not save the configuration. Check the connection and try again.");
  } finally {
    saving = false;
    syncSaveButtons();
  }
}

async function applyForm(form) {
  const validation = await api.post("/api/validate", { form });
  if (validation.error) {
    toast("Validation failed: " + validation.error);
    return;
  }
  renderPreview(validation);
  const conflicts = validation.env_conflicts || [];
  const message = conflicts.length
    ? `Environment variables conflict with this configuration: ${conflicts.join(", ")}. Save & Apply will use the Dashboard values. We recommend removing these variables from your deployment.`
    : "Save this configuration and use Dashboard priority? A running server will restart.";
  if (!(await confirmRestart(message, "Save & Apply", "Save & Apply"))) return;
  return api.post("/api/server/apply", { form });
}

// --- live session ---------------------------------------------------------------------------

function liveMetric(className, label, value) {
  const cell = document.createElement("span");
  cell.className = className;
  const mobileLabel = document.createElement("span");
  mobileLabel.className = "live-mobile-label";
  mobileLabel.textContent = label;
  const content = document.createElement("span");
  content.textContent = value;
  cell.append(mobileLabel, content);
  return { cell, content };
}

function renderLiveDriver(driver, fastest) {
  const row = document.createElement("div");
  row.className = "live-driver-row";
  row.setAttribute("role", "row");

  const number = document.createElement("span");
  number.className = "live-number";
  number.textContent = driver.number ?? "—";

  const name = document.createElement("span");
  name.className = "live-driver-name";
  name.textContent = driver.name || "Unknown driver";
  name.title = name.textContent;

  const car = document.createElement("span");
  car.className = "live-car";
  car.textContent = liveCarDisplayName(META.cars, driver.car);
  car.title = driver.car || car.textContent;

  const laps = liveMetric("live-laps", "Laps", String(driver.laps || 0));
  const best = liveMetric("live-best", "Best", formatLapTime(driver.best_lap_ms));
  const delta = formatLapDelta(driver.best_lap_ms, fastest);
  if (Number.isFinite(fastest) && driver.best_lap_ms === fastest) best.cell.classList.add("live-fastest");
  if (delta) {
    const deltaLabel = document.createElement("small");
    deltaLabel.className = "live-delta";
    deltaLabel.textContent = delta;
    best.cell.append(deltaLabel);
  }
  const last = liveMetric("live-last", "Last", formatLapTime(driver.last_lap_ms));
  if (driver.last_lap_valid === false) {
    const invalid = document.createElement("small");
    invalid.className = "live-invalid";
    invalid.textContent = "Invalid";
    last.cell.append(invalid);
  }

  row.append(number, name, car, laps.cell, best.cell, last.cell);
  return row;
}

function showLiveMessage(message, error = false) {
  const panel = byId("live-message");
  panel.textContent = message;
  panel.classList.remove("hidden");
  panel.classList.toggle("error", error);
}

function renderLive(data) {
  const drivers = Array.isArray(data.drivers) ? data.drivers : [];
  byId("live-connected").textContent = String(connectedDriverCount(data));
  byId("live-slots").textContent = String(state.server.max_players ?? "—");
  byId("live-updated").textContent = `Updated ${new Date().toLocaleTimeString()}`;

  const list = byId("live-drivers");
  const rows = byId("live-driver-rows");
  if (!data.running) {
    rows.replaceChildren();
    list.classList.add("hidden");
    showLiveMessage("Server is stopped.");
    return;
  }
  if (!drivers.length) {
    rows.replaceChildren();
    list.classList.add("hidden");
    showLiveMessage("No drivers connected.");
    return;
  }

  const fastest = drivers.reduce(
    (best, driver) =>
      Number.isFinite(driver.best_lap_ms) && (best == null || driver.best_lap_ms < best) ? driver.best_lap_ms : best,
    null,
  );
  rows.replaceChildren(...drivers.map((driver) => renderLiveDriver(driver, fastest)));
  byId("live-message").classList.add("hidden");
  list.classList.remove("hidden");
}

async function refreshLive() {
  if (liveRequestPending) return;
  liveRequestPending = true;
  try {
    const data = await api.get("/api/server/live");
    if (typeof data?.running !== "boolean" || !Array.isArray(data.drivers)) throw new Error("invalid live response");
    renderLive(data);
  } catch {
    showLiveMessage("Live data temporarily unavailable. Retrying…", true);
  } finally {
    liveRequestPending = false;
  }
}

function startLivePolling() {
  clearInterval(liveTimer);
  refreshLive();
  liveTimer = setInterval(refreshLive, 4000);
}

function stopLivePolling() {
  clearInterval(liveTimer);
  liveTimer = null;
}

function refreshLiveSoon() {
  setTimeout(() => {
    if (activeView === "live") refreshLive();
  }, 500);
}

async function refreshLogs() {
  try {
    const r = await api.get(`/api/server/logs?tail=${encodeURIComponent(readLogTail())}`);
    const lines = r.lines || "";
    byId("logs-output").textContent = lines || r.error || r.message || "(no output)";
  } catch (err) {
    byId("logs-output").textContent = String(err);
  }
}

function refreshLogsSoon() {
  setTimeout(() => {
    if (activeView === "logs") refreshLogs();
  }, 1500);
}

function startLogPolling() {
  clearInterval(logsTimer);
  refreshLogs();
  logsTimer = setInterval(refreshLogs, 4000);
}

function stopLogPolling() {
  clearInterval(logsTimer);
  logsTimer = null;
}

const VIEW_INDEX = { config: 0, mods: 1, live: 2, logs: 3, profiles: 4 };

function setActiveView(view) {
  activeView = view;
  byId("session-time-format").classList.toggle("hidden", view !== "config");
  byId("config-view").classList.toggle("hidden", view !== "config");
  byId("mods-view").classList.toggle("hidden", view !== "mods");
  byId("live-view").classList.toggle("hidden", view !== "live");
  byId("logs-view").classList.toggle("hidden", view !== "logs");
  byId("profiles-view").classList.toggle("hidden", view !== "profiles");
  byId("tab-config").active = view === "config";
  byId("tab-mods").active = view === "mods";
  byId("tab-live").active = view === "live";
  byId("tab-logs").active = view === "logs";
  byId("tab-profiles").active = view === "profiles";
  byId("main-tabs").activeTabIndex = VIEW_INDEX[view] ?? 0;
  if (view === "logs") startLogPolling();
  else stopLogPolling();
  if (view === "live") startLivePolling();
  else stopLivePolling();
  if (view === "profiles") loadProfiles();
  if (view === "mods") refreshMods();
}

function normalizeLogTail(value) {
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed < 1) return LOG_TAIL_DEFAULT;
  return Math.min(parsed, LOG_TAIL_MAX);
}

function readLogTail() {
  const preset = byId("log-tail-preset").value;
  if (preset === "custom") return normalizeLogTail(byId("log-tail-custom").value);
  return normalizeLogTail(preset);
}

function handleLogTailPreset() {
  const preset = byId("log-tail-preset").value;
  const custom = byId("log-tail-custom");
  if (preset !== "custom") custom.value = preset;
  custom.classList.toggle("hidden", preset !== "custom");
  scheduleLogRefresh();
}

function scheduleLogRefresh() {
  clearTimeout(logTailTimer);
  if (activeView !== "logs") return;
  logTailTimer = setTimeout(refreshLogs, 250);
}

async function copyLogs() {
  const text = byId("logs-output").textContent || "";
  if (!text.trim()) {
    toast("No logs to copy.");
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    toast("Logs copied.");
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.className = "clipboard-fallback";
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
    toast("Logs copied.");
  }
}

function downloadLogs() {
  const text = byId("logs-output").textContent || "";
  if (!text.trim()) {
    toast("No logs to download.");
    return;
  }
  const blob = new Blob([text.endsWith("\n") ? text : `${text}\n`], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  link.href = url;
  link.download = `acevo-server-${stamp}.log`;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  toast("Logs downloaded.");
}

// --- theme ----------------------------------------------------------------------------------

function setTheme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  localStorage.setItem("acevo-theme", dark ? "dark" : "light");
  const sw = byId("theme-switch");
  if (sw) sw.selected = dark;
}

function applyInitialTheme() {
  const saved = localStorage.getItem("acevo-theme");
  const dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  setTheme(dark);
}

// --- init -----------------------------------------------------------------------------------

function wireControls() {
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hideGamePortHelp();
  });
  wireEventTabs();
  const formatControl = byId("session-time-format");
  formatControl.querySelector('[value="sec"]').checked = true;
  formatControl.addEventListener("change", (event) => {
    const invalid = invalidSessionTime();
    if (invalid) {
      formatControl.querySelector(`[value="${sessionTimeFormat}"]`).checked = true;
      invalid.focus();
      return;
    }
    sessionTimeFormat = event.target.value;
    renderSessions();
    if (lastPreview) renderPreview(lastPreview);
  });
  byId("btn-start").addEventListener("click", doStart);
  byId("btn-stop").addEventListener("click", doStop);
  byId("btn-restart").addEventListener("click", doRestart);
  byId("btn-game-update").addEventListener("click", doGameUpdate);
  byId("btn-save").addEventListener("click", () => saveConfiguration(false));
  byId("btn-save-apply").addEventListener("click", () => saveConfiguration(true));
  byId("config-priority").addEventListener("click", switchConfigSource);
  byId("btn-profile-save").addEventListener("click", saveProfile);
  byId("tab-config").addEventListener("click", () => setActiveView("config"));
  byId("tab-mods").addEventListener("click", () => setActiveView("mods"));
  byId("tab-live").addEventListener("click", () => setActiveView("live"));
  byId("tab-logs").addEventListener("click", () => setActiveView("logs"));
  byId("tab-profiles").addEventListener("click", () => setActiveView("profiles"));
  byId("log-tail-preset").addEventListener("change", handleLogTailPreset);
  byId("log-tail-custom").addEventListener("input", scheduleLogRefresh);
  byId("btn-log-refresh").addEventListener("click", refreshLogs);
  byId("btn-copy-logs").addEventListener("click", copyLogs);
  byId("btn-download-logs").addEventListener("click", downloadLogs);
  byId("mod-file").addEventListener("change", () => {
    const file = byId("mod-file").files?.[0];
    byId("mod-file-name").textContent = file ? file.name : "Choose a .kspkg file…";
    clearModUploadStatus();
    updateModControls();
  });
  byId("btn-mod-upload").addEventListener("click", uploadMod);
  byId("theme-switch").addEventListener("change", (e) => setTheme(e.target.selected));
  mobileLayoutQuery.addEventListener("change", syncMobileCollapsibles);
}

async function init() {
  applyInitialTheme();
  META = await api.get("/api/metadata");
  let cfg = { form: null, config_path: "" };
  try {
    cfg = await api.get("/api/config");
  } catch {
    /* no saved config yet */
  }
  activeConfigPath = cfg.config_path || "";
  effectivePorts = gamePorts(cfg.form);
  loadForm(cfg.form);
  byId("config-path").textContent = cfg.config_path || "—";
  updateConfigSource(cfg);

  renderAll();
  savedForm = JSON.stringify(buildForm());
  if (restoreCarWorkspace(activeConfigPath)) renderCars();
  wireControls();
  bindDiscordSettings((changes) => api.post("/api/discord", changes));
  setActiveView("config");

  runValidate();
  api.post("/api/server/update/check").then(refreshStatus, refreshStatus);
}

init();
