/* ==========================================================================
   Router — hash navigation with an unsaved-settings guard
   ========================================================================== */

import { store } from "./store.js";
import { clear, confirmDialog, emptyState } from "./ui.js";
import { mount as mountCanvas } from "./pages/canvas.js";
import { mount as mountOverview } from "./pages/overview.js";
import { mount as mountLife } from "./pages/life.js";
import { mount as mountSettings } from "./pages/settings.js";

export const PAGE_LABELS = {
  canvas: "生活画卷",
  overview: "概览",
  life: "生活",
  settings: "设置",
};

const PAGES = {
  canvas: mountCanvas,
  overview: mountOverview,
  life: mountLife,
  settings: mountSettings,
};

let current = null;
let dispose = null;
let outlet = null;
let onRoute = null;

function parseRoute() {
  const raw = location.hash.replace(/^#\/?/, "").split("?")[0];
  return raw && PAGES[raw] ? raw : "canvas";
}

async function navigate() {
  const next = parseRoute();

  if (next === current) return;

  if (current === "settings" && store.get("settingsDirty")) {
    const ok = await confirmDialog({
      title: "还有未保存的修改",
      body: "设置页的改动还没有保存，离开后这些修改会丢失。",
      confirm: "放弃修改并离开",
      danger: true,
      iconName: "alert",
    });
    if (!ok) {
      history.replaceState(null, "", "#/settings");
      return;
    }
    store.set({ settingsDirty: false });
  }

  if (typeof dispose === "function") {
    try {
      dispose();
    } catch (error) {
      console.error("page unmount failed", error);
    }
  }
  dispose = null;
  current = next;
  store.set({ route: next });
  document.documentElement.classList.remove("is-reading");

  clear(outlet);
  if (!location.hash) history.replaceState(null, "", "#/canvas");
  window.scrollTo({ top: 0, behavior: "auto" });
  onRoute?.(next);

  try {
    const result = PAGES[next](outlet);
    if (typeof result === "function") dispose = result;
  } catch (error) {
    console.error(error);
    clear(outlet);
    outlet.append(
      emptyState({
        title: "这一页没有展开",
        body: error?.message || "页面加载失败，请刷新后重试。",
        iconName: "alert",
      })
    );
  }
}

export function createRouter(viewOutlet, options = {}) {
  outlet = viewOutlet;
  onRoute = options.onRoute || null;
  window.addEventListener("hashchange", () => {
    navigate();
  });
  navigate();
  return {
    goto(route) {
      location.hash = `#/${route}`;
    },
  };
}
