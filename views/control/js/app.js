/* ==========================================================================
   App shell — brand, navigation, live status, theme, router
   ========================================================================== */

import { applyHostTheme, resolveBridge, watchHostTheme } from "./bridge.js";
import { SPRIG_SVG } from "./art.js";
import { createApi } from "./api.js";
import { loadActionRegistry } from "./actions.js";
import { store } from "./store.js";
import { createRouter, PAGE_LABELS } from "./router.js";
import { moodMeta, relativeMinutes, timeHM } from "./format.js";
import { clear, el, icon, toast } from "./ui.js";

const NAV = [
  { key: "canvas", label: "画卷", icon: "scroll" },
  { key: "overview", label: "概览", icon: "compass" },
  { key: "life", label: "生活", icon: "leaf" },
  { key: "settings", label: "设置", icon: "sliders" },
];

const BRAND_SVG = `
<svg viewBox="0 0 32 32" fill="none" aria-hidden="true" focusable="false">
  <circle cx="16" cy="12.4" r="5.1" fill="currentColor" opacity=".92"/>
  <path d="M3.6 21.6c4.1-2.6 8.3-2.6 12.4 0s8.3 2.6 12.4 0" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
  <path d="M3.6 26c4.1-2.6 8.3-2.6 12.4 0s8.3 2.6 12.4 0" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" opacity=".55"/>
</svg>`;

async function boot() {
  const app = document.getElementById("app");
  if (!app) return;

  try {
    const { bridge, ctx } = await resolveBridge();
    const theme = applyHostTheme(ctx);
    const api = createApi(bridge);
    store.set({ bridge, ctx, api, theme });
    store.setTheme(theme);
    watchHostTheme(bridge, (nextTheme) => {
      store.setTheme(nextTheme);
    });
    await loadActionRegistry();
    startApp(app);
  } catch (error) {
    clear(app);
    app.append(bootError(error));
  }
}

function bootError(error) {
  return el(
    "div",
    { class: "boot boot--error" },
    el(
      "div",
      { class: "boot__inner" },
      el("div", { class: "boot__mark", html: BRAND_SVG }),
      el("div", { class: "boot__text", text: "数据获取失败" }),
      el("div", {
        class: "boot__hint",
        text: error?.message || "AstrBot Bridge 没有回应，请刷新后重试。",
      }),
      el(
        "button",
        {
          class: "btn btn--primary",
          type: "button",
          onclick: () => location.reload(),
        },
        icon("refresh"),
        "重新加载"
      )
    )
  );
}

