/* ==========================================================================
   Overview · 概览
   ========================================================================== */

import { store } from "../store.js";
import { runAction } from "../actions.js";
import { createRing, quadrantChart } from "../charts.js";
import {
  hoursText,
  moodMeta,
  numberText,
  relativeMinutes,
  timeHM,
} from "../format.js";
import {
  button,
  clear,
  el,
  emptyState,
  icon,
  iconButton,
  pageSkeleton,
} from "../ui.js";

const ACTION_KEYS = [
  "overview.tick",
  "overview.reflect",
  "overview.loop.start",
  "overview.loop.stop",
];

export function mount(outlet) {
  let disposed = false;
  let data = null;
  let actionButtons = [];
  let busyNote = null;
  let unwatch = null;

  outlet.append(pageSkeleton("overview"));
  load();

  async function load() {
    const api = store.get("api");
    if (!api) return;
    try {
      data = await api.get("overview");
      if (disposed) return;
      store.set({
        live: {
          ...store.get("live"),
          personaName: data.persona?.name || store.get("live")?.personaName || "小满",
          running: data.loop.running,
          dryRun: data.loop.dry_run,
          mood: data.state.mood_label || "低唤醒平和",
          location: data.state.location,
          nextPulseAt: data.loop.next_pulse_at,
          nowTs: data.now_ts,
        },
      });
      render();
    } catch (error) {
      if (disposed) return;
      clear(outlet);
      outlet.append(
        emptyState({
          title: "概览没有醒过来",
          body: error.message || "请稍后重试。",
          iconName: "cloudSun",
        })
      );
    }
  }

  function render() {
    clear(outlet);
    actionButtons = [];
    outlet.append(hero(), alertsNode(), grid());
    unwatch?.();
    unwatch = store.watch("busy", updateBusy);
    updateBusy();
  }

  function hero() {
    const state = data.state;
    const title = state.is_sleeping
      ? el("h1", { class: "overview-hero__title" }, "她正在", el("em", { text: state.location }), "睡着。")
      : el("h1", { class: "overview-hero__title" }, "她此刻在", el("em", { text: state.location }), "。");

    return el(
      "section",
      { class: "overview-hero" },
      el(
        "div",
        { class: "overview-hero__panel" },
        el(
          "div",
          { class: "overview-hero__text" },
          el(
            "div",
            { class: "overview-profile" },
            el("img", {
              class: "overview-avatar",
              src: "./assets/roses-medallion.webp",
              alt: "",
              width: "30",
              height: "30",
            }),
            el("span", {
              class: "kicker",
              text: `${data.persona?.name || "小满"} · 此刻`,
            })
          ),
          title,
          el(
            "p",
            { class: "overview-hero__sub" },
            `${state.current_action}。`,
            state.inner_thought
              ? el("span", { class: "faint", text: `「${state.inner_thought}」` })
              : null
          )
        ),
        el(
          "div",
          { class: "page-actions" },
          el(
            "span",
            { class: "pill" },
            el("span", { class: "pill__dot" }),
            `${data.today.awake_hours} 小时清醒`
          ),
          el(
            "span",
            { class: `pill ${data.loop.dry_run ? "pill--gold" : ""}`.trim() },
            el("span", { class: "pill__dot" }),
            data.loop.dry_run ? "演练模式" : "真实发送"
          ),
          iconButton("refresh", "刷新概览", () => load())
        )
      )
    );
  }

  function alertsNode() {
    if (!data.alerts?.length) return null;
    return el(
      "div",
      { class: "overview-alerts" },
      data.alerts.map((alert) =>
        el(
          "div",
          { class: `alert ${alert.kind === "danger" ? "alert--danger" : ""}`.trim() },
          icon(alert.kind === "danger" ? "alert" : "info"),
          alert.text
        )
      )
    );
  }

  function grid() {
    return el(
      "div",
      { class: "overview-grid" },
      ringsCard(),
      sceneCard(),
      quadrantCard(),
      actionsCard(),
      numbersCard(),
      streamCard(),
      enterCard()
    );
  }

  function ringsCard() {
    const state = data.state;
    const pulsePillText = !data.loop.running
      ? "后台循环已停止"
      : data.loop.next_pulse_at > 0
        ? `下次心跳 ${relativeMinutes(data.loop.next_pulse_at, data.now_ts)}`
        : "下次心跳待安排";
    const wrap = el(
      "div",
      { class: "card ov-rings" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "体感三环" }),
          el("div", { class: "card__hint", text: "0 Token 内稳态 · 每一分钟轻轻更新" })
        ),
        el(
          "span",
          { class: `pill ${data.loop.running ? "" : "pill--danger"}`.trim() },
          el("span", { class: "pill__dot" }),
          pulsePillText
        )
      ),
      el(
        "div",
        { class: "card__body" },
        el(
          "div",
          { class: "rings" },
          createRing({
            value: state.energy,
            color: "var(--chart-energy)",
            soft: "var(--gold-soft)",
            label: "精力",
            note: state.energy > 0.7 ? "还撑得住" : state.energy > 0.4 ? "有点乏了" : "快见底了",
          }),
          createRing({
            value: state.social_battery,
            color: "var(--chart-social)",
            soft: "var(--sage-soft)",
            label: "社交电量",
            note:
              state.social_battery > 0.7
                ? "想说话"
                : state.social_battery > 0.4
                  ? "刚好够用"
                  : "想安静",
          }),
          createRing({
            value: state.boredom,
            color: "var(--chart-boredom)",
            soft: "var(--lavender-soft)",
            label: "无聊度",
            note: state.boredom > 0.6 ? "该找点事了" : state.boredom > 0.3 ? "有点闲" : "正专注",
          })
        )
      )
    );
    return wrap;
  }

  function sceneCard() {
    const state = data.state;
    return el(
      "div",
      { class: "card scene-card ov-scene" },
      el(
        "div",
        { class: "scene-visual" },
        el("img", {
          src: "./assets/roses-scene.webp",
          alt: "",
          loading: "lazy",
        }),
        el("span", { class: "scene-visual__tag", text: "窗外" }),
        el(
          "div",
          { class: "scene-location" },
          icon("pin"),
          state.location
        )
      ),
      el(
        "div",
        { class: "scene-card__body" },
        el("div", { class: "scene-action", text: state.current_action }),
        el("p", {
          class: "scene-thought",
          text: state.inner_thought ? `「${state.inner_thought}」` : "",
        }),
        el(
          "div",
          { class: "scene-facts" },
          fact("清醒时长", hoursText(data.today.awake_hours * 3600)),
          fact(
            "下次心跳",
            data.loop.running
              ? data.loop.next_pulse_at > 0
                ? `${timeHM(data.loop.next_pulse_at)} · ${relativeMinutes(data.loop.next_pulse_at, data.now_ts)}`
                : "待安排"
              : "已停止"
          ),
          fact("情绪", state.mood_label || "低唤醒平和"),
          fact("作息", state.is_sleeping ? "睡眠中" : "清醒中")
        )
      )
    );
  }

  function fact(key, value) {
    return el(
      "div",
      { class: "scene-fact" },
      el("span", { class: "scene-fact__k", text: key }),
      el("span", { class: "scene-fact__v", text: value })
    );
  }

  function quadrantCard() {
    const state = data.state;
    const moodLabel = state.mood_label || "低唤醒平和";
    const plot = el("div", { class: "quadrant__plot" });
    const moods = [
      ["高唤醒愉悦", "var(--mood-excited)"],
      ["低唤醒平和", "var(--mood-calm)"],
      ["高唤醒烦躁", "var(--mood-tense)"],
      ["低唤醒低落", "var(--mood-blue)"],
    ];
    const card = el(
      "div",
      { class: "card ov-quadrant" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "情绪象限" }),
          el("div", { class: "card__hint", text: "效价 × 唤醒，不是打分" })
        )
      ),
      el(
        "div",
        { class: "card__body" },
        el(
          "div",
          { class: "quadrant" },
          plot,
          el(
            "div",
            { class: "quadrant__legend" },
            moods.map(([label, color]) =>
              el(
                "div",
                {
                  class: "quadrant__row",
                  style:
                    label === moodLabel
                      ? { color: "var(--ink)", fontWeight: "500" }
                      : null,
                },
                el("i", { class: "quadrant__dotmark", style: { "--mood": color } }),
                label
              )
            ),
            el(
              "div",
              { class: "quadrant__readout" },
              el("strong", { text: moodLabel }),
              `v = ${Number(state.valence ?? 0).toFixed(2)} · a = ${Number(state.arousal ?? 0).toFixed(2)}；今天大多停在这片颜色里。`
            )
          )
        )
      )
    );
    requestAnimationFrame(() => {
      if (disposed) return;
      quadrantChart(plot, {
        valence: state.valence,
        arousal: state.arousal,
        trail: data.trail,
      });
    });
    return card;
  }

  function actionsCard() {
    busyNote = el("div", { class: "action-note" }, icon("info"), "心跳与复盘会真实写入生活日志。");

    const tickBtn = button({
      label: "立即心跳",
      iconName: "refresh",
      onClick: () => doAction("overview.tick"),
    });
    const reflectBtn = button({
      label: "立即复盘",
      iconName: "feather",
      onClick: () => doAction("overview.reflect"),
    });
    const loopBtn = data.loop.running
      ? button({
          label: "停止循环",
          iconName: "pause",
          variant: "btn--danger",
          onClick: () => doAction("overview.loop.stop"),
        })
      : button({
          label: "启动循环",
          iconName: "play",
          variant: "btn--primary",
          onClick: () => doAction("overview.loop.start"),
        });

    actionButtons = [tickBtn, reflectBtn, loopBtn];

    return el(
      "div",
      { class: "card actions-card ov-actions" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "快捷动作" }),
          el("div", {
            class: "card__hint",
            text: data.loop.running ? "后台循环运行中，门控随时可能唤醒" : "后台循环当前是停着的",
          })
        ),
        el(
          "span",
          { class: `pill ${data.loop.running ? "" : "pill--danger"}`.trim() },
          el("span", { class: "pill__dot" }),
          data.loop.running ? "循环运行中" : "循环已停止"
        )
      ),
      el(
        "div",
        { class: "card__body" },
        el("div", { class: "action-row" }, tickBtn, reflectBtn, loopBtn),
        busyNote,
        el(
          "div",
          { class: "action-meta" },
          metaItem("脑干决策", data.providers.decision),
          metaItem("表达能力", data.providers.chat),
          metaItem(
            "上次心跳",
            data.loop.last_tick_at > 0
              ? `${timeHM(data.loop.last_tick_at)} · ${relativeMinutes(data.loop.last_tick_at, data.now_ts)}`
              : "尚未执行"
          )
        ),
        el(
          "div",
          { class: "action-world" },
          el(
            "div",
            { class: "action-world__head" },
            el("span", { class: "kicker", text: "外部火花" }),
            el("span", { class: "faint", text: data.world.weather })
          ),
          el(
            "p",
            { class: "action-world__line" },
            data.world.sparks?.[0] || "今天还没有新的外部线索。"
          )
        )
      )
    );
  }

  function metaItem(key, value) {
    return el(
      "div",
      { class: "action-meta__item" },
      el("span", { class: "action-meta__k", text: key }),
      el("span", { class: "action-meta__v", text: value })
    );
  }

  async function doAction(key) {
    try {
      const result = await runAction(key);
      if (result?.cancelled) return;
      await load();
    } catch (error) {
      // toast already shown
    }
  }

  function updateBusy() {
    const busy = ACTION_KEYS.some((key) => store.isBusy(key));
    for (const node of actionButtons) node.disabled = busy;
    if (busyNote) {
      const noteIcon = icon(busy ? "refresh" : "info");
      if (busy) noteIcon.classList.add("spin");
      busyNote.replaceChildren(
        noteIcon,
        busy ? "正在让意识流走一步…" : "心跳与复盘会真实写入生活日志。"
      );
    }
  }

  function numbersCard() {
    const items = [
      ["今日瞬间", data.today.moments, "", "var(--accent)"],
      ["主动开口", data.today.proactive, "次", "var(--gold-ink)"],
      ["Token", numberText(data.today.tokens), "", "var(--mist)"],
      ["清醒", data.today.awake_hours, "小时", "var(--sage-ink)"],
    ];
    return el(
      "div",
      { class: "card ov-numbers" },
      el(
        "div",
        { class: "card__body" },
        el(
          "div",
          { class: "numbers" },
          items.map(([label, value, unit, color]) =>
            el(
              "div",
              { class: "numbers__item", style: { "--stat-color": color } },
              el(
                "div",
                { class: "stat" },
                el(
                  "span",
                  { class: "stat__value", style: { color } },
                  value,
                  unit ? el("span", { class: "stat__unit", text: unit }) : null
                ),
                el("span", { class: "stat__label", text: label })
              )
            )
          )
        )
      )
    );
  }

  function streamCard() {
    const logs = data.recent_logs || [];
    return el(
      "div",
      { class: "card ov-stream" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "最近的生活" }),
          el("div", { class: "card__hint", text: "最后五条笔触" })
        ),
        el(
          "button",
          {
            class: "section-link",
            type: "button",
            onclick: () => {
              location.hash = "#/canvas";
            },
          },
          "进入画卷",
          icon("arrowRight")
        )
      ),
      el(
        "div",
        { class: "card__body card__body--tight" },
        logs.length
          ? el(
              "div",
              { class: "stream" },
              logs.map((entry) =>
                el(
                  "button",
                  {
                    class: "stream__row",
                    type: "button",
                    style: { background: "none", textAlign: "left", width: "100%" },
                    onclick: () => {
                      location.hash = "#/canvas";
                    },
                  },
                  el("span", { class: "stream__time", text: timeHM(entry.ts) }),
                  el("span", {
                    class: "stream__dot",
                    dataset: { mood: moodMeta(entry.mood_label).key },
                  }),
                  el("span", { class: "stream__action", text: entry.action }),
                  el("span", { class: "stream__loc", text: entry.location })
                )
              )
            )
          : emptyState({ title: "今天还没有笔触", body: "安静也是一种生活。", iconName: "feather" })
      )
    );
  }

  function enterCard() {
    return el(
      "button",
      {
        class: "enter-card ov-enter",
        type: "button",
        onclick: () => {
          location.hash = "#/canvas";
        },
      },
      el(
        "div",
        null,
        el("div", { class: "enter-card__eyebrow", text: "生活画卷" }),
        el(
          "div",
          { class: "enter-card__title" },
          "今天被写成",
          el("br"),
          "一页日记。"
        ),
        el(
          "div",
          { class: "enter-card__meta" },
          `${data.today.moments} 个瞬间`,
          el("span", { class: "canvas-foot__sep" }),
          `${data.today.proactive} 次主动开口`
        )
      ),
      el("span", { class: "enter-card__arrow" }, icon("arrowRight"))
    );
  }

  return function unmount() {
    disposed = true;
    unwatch?.();
  };
}
