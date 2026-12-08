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
    label: "模型设置",
    icon: "spark",
    title: "模型设置",
    desc: "",
    fields: [
      {
        path: "providers.decision_provider_id",
        label: "后台决策模型",
        hint: "留空则跟随默认 Provider。",
        type: "provider",
        default: "",
      },
      {
        path: "providers.chat_provider_id",
        label: "主动消息与复盘模型",
        hint: "留空则回退到默认 Provider。",
        type: "provider",
        default: "",
      },
      {
        path: "providers.request_timeout_seconds",
        label: "模型请求超时",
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
    label: "作息与记录",
    icon: "clock",
    title: "作息与记录",
    desc: "",
    fields: [
      {
        path: "schedule.tick_interval_seconds",
        label: "生活状态更新间隔",
        hint: "后台按此间隔更新精力、情绪等状态；状态更新本身不调用模型。",
        type: "number",
        unit: "秒",
        min: 10,
        max: 600,
        default: 60,
      },
      {
        path: "schedule.min_wake_interval_minutes",
        label: "清醒时最短思考间隔",
        type: "number",
        unit: "分钟",
        min: 1,
        max: 180,
        default: 10,
      },
      {
        path: "schedule.max_wake_interval_minutes",
        label: "清醒时最长思考间隔",
        type: "number",
        unit: "分钟",
        min: 5,
        max: 1440,
        default: 180,
      },
      {
        path: "schedule.max_sleep_minutes",
        label: "单次睡眠最长时长",
        type: "number",
        unit: "分钟",
        min: 60,
        max: 1440,
        default: 720,
      },
      {
        path: "schedule.mind_thread_ttl_hours",
        label: "未完成念头自动遗忘时间",
        type: "number",
        unit: "小时",
        min: 1,
        max: 720,
        default: 48,
      },
      {
        path: "schedule.life_log_retention_days",
        label: "生活日志保留天数",
        type: "number",
        unit: "天",
        min: 7,
        max: 3650,
        default: 90,
      },
      {
        path: "schedule.mind_thread_retention_days",
        label: "已结束念头保留天数",
        type: "number",
        unit: "天",
        min: 1,
        max: 3650,
        default: 30,
      },
      {
        path: "schedule.state_snapshot_interval_minutes",
        label: "状态曲线采样间隔",
        hint: "定期保存状态数据，用于控制面板的状态曲线；0 表示关闭。",
        type: "number",
        unit: "分钟",
        min: 0,
        max: 1440,
        default: 5,
        isNew: true,
      },
      {
        path: "schedule.state_snapshot_retention_days",
        label: "状态曲线数据保留天数",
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
    label: "聊天与主动消息",
    icon: "heart",
    title: "聊天与主动消息",
    desc: "",
    fields: [
      {
        path: "social.blocked_umos",
        label: "免打扰会话列表",
        hint: "填写会话标识（UMO），也可通过管理员指令 /rc mute 或 /rc unmute 管理。",
        type: "tags",
        placeholder: "aiocqhttp:GroupMessage:…",
        default: [],
        wide: true,
      },
      {
        path: "social.group_cooldown_minutes",
        label: "同一会话主动发言间隔",
        type: "number",
        unit: "分钟",
        min: 0,
        max: 1440,
        default: 90,
      },
      {
        path: "social.daily_proactive_limit",
        label: "同一会话每日主动发言上限",
        hint: "-1 表示不限次数，0 表示禁用。",
        type: "number",
        unit: "次",
        min: -1,
        max: 100,
        default: 3,
      },
      {
        path: "social.enable_bystander_listener",
        label: "启用会话旁听",
        hint: "收集非免打扰会话的近期消息，供后台了解聊天近况。",
        type: "bool",
        default: true,
      },
      {
        path: "social.enable_passive_state_injection",
        label: "回复时感知当前生活状态",
        type: "bool",
        default: true,
      },
      {
        path: "social.sleep_suppress_replies",
        label: "睡眠时暂缓回复",
        hint: "睡眠时暂存收到的 @，醒来后再补回；以 / 开头的管理员指令仍正常处理。",
        type: "bool",
        default: true,
      },
      {
        path: "social.free_will_reply",
        label: "允许清醒时延迟回复",
        hint: "清醒时也可因精力不足、社交电量低或正在专注而暂缓回复 @。",
        type: "bool",
        default: true,
      },
      {
        path: "social.allow_bystander_chime_in",
        label: "允许群聊未被 @ 时主动参与",
        type: "bool",
        default: true,
      },
      {
        path: "social.multi_bubble_enabled",
        label: "允许主动消息分条发送",
        type: "bool",
        default: true,
      },
      {
        path: "social.bubble_delay_seconds",
        label: "分条消息发送间隔",
        type: "number",
        unit: "秒",
        min: 0,
        max: 3,
        step: 0.1,
        default: 0.6,
      },
      {
        path: "social.passive_life_anchor_minutes",
        label: "聊天经历记录间隔",
        hint: "将日常聊天记入自身生活日志的最短间隔，按会话分别计算；0 表示关闭。",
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
    label: "外部信息",
    icon: "wind",
    title: "外部信息",
    desc: "",
    fields: [
      {
        path: "external.enabled",
        label: "启用外部信息获取",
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
        label: "搜索 API 密钥",
        type: "password",
        default: "",
      },
      {
        path: "external.search_api_method",
        label: "搜索请求方式",
        type: "select",
        options: [
          { value: "auto", label: "自动判断" },
          { value: "post_json", label: "POST JSON" },
          { value: "get", label: "GET 查询参数" },
        ],
        default: "auto",
      },
      {
        path: "external.weather_enabled",
        label: "启用天气信息",
        hint: "需要同时填写经纬度。",
        type: "bool",
        default: true,
      },
      {
        path: "external.weather_latitude",
        label: "天气地点纬度",
        type: "number",
        min: -90,
        max: 90,
        step: 0.0001,
        default: 30.27,
      },
      {
        path: "external.weather_longitude",
        label: "天气地点经度",
        type: "number",
        min: -180,
        max: 180,
        step: 0.0001,
        default: 120.15,
      },
      {
        path: "external.weather_location_name",
        label: "天气地点名称",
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
        label: "RSS / Atom 订阅地址",
        type: "tags",
        placeholder: "https://example.com/feed.xml",
        default: [],
        wide: true,
      },
      {
        path: "external.refresh_minutes",
        label: "外部信息刷新间隔",
        type: "number",
        unit: "分钟",
        min: 5,
        max: 1440,
        default: 30,
      },
      {
        path: "external.max_sparks",
        label: "每次最多获取的资讯条数",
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
    label: "每日复盘与记忆",
    icon: "moon",
    title: "每日复盘与记忆",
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
        label: "每日复盘时间",
        type: "number",
        unit: "点",
        min: 0,
        max: 23,
        default: 23,
      },
      {
        path: "reflect.max_logs",
        label: "复盘最多读取日志条数",
        type: "number",
        unit: "条",
        min: 10,
        max: 2000,
        default: 400,
      },
      {
        path: "reflect.max_retries",
        label: "复盘失败重试上限",
        hint: "首次失败后每隔至少 5 分钟重试；0 为不自动重试。次数按复盘日期保存，重启不重置。手动复盘会重新开始该日期的重试预算。失败不会生成日记忆或演化记录。",
        type: "number",
        unit: "次",
        min: 0,
        max: 20,
        default: 3,
      },
      {
        path: "reflect.max_life_memories",
        label: "长期生活记忆条数上限",
        type: "number",
        unit: "条",
        min: 5,
        max: 200,
        default: 40,
      },
      {
        path: "reflect.enable_session_impressions",
        label: "启用会话与群友印象记录",
        hint: "已安装专用记忆插件时建议关闭。",
        type: "bool",
        default: false,
      },
      {
        path: "reflect.impression_max_chars",
        label: "单条印象字数上限",
        type: "number",
        unit: "字",
        min: 30,
        max: 300,
        default: 120,
      },
      {
        path: "reflect.enable_self_evolution",
        label: "允许复盘后调整自身设定",
        type: "bool",
        default: true,
      },
    ],
  },
  {
    key: "attention_drift",
    label: "对话联想风格",
    icon: "spark",
    title: "对话联想风格",
    desc: "",
    fields: [
      {
        path: "attention_drift.enabled",
        label: "启用对话联想风格",
        type: "bool",
        default: true,
        isNew: true,
      },
      {
        path: "attention_drift.group_enabled",
        label: "启用群聊联想风格",
        type: "bool",
        default: true,
      },
      {
        path: "attention_drift.group_drift_level",
        label: "群聊联想幅度",
        type: "select",
        options: [
          { value: "subtle", label: "轻微联想" },
          { value: "active", label: "活跃联想" },
          { value: "scattered", label: "明显发散" },
          { value: "wild", label: "大幅跳跃" },
        ],
        default: "active",
      },
      {
        path: "attention_drift.group_anchor_policy",
        label: "群聊话题回归方式",
        type: "select",
        options: [
          { value: "strict", label: "及时回到原话题" },
          { value: "balanced", label: "适度展开后回归" },
          { value: "loose", label: "自由延伸相关话题" },
        ],
        default: "balanced",
      },
      {
        path: "attention_drift.group_reaction_style",
        label: "群聊简短反应风格",
        type: "select",
        options: [
          { value: "reserved", label: "克制" },
          { value: "natural", label: "自然" },
          { value: "lively", label: "活泼" },
        ],
        default: "natural",
      },
      {
        path: "attention_drift.private_enabled",
        label: "启用私聊联想风格",
        type: "bool",
        default: true,
      },
      {
        path: "attention_drift.private_drift_level",
        label: "私聊联想幅度",
        type: "select",
        options: [
          { value: "subtle", label: "轻微联想" },
          { value: "active", label: "活跃联想" },
          { value: "scattered", label: "明显发散" },
          { value: "wild", label: "大幅跳跃" },
        ],
        default: "subtle",
      },
      {
        path: "attention_drift.private_anchor_policy",
        label: "私聊话题回归方式",
        type: "select",
        options: [
          { value: "strict", label: "及时回到原话题" },
          { value: "balanced", label: "适度展开后回归" },
          { value: "loose", label: "自由延伸相关话题" },
        ],
        default: "strict",
      },
      {
        path: "attention_drift.private_reaction_style",
        label: "私聊简短反应风格",
        type: "select",
        options: [
          { value: "reserved", label: "克制" },
          { value: "natural", label: "自然" },
          { value: "lively", label: "活泼" },
        ],
        default: "reserved",
      },
    ],
  },
  {
    key: "session_absence",
    label: "久别感知",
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
        label: "触发久别感知的最短间隔",
        type: "number",
        unit: "秒",
        min: 0,
        max: 604800,
        step: 60,
        default: 3600,
      },
      {
        path: "session_absence.repeat_rounds",
        label: "久别感知冷却轮数",
        hint: "触发一次后，接下来多少轮对话不再添加久别提示；0 表示不设冷却轮数。",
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
    label: "调试与日志",
    icon: "shield",
    title: "调试与日志",
    desc: "",
    fields: [
      {
        path: "debug.dry_run",
        label: "演练模式",
        hint: "用于调试和观察后台行为。开启后，作息、情绪与活动仍会推进，也会调用模型、生成拟发送内容并记录日志，因此仍可能消耗 Token；主动消息和延迟补回不会实际发送，正常聊天仍可回复，不会因睡眠或低精力被挂起。关闭后才会实际主动发言，并可启用睡眠或低精力时的延迟回复；发送仍受黑名单、冷却时间和每日限额约束。",
        type: "bool",
        default: true,
      },
      {
        path: "debug.log_heartbeat",
        label: "记录后台循环日志",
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
            title: "数据获取失败",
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
        "状态曲线采样",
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