function installRipple() {
  document.addEventListener("pointerdown", (event) => {
    const reduceMotion = window.matchMedia?.(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    if (reduceMotion) return;
    const target = event.target.closest(
      "button, a, .life-row, .date-cell, .seg__btn"
    );
    if (!target || target.disabled) return;
    const ripple = el("span", {
      class: "click-ripple",
      "aria-hidden": "true",
    });
    ripple.style.left = `${event.clientX}px`;
    ripple.style.top = `${event.clientY}px`;
    document.body.append(ripple);
    setTimeout(() => ripple.remove(), 680);
  });
}

function startApp(app) {
  clear(app);

  const navLinks = new Map();
  const nav = el(
    "nav",
    { class: "nav", "aria-label": "主导航" },
    el("div", { class: "nav__label", text: "意识流" }),
    NAV.map((item) => {
      const link = el(
        "a",
        {
          class: "nav__item",
          href: `#/${item.key}`,
          dataset: { route: item.key },
        },
        icon(item.icon),
        el("span", { text: item.label })
      );
      navLinks.set(item.key, link);
      return link;
    })
  );

  const liveLineText = el("span", { text: "数据加载中" });
  const liveDot = el("span", { class: "live-dot" });
  const liveLine = el(
    "div",
    { class: "live-line" },
    liveDot,
    liveLineText
  );
  const pulseMeta = el("strong", { text: "待安排" });
  const sidebarMeta = el(
    "div",
    { class: "sidebar__meta" },
    el("span", null, "下次心跳 ", pulseMeta),
    el("span", { text: "常驻意识流 · v0.4.0" })
  );

  const residentDot = el("i", {
    class: "resident-dot",
  });
  const residentNameNode = el("span", { class: "resident-name", text: "加载中" });
  const residentMoodText = el("span", {
    class: "resident-status__text",
    text: "数据加载中",
  });
  const residentCard = el(
    "div",
    { class: "resident-card" },
    el("img", {
      class: "resident-avatar",
      src: "./assets/roses-medallion.webp",
      alt: "",
      width: "40",
      height: "40",
    }),
    el(
      "div",
      { class: "resident-meta" },
      residentNameNode,
      el(
        "span",
        { class: "resident-status" },
        residentDot,
        residentMoodText
      )
    )
  );

  const sidebar = el(
    "aside",
    { class: "sidebar" },
    el(
      "a",
      { class: "brand", href: "#/canvas", "aria-label": "常驻意识流 · 生活画卷" },
      el("span", { class: "brand__mark", html: BRAND_SVG }),
      el(
        "span",
        { class: "brand__text" },
        el("span", { class: "brand__name", text: "常驻意识流" }),
        el("span", { class: "brand__sub", text: "Resident Consciousness" })
      )
    ),
    residentCard,
    nav,
    el("div", { class: "sidebar__art", "aria-hidden": "true", html: SPRIG_SVG }),
    el(
      "div",
      { class: "sidebar__foot" },
      el(
        "div",
        { class: "sidebar__pigments", "aria-hidden": "true" },
        ["rose", "gold", "sage", "lavender"].map((color) =>
          el("i", { class: `pigment pigment--${color}` })
        )
      ),
      liveLine,
      sidebarMeta
    )
  );

  const crumbCurrent = el("span", { class: "crumb__current", text: "生活画卷" });
  const crumb = el(
    "div",
    { class: "crumb" },
    el("span", { text: "常驻意识流" }),
    el("span", { class: "crumb__sep", text: "/" }),
    crumbCurrent
  );

  const liveChipText = el("span", { text: "心跳 · 待安排" });
  const liveChip = el(
    "span",
    { class: "pill" },
    el("span", { class: "pill__dot" }),
    liveChipText
  );

  const topActions = el("div", { class: "topbar__actions" }, liveChip);

  const topbar = el(
    "header",
    { class: "topbar" },
    crumb,
    topActions
  );

  const view = el("div", { class: "view", id: "view" });
  const main = el("main", { class: "main" }, topbar, view);
  const shell = el("div", { class: "app-shell" }, sidebar, main);
  app.append(shell);

  const readingExit = el(
    "button",
    {
      class: "reading-exit",
      type: "button",
      onclick: exitReading,
      title: "退出展卷 (Esc)",
    },
    icon("collapse"),
    "收卷"
  );
  document.body.append(readingExit);

  installRipple();

  createRouter(view, {
    onRoute: (route) => {
      document.documentElement.dataset.route = route;
      const reduceMotion = window.matchMedia?.(
        "(prefers-reduced-motion: reduce)"
      ).matches;
      if (!reduceMotion && typeof view.animate === "function") {
        requestAnimationFrame(() => {
          view.animate(
            [
              {
                opacity: 0,
                transform: "translateY(12px) scale(0.996)",
                filter: "blur(6px)",
              },
              { opacity: 1, transform: "translateY(0) scale(1)", filter: "blur(0)" },
            ],
            {
              duration: 560,
              easing: "cubic-bezier(.32,.72,0,1)",
            }
          );
        });
      }
      const label = PAGE_LABELS[route] || "生活画卷";
      crumbCurrent.textContent = label;
      document.title = `${label} · 常驻意识流`;
      for (const [key, link] of navLinks) {
        const active = key === route;
        link.classList.toggle("is-active", active);
        if (active) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
      }
      document.documentElement.classList.remove("is-reading");
    },
  });

  store.watch("live", updateLive);
  updateLive(store.get("live"));

  // Populate live status immediately even when landing on #/life or #/settings.
  store
    .get("api")
    ?.get("overview")
    .then((overview) => {
      if (!overview?.loop || !overview?.state) throw new Error("概览数据不完整");
      store.set({
        live: {
          ...store.get("live"),
          status: "ready",
          personaName: overview.persona?.name || "常驻角色",
          running: overview.loop.running,
          dryRun: overview.loop.dry_run,
          mood: overview.state.mood_label || "暂无情绪数据",
          location: overview.state.location || "",
          nextPulseAt: overview.loop.next_pulse_at || 0,
          nowTs: overview.now_ts,
        },
      });
    })
    .catch(() => {
      store.set({ live: { ...store.get("live"), status: "error" } });
    });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && document.documentElement.classList.contains("is-reading")) {
      exitReading();
    }
  });

  function updateLive(live) {
    if (!live) return;
    if (live.status !== "ready") {
      const text = live.status === "error" ? "数据获取失败" : "数据加载中";
      liveLineText.textContent = text;
      residentNameNode.textContent = live.status === "error" ? "数据获取失败" : "加载中";
      residentMoodText.textContent = text;
      pulseMeta.textContent = text;
      liveChipText.textContent = text;
      liveDot.classList.add("is-off");
      liveDot.classList.toggle("is-danger", live.status === "error");
      liveChip.classList.toggle("pill--danger", live.status === "error");
      delete residentDot.dataset.mood;
      return;
    }
    if (live.personaName) {
      residentNameNode.textContent = live.personaName;
    }
    const running = live.running !== false;
    liveDot.classList.toggle("is-off", !running);
    liveDot.classList.toggle("is-danger", !running);
    liveLineText.textContent = running
      ? `循环运行中${live.mood ? ` · ${live.mood}` : ""}`
      : "循环已停止";
    residentMoodText.textContent = running
      ? `常驻中 · ${live.mood || "暂无情绪数据"}`
      : "常驻中 · 已暂停";
    if (live.mood) residentDot.dataset.mood = moodMeta(live.mood).key;
    else delete residentDot.dataset.mood;

    if (running && live.nextPulseAt) {
      pulseMeta.textContent = `${timeHM(live.nextPulseAt)} · ${relativeMinutes(live.nextPulseAt, live.nowTs)}`;
      liveChipText.textContent = `心跳 · ${relativeMinutes(live.nextPulseAt, live.nowTs)}`;
      liveChip.classList.remove("pill--danger");
    } else if (!running) {
      pulseMeta.textContent = "已停止";
      liveChipText.textContent = "循环已停止";
      liveChip.classList.add("pill--danger");
    } else {
      pulseMeta.textContent = "待安排";
      liveChipText.textContent = "心跳 · 待安排";
    }
  }

  function exitReading() {
    document.documentElement.classList.remove("is-reading");
    window.scrollTo({ top: 0, behavior: "smooth" });
    toast("已收卷", "info");
  }
}

boot();
