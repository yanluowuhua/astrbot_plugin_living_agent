/* ==========================================================================
   Store — tiny observable state shared by shell and pages
   ========================================================================== */

const state = {
  route: "canvas",
  date: null,
  theme: "light",
  bridge: null,
  api: null,
  ctx: null,
  busy: {},
  settingsDirty: false,
  live: {
    status: "loading",
    running: null,
    dryRun: null,
    mood: "",
    location: "",
    personaName: "",
    nextPulseAt: 0,
  },
};

const watchers = new Map();

function notify(key) {
  const set = watchers.get(key);
  if (!set) return;
  for (const fn of [...set]) {
    try {
      fn(state[key], state);
    } catch (error) {
      console.error("store watcher failed", error);
    }
  }
}

export const store = {
  get(key) {
    return key == null ? state : state[key];
  },

  set(patch) {
    for (const [key, value] of Object.entries(patch)) {
      if (Object.is(state[key], value)) continue;
      state[key] = value;
      notify(key);
    }
  },

  watch(key, fn) {
    if (!watchers.has(key)) watchers.set(key, new Set());
    watchers.get(key).add(fn);
    return () => watchers.get(key)?.delete(fn);
  },

  setBusy(key, on) {
    if (Boolean(state.busy[key]) === Boolean(on)) return;
    state.busy = { ...state.busy, [key]: Boolean(on) };
    notify("busy");
  },

  isBusy(key) {
    return Boolean(state.busy[key]);
  },

  setTheme(theme) {
    state.theme = theme;
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    notify("theme");
  },
};
