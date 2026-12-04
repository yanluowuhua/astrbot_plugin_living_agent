/* ==========================================================================
   Settings · 设置
   ========================================================================== */

import { store } from "../store.js";
import { runAction } from "../actions.js";
import { clamp, deepClone } from "../format.js";
import {
  button,
  clear,
  confirmDialog,
  createSwitch,
  el,
  emptyState,
  icon,
  pageSkeleton,
  tagEditor,
  toast,
} from "../ui.js";

const GROUPS = [
  {
    key: "general",
    label: "总开关",
    icon: "sliders",
    title: "总开关",
    desc: "",
    fields: [
      {
        path: "enabled",
        label: "启用常驻意识流",
        type: "bool",
        default: true,
      },
    ],
  },
  {
    key: "providers",
    label: "Providers",
    icon: "spark",
    title: "Providers",
    desc: "",
    fields: [
      {
        path: "providers.decision_provider_id",
        label: "脑干决策模型",
        hint: "留空则跟随默认 Provider。",
        type: "provider",
        default: "",
      },
      {
        path: "providers.chat_provider_id",
        label: "人格表达模型",
        hint: "留空则回退到默认 Provider。",
        type: "provider",
        default: "",
      },
      {
        path: "providers.request_timeout_seconds",
        label: "请求超时",
        type: "number",
        unit: "秒",
        min: 10,
        max: 300,
        default: 60,
      },
    ],
  },
  {
    key: "schedule",
    label: "作息",
    icon: "clock",
    title: "作息与采样",
    desc: "",
    fields: [
      {
        path: "schedule.tick_interval_seconds",
        label: "内稳态积分间隔",
        type: "number",
        unit: "秒",
        min: 10,
        max: 600,
        default: 60,
      },
      {
        path: "schedule.min_wake_interval_minutes",
        label: "醒着时的最小脉冲间隔",
        type: "number",
        unit: "分钟",
        min: 1,
        max: 180,
        default: 10,
      },
      {
        path: "schedule.max_wake_interval_minutes",
        label: "醒着时的最大脉冲间隔",
        type: "number",
        unit: "分钟",
        min: 5,
        max: 1440,
        default: 180,
      },
      {
        path: "schedule.max_sleep_minutes",
        label: "单次睡眠兜底上限",
        type: "number",
        unit: "分钟",
        min: 60,
        max: 1440,
        default: 720,
      },
      {
        path: "schedule.mind_thread_ttl_hours",
        label: "挂起念头的遗忘时间",
        type: "number",
        unit: "小时",
        min: 1,
        max: 720,
        default: 48,
      },
      {
        path: "schedule.life_log_retention_days",
        label: "生活日志保留",
        type: "number",
        unit: "天",
        min: 7,
        max: 3650,
        default: 90,
      },
      {
        path: "schedule.mind_thread_retention_days",
        label: "已结束念头保留",
        type: "number",
        unit: "天",
        min: 1,
        max: 3650,
        default: 30,
      },
      {
        path: "schedule.state_snapshot_interval_minutes",
        label: "状态采样间隔",
        hint: "0 表示关闭。",
        type: "number",
        unit: "分钟",
        min: 0,
        max: 1440,
        default: 5,
        isNew: true,
      },
      {
        path: "schedule.state_snapshot_retention_days",
        label: "状态采样保留",
        type: "number",
        unit: "天",
        min: 1,
        max: 365,
        default: 30,
        isNew: true,
      },
    ],
  },
  {
    key: "social",
    label: "社交",
    icon: "heart",
    title: "社交与会话隔离",
    desc: "",
    fields: [
      {
        path: "social.blocked_umos",
        label: "免打扰会话",
        type: "tags",
        placeholder: "aiocqhttp:GroupMessage:…",
        default: [],
        wide: true,
      },
      {
        path: "social.group_cooldown_minutes",
        label: "单会话主动发言冷却",
        type: "number",
        unit: "分钟",
        min: 0,
        max: 1440,
        default: 90,
      },
      {
        path: "social.daily_proactive_limit",
        label: "单会话每日主动上限",
        hint: "-1 表示不限次数，0 表示禁用。",
        type: "number",
        unit: "次",
        min: -1,
        max: 100,
        default: 3,
      },
      {
        path: "social.enable_bystander_listener",
        label: "旁听非黑名单会话",
        type: "bool",
        default: true,
      },
      {
        path: "social.enable_passive_state_injection",
        label: "被动回复注入生活状态",
        type: "bool",
        default: true,
      },
      {
        path: "social.sleep_suppress_replies",
        label: "睡眠期间静默非指令 @",
        hint: "管理员指令始终放行。",
        type: "bool",
        default: true,
      },
      {
        path: "social.free_will_reply",
        label: "清醒时也允许延迟回复",
        type: "bool",
        default: true,
      },
      {
        path: "social.allow_bystander_chime_in",
        label: "允许旁听时自主发言",
        type: "bool",
        default: true,
      },
      {
        path: "social.multi_bubble_enabled",
        label: "多气泡发送",
        type: "bool",
        default: true,
      },
      {
        path: "social.bubble_delay_seconds",
        label: "气泡间隔",
        type: "number",
        unit: "秒",
        min: 0,
        max: 10,
        step: 0.1,
        default: 0.6,
      },
      {
        path: "social.passive_life_anchor_minutes",
        label: "被动互动锚点间隔",
        hint: "0 关闭。",
        type: "number",
        unit: "分钟",
        min: 0,
        max: 1440,
        default: 15,
      },
    ],
  },
  {
    key: "external",
    label: "外部",
    icon: "wind",
    title: "外部世界",
    desc: "",
    fields: [
      {
        path: "external.enabled",
        label: "启用外部感知",
        type: "bool",
        default: true,
      },
      {
        path: "external.search_api_url",
        label: "搜索 API 地址",
        hint: "GET 支持 {query} 与 {api_key} 占位符。",
        type: "text",
        placeholder: "https://…",
        default: "",
        wide: true,
      },
      {
        path: "external.search_api_key",
        label: "搜索 API Key",
        type: "password",
        default: "",
      },
      {
        path: "external.search_api_method",
        label: "搜索请求方式",
        type: "select",
        options: [
          { value: "auto", label: "auto · 自动判断" },
          { value: "post_json", label: "post_json · POST JSON" },
          { value: "get", label: "get · GET 查询串" },
        ],
        default: "auto",
      },
      {
        path: "external.weather_enabled",
        label: "天气感知",
        hint: "需要同时填写经纬度。",
        type: "bool",
        default: true,
      },
      {
        path: "external.weather_latitude",
        label: "纬度",
        type: "number",
        min: -90,
        max: 90,
        step: 0.0001,
        default: 30.27,
      },
      {
        path: "external.weather_longitude",
        label: "经度",
        type: "number",
        min: -180,
        max: 180,
        step: 0.0001,
        default: 120.15,
      },
      {
        path: "external.weather_location_name",
        label: "地点名称",
        type: "text",
        placeholder: "杭州",
        default: "杭州",
      },
      {
        path: "external.interest_keywords",
        label: "兴趣关键词",
        type: "tags",
        placeholder: "关键词…",
        default: [],
        wide: true,
      },
      {
        path: "external.rss_feeds",
        label: "RSS / Atom 订阅",
        type: "tags",
        placeholder: "https://example.com/feed.xml",
        default: [],
        wide: true,
      },
      {
        path: "external.refresh_minutes",
        label: "外部线索刷新间隔",
        type: "number",
        unit: "分钟",
        min: 5,
        max: 1440,
        default: 30,
      },
      {
        path: "external.max_sparks",
        label: "每次注入条数",
        type: "number",
        unit: "条",
        min: 1,
        max: 10,
        default: 5,
      },
      {
        path: "external.request_timeout_seconds",
        label: "外部请求超时",
        type: "number",
        unit: "秒",
        min: 3,
        max: 60,
        default: 10,
      },
    ],
  },
  {
    key: "reflect",
    label: "复盘",
    icon: "moon",
    title: "睡前复盘",
    desc: "",
    fields: [
      {
        path: "reflect.enabled",
        label: "启用每日复盘",
        type: "bool",
        default: true,
      },
      {
        path: "reflect.hour",
        label: "复盘时间",
        type: "number",
        unit: "点",
        min: 0,
        max: 23,
        default: 23,
      },
      {
        path: "reflect.max_logs",
        label: "单次最多读取日志",
        type: "number",
        unit: "条",
        min: 10,
        max: 2000,
        default: 400,
      },
      {
        path: "reflect.max_life_memories",
        label: "长期生命印记上限",
        type: "number",
        unit: "条",
        min: 5,
        max: 200,
        default: 40,
      },
      {
        path: "reflect.enable_session_impressions",
        label: "记录会话/群友印象",
        hint: "已安装专用记忆插件时建议关闭。",
        type: "bool",
        default: false,
      },
      {
        path: "reflect.impression_max_chars",
        label: "单条印象最大长度",
        type: "number",
        unit: "字",
        min: 30,
        max: 300,
        default: 120,
      },
      {
        path: "reflect.enable_self_evolution",
        label: "允许自我演化",
        type: "bool",
        default: true,
      },
    ],
  },
  {
    key: "attention_drift",
    label: "漂移",
    icon: "spark",
    title: "注意力漂移",
    desc: "",
    fields: [
      {
        path: "attention_drift.enabled",
        label: "启用注意力漂移",
        type: "bool",
        default: true,
        isNew: true,
      },
      {
        path: "attention_drift.group_enabled",
        label: "群聊启用漂移",
        type: "bool",
        default: true,
      },
      {
        path: "attention_drift.group_drift_level",
        label: "群聊漂移档位",
        type: "select",
        options: [
          { value: "subtle", label: "subtle · 轻微漂移" },
          { value: "active", label: "active · 活跃联想" },
          { value: "scattered", label: "scattered · 明显发散" },
          { value: "wild", label: "wild · 强烈跳跃" },
        ],
        default: "active",
      },
      {
        path: "attention_drift.group_anchor_policy",
        label: "群聊回钩策略",
        type: "select",
        options: [
          { value: "strict", label: "strict · 严格回钩" },
          { value: "balanced", label: "balanced · 自然回钩" },
          { value: "loose", label: "loose · 宽松关联" },
        ],
        default: "balanced",
      },
      {
        path: "attention_drift.group_reaction_style",
        label: "群聊短反应风格",
        type: "select",
        options: [
          { value: "reserved", label: "reserved · 少量短反应" },
          { value: "natural", label: "natural · 自然短反应" },
          { value: "lively", label: "lively · 活泼短反应" },
        ],
        default: "natural",
      },
      {
        path: "attention_drift.private_enabled",
        label: "私聊启用漂移",
        type: "bool",
        default: true,
      },
      {
        path: "attention_drift.private_drift_level",
        label: "私聊漂移档位",
        type: "select",
        options: [
          { value: "subtle", label: "subtle · 轻微漂移" },
          { value: "active", label: "active · 活跃联想" },
          { value: "scattered", label: "scattered · 明显发散" },
          { value: "wild", label: "wild · 强烈跳跃" },
        ],
        default: "subtle",
      },
      {
        path: "attention_drift.private_anchor_policy",
        label: "私聊回钩策略",
        type: "select",
        options: [
          { value: "strict", label: "strict · 严格回钩" },
          { value: "balanced", label: "balanced · 自然回钩" },
          { value: "loose", label: "loose · 宽松关联" },
        ],
        default: "strict",
      },
      {
        path: "attention_drift.private_reaction_style",
        label: "私聊短反应风格",
        type: "select",
        options: [
          { value: "reserved", label: "reserved · 少量短反应" },
          { value: "natural", label: "natural · 自然短反应" },
          { value: "lively", label: "lively · 活泼短反应" },
        ],
        default: "reserved",
      },
    ],
  },
  {
    key: "session_absence",
    label: "久别",
    icon: "sunrise",
    title: "会话久别感知",
    desc: "",
    fields: [
      {
        path: "session_absence.enabled",
        label: "启用会话久别感知",
        type: "bool",
        default: true,
        isNew: true,
      },
      {
        path: "session_absence.min_interval_seconds",
        label: "最小触发间隔",
        type: "number",
        unit: "秒",
        min: 0,
        max: 604800,
        step: 60,
        default: 3600,
      },
      {
        path: "session_absence.repeat_rounds",
        label: "注入后冷却轮数",
        type: "number",
        unit: "轮",
        min: 0,
        max: 20,
        default: 3,
      },
    ],
  },
  {
    key: "debug",
    label: "调试",
    icon: "shield",
    title: "调试",
    desc: "",
    fields: [
      {
        path: "debug.dry_run",
        label: "演练模式",
        hint: "仅记录状态，不实际发送主动消息。",
        type: "bool",
        default: true,
      },
      {
        path: "debug.log_heartbeat",
        label: "输出心跳日志",
        type: "bool",
        default: false,
      },
    ],
  },
  {
    key: "danger",
    label: "危险区",
    icon: "alert",
    title: "危险区",
    desc: "以下操作不经过保存，确认后立即执行且不可撤销。",
    danger: true,
    fields: [],
  },
];

const ALL_FIELDS = GROUPS.flatMap((group) => group.fields);
const GROUP_INDEX = new Map(GROUPS.map((group) => [group.key, group]));

function getPath(object, path) {
  return path.split(".").reduce((acc, key) => (acc == null ? undefined : acc[key]), object);
}

function setPath(object, path, value) {
  const keys = path.split(".");
  let cursor = object;
  keys.slice(0, -1).forEach((key) => {
    if (cursor[key] == null || typeof cursor[key] !== "object") cursor[key] = {};
    cursor = cursor[key];
  });
  cursor[keys[keys.length - 1]] = value;
}

export function mount(outlet) {
  let disposed = false;
  let configData = null;
  let baseline = null;
  let draft = null;
  let meta = {};
  let providers = [];
  let activeGroup = "general";
  let panel = null;
  let rail = null;
  let savebar = null;
  let hintNode = null;
  let saveBtn = null;
  let discardBtn = null;
  let resetBtn = null;

  outlet.append(pageSkeleton("overview"));
  boot();

  async function boot() {
    try {
      configData = await store.get("api").get("config");
      if (disposed) return;
      baseline = deepClone(configData.config);
      draft = deepClone(configData.config);
      meta = configData.meta || {};
      providers = configData.providers || [];
      buildShell();
      updateDirty();
    } catch (error) {
      if (disposed) return;
      clear(outlet);
      outlet.append(
        el(
          "div",
          { class: "card", style: { marginTop: "28px" } },
          emptyState({
            title: "设置没有打开",
            body: error.message || "请稍后重试。",
            iconName: "cloudSun",
          })
        )
      );
    }
  }

  function buildShell() {
    clear(outlet);
    panel = el("div", { class: "card settings-panel" });
    rail = el(
      "nav",
      { class: "card settings-rail", "aria-label": "设置分组" },
      GROUPS.map((group) =>
        el(
          "button",
          {
            class: `settings-rail__item ${group.danger ? "is-danger" : ""}`.trim(),
            type: "button",
            dataset: { group: group.key },
            onclick: () => switchGroup(group.key),
          },
          icon(group.icon),
          group.label
        )
      )
    );

    saveBtn = button({
      label: "保存设置",
      variant: "primary",
      iconName: "check",
      onClick: save,
    });
    discardBtn = button({
      label: "放弃修改",
      variant: "ghost",
      onClick: discard,
    });
    resetBtn = button({
      label: "恢复本组默认",
      variant: "ghost",
      onClick: resetGroup,
    });
    hintNode = el("div", { class: "settings-savebar__hint" });

    savebar = el(
      "div",
      { class: "settings-savebar" },
      hintNode,
      el(
        "div",
        { class: "settings-savebar__actions" },
        resetBtn,
        discardBtn,
        saveBtn
      )
    );

    outlet.append(
      pageHead(),
      el(
        "div",
        { class: "settings-layout" },
        rail,
        el("div", { class: "settings-main" }, panel, savebar)
      )
    );

    renderPanel();
    updateRail();
  }

  function pageHead() {
    return el(
      "div",
      { class: "page-head" },
      el(
        "div",
        { class: "page-head__text" },
        el("div", { class: "kicker", text: "调校" }),
        el("h1", { class: "page-title", text: "设置" }),
        el("p", {
          class: "page-sub",
          text: "像调一台老式收音机：每一项都有回声，但不必一次调完。",
        })
      ),
      el(
        "div",
        { class: "page-actions" },
        el(
          "span",
          { class: `pill ${meta.loop_running ? "" : "pill--danger"}`.trim() },
          el("span", { class: "pill__dot" }),
          meta.loop_running ? "后台循环运行中" : "后台循环已停止"
        )
      )
    );
  }

  function switchGroup(key) {
    if (!GROUP_INDEX.has(key) || activeGroup === key) return;
    activeGroup = key;
    renderPanel();
    updateRail();
  }

  function updateRail() {
    if (!rail) return;
    for (const item of rail.querySelectorAll(".settings-rail__item")) {
      item.classList.toggle("is-active", item.dataset.group === activeGroup);
    }
    if (resetBtn) resetBtn.hidden = Boolean(GROUP_INDEX.get(activeGroup)?.danger);
  }

  function renderPanel() {
    if (!panel) return;
    const group = GROUP_INDEX.get(activeGroup);
    clear(panel);
    panel.dataset.group = group.key;
    panel.append(
      el("h2", { class: "settings-group-title", text: group.title }),
      el("p", { class: "settings-group-desc", text: group.desc })
    );

    if (group.danger) {
      panel.append(dangerContent());
      return;
    }

    for (const field of group.fields) {
      panel.append(fieldRow(field));
    }

    if (group.key === "general") {
      panel.append(runtimeSection(), personaNote());
    }
  }

  function fieldRow(field) {
    const value = getPath(draft, field.path);
    let control;
    switch (field.type) {
      case "bool":
        control = createSwitch(Boolean(value), (next) => {
          setPath(draft, field.path, next);
          updateDirty();
        }, field.label);
        break;
      case "number":
        control = numberInput(field, value);
        break;
      case "provider":
        control = selectInput(field, value, providers);
        break;
      case "select":
        control = selectInput(field, value, field.options || []);
        break;
      case "password":
        control = passwordInput(field, value);
        break;
      case "tags":
        control = tagEditor(value || [], {
          placeholder: field.placeholder,
          onChange: (next) => {
            setPath(draft, field.path, next);
            updateDirty();
          },
        }).root;
        break;
      case "text":
      default:
        control = textInput(field, value);
        break;
    }

    const classes = ["field", field.wide ? "field--stack" : ""].filter(Boolean).join(" ");
    return el(
      "div",
      { class: classes },
      el(
        "div",
        { class: "field__main" },
        el(
          "span",
          { class: "field__label" },
          field.label,
          field.isNew ? el("span", { class: "chip chip--new", text: "新增" }) : null
        ),
        field.hint ? el("span", { class: "field__hint", text: field.hint }) : null
      ),
      el("div", { class: "field__control" }, control)
    );
  }

  function textInput(field, value) {
    const input = el("input", {
      class: `input ${field.wide ? "input--wide" : ""}`.trim(),
      type: "text",
      value: value ?? "",
      placeholder: field.placeholder || "",
      "aria-label": field.label,
      oninput: () => {
        setPath(draft, field.path, input.value);
        updateDirty();
      },
    });
    input.style.width = field.wide ? "100%" : field.type === "password" ? "" : "260px";
    input.style.maxWidth = "100%";
    return input;
  }

  function numberInput(field, value) {
    const wrap = el(
      "div",
      { class: "input-group" },
      (() => {
        const input = el("input", {
          class: "input input--number",
          type: "number",
          value: value ?? field.default ?? 0,
          min: field.min,
          max: field.max,
          step: field.step || 1,
          "aria-label": field.label,
          oninput: () => {
            if (input.value === "") return;
            const parsed = Number(input.value);
            if (Number.isFinite(parsed)) {
              setPath(draft, field.path, parsed);
              updateDirty();
            }
          },
          onblur: () => {
            let parsed = Number(input.value);
            if (!Number.isFinite(parsed)) parsed = field.default ?? field.min ?? 0;
            parsed = clamp(parsed, field.min ?? -Infinity, field.max ?? Infinity);
            if (field.step && field.step < 1) {
              const stepText = String(field.step);
              const decimals = stepText.includes(".")
                ? stepText.split(".")[1].length
                : 0;
              const factor = 10 ** Math.max(0, Math.min(6, decimals));
              parsed = Math.round(parsed * factor) / factor;
            }
            input.value = String(parsed);
            setPath(draft, field.path, parsed);
            updateDirty();
          },
        });
        return input;
      })()
    );
    if (field.unit) wrap.append(el("span", { class: "field__hint", text: field.unit }));
    return wrap;
  }

  function selectInput(field, value, options) {
    const current = String(value ?? "");
    const list = [...(options || [])];
    if (
      current &&
      !list.some((option) => String(option.value ?? option.id ?? "") === current)
    ) {
      list.push({ value: current, label: `${current}（当前配置）` });
    }
    const select = el(
      "select",
      {
        class: "select",
        "aria-label": field.label,
        onchange: () => {
          setPath(draft, field.path, select.value);
          updateDirty();
        },
      },
      list.map((option) =>
        el("option", {
          value: option.value ?? option.id ?? "",
          text: option.label || option.id || "跟随默认",
          selected: String(option.value ?? option.id ?? "") === current || null,
        })
      )
    );
    return select;
  }

  function passwordInput(field, value) {
    const input = el("input", {
      class: "input input--password",
      type: "password",
      value: value ?? "",
      autocomplete: "off",
      "aria-label": field.label,
      oninput: () => {
        setPath(draft, field.path, input.value);
        updateDirty();
      },
    });
    const toggle = el(
      "button",
      {
        class: "reveal",
        type: "button",
        "aria-label": "显示密钥",
        title: "显示 / 隐藏",
        onclick: () => {
          const showing = input.type === "text";
          input.type = showing ? "password" : "text";
          toggle.setAttribute("aria-label", showing ? "显示密钥" : "隐藏密钥");
          toggle.replaceChildren(icon(showing ? "eye" : "eyeOff"));
        },
      },
      icon("eye")
    );
    return el("div", { class: "input-group" }, input, toggle);
  }

  function runtimeSection() {
    const items = [
      ["插件版本", meta.version || "—"],
      ["数据库", meta.db_path || "—"],
      ["后台循环", meta.loop_running ? "运行中" : "已停止"],
      ["演练模式", meta.dry_run ? "开启 · 不会真的发送" : "关闭 · 会真实发送"],
      ["人格来源", meta.persona_source || "AstrBot 原生人格"],
      [
        "状态采样",
        meta.snapshot_interval === 0
          ? "已关闭"
          : meta.snapshot_interval != null
            ? `每 ${meta.snapshot_interval} 分钟 · 保留 ${meta.snapshot_retention} 天`
            : "—",
      ],
    ];
    return el(
      "div",
      { class: "settings-section" },
      el("div", { class: "settings-section__title", text: "运行时" }),
      el(
        "div",
        { class: "runtime-grid" },
        items.map(([key, value]) =>
          el(
            "div",
            { class: "runtime-item" },
            el("span", { class: "runtime-item__k", text: key }),
            el("span", { class: "runtime-item__v", text: value })
          )
        )
      )
    );
  }

  function personaNote() {
    return el(
      "div",
      { class: "settings-note" },
      icon("info"),
      el(
        "span",
        null,
        "人格沿用 AstrBot 原生人格",
        meta.persona_source ? `「${meta.persona_source.replace(/^AstrBot 原生人格「|」$/g, "")}」` : "",
        "，这里只读展示，不在插件里复制第二套人格配置。"
      )
    );
  }

  function dangerContent() {
    const stopBtn = button({
      label: "停止后台循环",
      iconName: "pause",
      variant: "btn--danger",
      disabled: !meta.loop_running,
      onClick: async () => {
        try {
          const result = await runAction("overview.loop.stop");
          if (result?.cancelled) return;
          meta.loop_running = false;
          store.set({
            live: {
              ...store.get("live"),
              running: false,
            },
          });
          refreshHeadPill();
          renderPanel();
          updateDirty();
        } catch (error) {
          // toast already shown
        }
      },
    });

    const resetSelfBtn = button({
      label: "重置自我演化",
      iconName: "refresh",
      variant: "btn--danger",
      onClick: async () => {
        try {
          const result = await runAction("memories.self.reset");
          if (result?.cancelled) return;
          renderPanel();
        } catch (error) {
          // toast already shown
        }
      },
    });

    return el(
      "div",
      { class: "danger-zone" },
      el("div", { class: "danger-zone__title", text: "不可撤销的操作" }),
      el("p", {
        class: "danger-zone__desc",
        text: "下面这些按钮不经过保存，确认后立即执行。请确认你真的希望她停下来，或忘掉自己长出来的部分。",
      }),
      el(
        "div",
        { class: "danger-zone__row" },
        el(
          "div",
          { class: "danger-zone__label" },
          "停止后台循环",
          el("span", {
            text: "取消后台任务并保存当前状态；恢复运行需要重新启动。",
          })
        ),
        stopBtn
      ),
      el(
        "div",
        { class: "danger-zone__row" },
        el(
          "div",
          { class: "danger-zone__label" },
          "重置自我演化",
          el("span", {
            text: "清空性格微调、习惯漂移与最近惦记，恢复初始人设。",
          })
        ),
        resetSelfBtn
      ),
      el(
        "div",
        { class: "danger-zone__row" },
        el(
          "div",
          { class: "danger-zone__label" },
          "恢复某个分组默认",
          el("span", {
            text: "在其它分组里点击底部的「恢复本组默认」，再保存即可。",
          })
        ),
        el("span", { class: "chip", text: "按分组" })
      )
    );
  }

  function refreshHeadPill() {
    const pill = outlet.querySelector(".page-head .pill");
    if (!pill) return;
    pill.classList.toggle("pill--danger", !meta.loop_running);
    pill.lastChild.textContent = meta.loop_running ? "后台循环运行中" : "后台循环已停止";
  }

  function updateDirty() {
    const dirty = JSON.stringify(draft) !== JSON.stringify(baseline);
    store.set({ settingsDirty: dirty });
    if (hintNode) {
      hintNode.classList.toggle("is-dirty", dirty);
      hintNode.replaceChildren(
        icon(dirty ? "alert" : "check"),
        dirty ? "有未保存的修改" : "所有修改已保存"
      );
    }
    if (saveBtn) saveBtn.disabled = !dirty;
    if (discardBtn) discardBtn.disabled = !dirty;
  }

  function validate() {
    for (const group of GROUPS) {
      for (const field of group.fields) {
        if (field.type !== "number") continue;
        const value = Number(getPath(draft, field.path));
        if (!Number.isFinite(value)) {
          activeGroup = group.key;
          renderPanel();
          updateRail();
          toast(`${field.label}需要一个数字`, "danger");
          return false;
        }
        if (
          (field.min != null && value < field.min) ||
          (field.max != null && value > field.max)
        ) {
          activeGroup = group.key;
          renderPanel();
          updateRail();
          toast(
            `${field.label}需要在 ${field.min ?? "—"} 到 ${field.max ?? "—"} 之间`,
            "danger"
          );
          return false;
        }
      }
    }
    return true;
  }

  async function save() {
    if (!validate()) return;
    saveBtn.disabled = true;
    saveBtn.classList.add("is-busy");
    try {
      const result = await runAction(
        "config.save",
        { config: draft },
        { quiet: true }
      );
      if (result?.cancelled) return;
      baseline = deepClone(result.config || draft);
      draft = deepClone(baseline);
      await refreshMeta();
      renderPanel();
      updateDirty();
      toast("设置已保存");
    } catch (error) {
      toast(error.message || "保存失败，配置未写入", "danger");
    } finally {
      saveBtn.classList.remove("is-busy");
      updateDirty();
    }
  }

  async function refreshMeta() {
    try {
      const fresh = await store.get("api").get("config");
      meta = fresh.meta || meta;
      providers = fresh.providers || providers;
      store.set({
        live: {
          ...store.get("live"),
          running: Boolean(meta.loop_running),
          dryRun: Boolean(meta.dry_run),
        },
      });
      refreshHeadPill();
    } catch (error) {
      // meta refresh is best-effort
    }
  }

  function discard() {
    draft = deepClone(baseline);
    renderPanel();
    updateDirty();
    toast("已放弃未保存的修改", "info");
  }

  async function resetGroup() {
    const group = GROUP_INDEX.get(activeGroup);
    if (!group || group.danger || !group.fields.length) return;
    const ok = await confirmDialog({
      title: `恢复「${group.label}」默认`,
      body: "这一组的所有字段会回到出厂默认值，尚未保存的其它分组修改会保留。",
      confirm: "恢复默认",
      danger: true,
      iconName: "refresh",
    });
    if (!ok) return;
    for (const field of group.fields) {
      setPath(draft, field.path, deepClone(field.default));
    }
    renderPanel();
    updateDirty();
  }

  return function unmount() {
    disposed = true;
    store.set({ settingsDirty: false });
  };
}
