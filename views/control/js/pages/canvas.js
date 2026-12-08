/* ==========================================================================
   Canvas · 生活画卷
   ========================================================================== */

import { store } from "../store.js";
import { BRUSH_SVG, SPRIG_SVG } from "../art.js";
import { runAction } from "../actions.js";
import { stateChart } from "../charts.js";
import {
  chineseDate,
  chineseMonth,
  dateMD,
  groupLogs,
  moodMeta,
  parseISO,
  timeHM,
  todayISO,
  toISO,
  weekdayCN,
  weekdayShort,
} from "../format.js";
import {
  button,
  clear,
  el,
  emptyState,
  icon,
  iconButton,
  openDrawer,
  pageSkeleton,
  toast,
} from "../ui.js";

export function mount(outlet) {
  let disposed = false;
  let loadToken = 0;
  let activeDrawer = null;
  let selected = store.get("date") || todayISO();
  let data = null;
  let dateInfo = [];
  let firstLoad = true;
  let popover = null;
  let popoverMonth = parseISO(selected);
  let outsideHandler = null;
  let calendarButton = null;
  let openedAt = 0;
  let resizeCloseHandler = null;
  let keyCloseHandler = null;

  outlet.append(pageSkeleton("canvas"));
  load(selected);

  const onResize = () => centerActiveDate();
  window.addEventListener("resize", onResize);

  async function load(dateISO) {
    const token = ++loadToken;
    const api = store.get("api");
    if (!api) return;

    if (!firstLoad && outlet.firstElementChild) {
      outlet.style.opacity = "0.45";
      outlet.style.pointerEvents = "none";
    }

    try {
      const [canvas, dates] = await Promise.all([
        api.get("canvas", { date: dateISO }),
        api.get("canvas/dates"),
      ]);
      if (disposed || token !== loadToken) return;
      data = canvas;
      dateInfo = dates?.dates || [];
      selected = canvas.date;
      store.set({ date: selected });
      if (canvas.is_today) {
        store.set({
          live: {
            ...store.get("live"),
            status: "ready",
            personaName: canvas.persona?.name || "常驻角色",
            mood: canvas.mood.label || "暂无情绪数据",
            location: canvas.state?.location || data.logs.at(-1)?.location || "",
            nextPulseAt: canvas.state?.next_wake_at || 0,
            nowTs: canvas.now_ts,
          },
        });
      }
      firstLoad = false;
      render();
    } catch (error) {
      if (disposed || token !== loadToken) return;
      store.set({ live: { ...store.get("live"), status: "error" } });
      outlet.style.opacity = "";
      outlet.style.pointerEvents = "";
      if (firstLoad) {
        clear(outlet);
        firstLoad = false;
      }
      renderError(error.message || "画卷没有展开，请稍后再试。");
    } finally {
      outlet.style.opacity = "";
      outlet.style.pointerEvents = "";
    }
  }

  function renderError(message) {
    clear(outlet);
    outlet.append(
      el(
        "div",
        { class: "card", style: { marginTop: "28px" } },
        emptyState({
          title: "数据获取失败",
          body: message,
          iconName: "cloudSun",
        }),
        el(
          "div",
          { style: { display: "flex", justifyContent: "center", paddingBottom: "26px" } },
          button({
            label: "重试",
            iconName: "refresh",
            onClick: () => {
              firstLoad = true;
              clear(outlet);
              outlet.append(pageSkeleton("canvas"));
              load(selected);
            },
          })
        )
      )
    );
  }

  function goDate(dateISO) {
    if (!dateISO || dateISO === selected) return;
    closeCalendar();
    load(dateISO);
  }

  function render() {
    if (!data) return;
    const dateObj = parseISO(data.date);
    clear(outlet);
    outlet.append(
      hero(dateObj),
      dateStrip(),
      el("div", { class: "canvas-grid" }, diaryCard(), evolutionCard()),
      chartCard(),
      strokesSection(),
      footer()
    );
    centerActiveDate();
  }

  function centerActiveDate() {
    requestAnimationFrame(() => {
      const strip = outlet.querySelector(".date-strip");
      const active = strip?.querySelector(".is-active");
      if (strip && active) {
        strip.scrollLeft =
          active.offsetLeft - strip.clientWidth / 2 + active.clientWidth / 2;
      }
    });
  }

  function hero(dateObj) {
    const mood = data.mood;
    const first = data.logs[0];
    const weather = data.weather || "";

    const readingBtn = el(
      "button",
      {
        class: "reading-btn",
        type: "button",
        title: "铺满内容区，安静地读 (Esc 收卷)",
        onclick: () => {
          document.documentElement.classList.add("is-reading");
          centerActiveDate();
          window.scrollTo({ top: 0, behavior: "smooth" });
          toast("已进入展卷 · 按 Esc 收卷", "info");
        },
      },
      icon("expand"),
      "展卷"
    );

    const prevBtn = iconButton("chevronLeft", "前一天", () => {
      if (data.prev_date) goDate(data.prev_date);
    });
    prevBtn.disabled = !data.prev_date;
    const nextBtn = iconButton("chevronRight", "后一天", () => {
      if (data.next_date) goDate(data.next_date);
    });
    nextBtn.disabled = !data.next_date;

    const controls = el(
      "div",
      { class: "hero-controls" },
      prevBtn,
      el(
        "div",
        { class: "popover-anchor" },
        iconButton("calendar", "选择日期", toggleCalendar)
      ),
      nextBtn,
      el("span", { class: "hero-controls__divider" }),
      readingBtn
    );

    const personaName = data.persona?.name || "常驻角色";
    const profile = el(
      "div",
      { class: "hero-profile" },
      el("img", {
        class: "hero-avatar",
        src: "./assets/roses-medallion.webp",
        alt: "",
        width: "44",
        height: "44",
      }),
      el(
        "div",
        { class: "hero-profile__text" },
        el("span", { class: "hero-name", text: personaName }),
        el(
          "span",
          { class: "hero-status" },
          el("i", {
            class: "hero-status__dot",
            dataset: mood.label ? { mood: moodMeta(mood.label).key } : {},
          }),
          mood.label || "暂无情绪数据"
        )
      )
    );

    const palette = el(
      "div",
      { class: "palette" },
      el("span", { class: "palette__label", text: "情绪色板" }),
      el(
        "div",
        { class: "swatches" },
        mood.palette.map((color) =>
          el("span", {
            class: "swatch",
            style: { background: color.hex },
            dataset: { name: `${color.name} ${color.hex}` },
            title: `${color.name} ${color.hex}`,
          })
        )
      )
    );

    const content = el(
      "div",
      { class: "hero-window__content" },
      profile,
      el(
        "div",
        { class: "canvas-hero__eyebrow" },
        icon("sun", "hero-weather"),
        `${dateObj.getFullYear()}`,
        el("span", { class: "sep" }),
        weekdayCN(dateObj),
        weather ? el("span", { class: "sep" }) : null,
        weather || null
      ),
      el(
        "h1",
        { class: "hero-title" },
        el("span", { class: "hero-title__text", text: chineseDate(dateObj) }),
        el("span", { class: "hero-seal", "aria-hidden": "true", text: sealChar() })
      ),
      el("div", { class: "hero-brush", "aria-hidden": "true", html: BRUSH_SVG }),
      el(
        "div",
        { class: "hero-meta" },
        el("span", { text: first ? `首条记录 ${timeHM(first.ts)}` : "当日暂无记录" }),
        el("span", {
          class: "mood-word",
          text: mood.label ? `· ${mood.label}` : "",
        }),
        el("span", { text: `· ${data.stats.moments} 个瞬间` })
      )
    );

    const side = el(
      "div",
      { class: "hero-window__side" },
      palette,
      controls
    );

    return el(
      "section",
      { class: "canvas-hero" },
      el(
        "div",
        { class: "hero-window" },
        el("div", { class: "hero-window__image", "aria-hidden": "true" }),
        el("span", {
          class: "hero-script",
          "aria-hidden": "true",
          text: "a life, painted",
        }),
        content,
        side
      )
    );
  }

  function sealChar() {
    if (!data.is_today || !data.now_ts) return "记";
    const hour = new Date(data.now_ts * 1000).getHours();
    if (hour < 11) return "晨";
    if (hour < 14) return "午";
    if (hour < 17) return "昼";
    if (hour < 19) return "暮";
    return "夜";
  }
  function dateStrip() {
    const cells = dateInfo.map((item) => {
      const dateObj = parseISO(item.date);
      const active = item.date === data.date;
      return el(
        "button",
        {
          class: [
            "date-cell",
            item.has_memory ? "has-memory" : "",
            item.date === todayISO() ? "is-today" : "",
            active ? "is-active" : "",
          ]
            .filter(Boolean)
            .join(" "),
          type: "button",
          "aria-label": `${chineseDate(dateObj)} ${weekdayCN(dateObj)}`,
          "aria-current": active ? "date" : null,
          onclick: () => goDate(item.date),
        },
        el("span", { class: "date-cell__w", text: `周${weekdayShort(dateObj)}` }),
        el("span", { class: "date-cell__d", text: String(dateObj.getDate()) }),
        el("span", { class: "date-cell__dot" })
      );
    });

    return el("div", { class: "date-strip fade-mask-x", role: "list" }, cells);
  }

  function diaryCard() {
    const memory = data.memory;
    const isToday = data.is_today;
    const persona = data.persona?.name || "常驻角色";

    const postcard = memory
      ? el(
          "figure",
          { class: "diary-postcard" },
          el("img", {
            src: "./assets/roses-postcard.webp",
            alt: "",
            loading: "lazy",
          })
        )
      : null;

    const head = el(
      "div",
      { class: "diary-card__head" },
      el("div", { class: "kicker" }, memory ? (isToday ? "今日自述" : "当日自述") : isToday ? "现场记录" : "这一天"),
      memory
        ? el("span", {
            class: "diary-time",
            text: `${timeHM(memory.created_at)} 写下`,
          })
        : el("span", { class: "diary-time", text: isToday ? "尚未复盘" : "没有成篇的日记" })
    );

    let body;
    if (memory) {
      body = el("p", { class: "diary-text", text: memory.summary });
    } else if (data.logs.length) {
      const notes = data.logs.slice(-4);
      body = el(
        "div",
        { class: "live-notes" },
        notes.map((entry) =>
          el(
            "div",
            { class: "live-note" },
            el("span", { class: "live-note__time", text: timeHM(entry.ts) }),
            el(
              "span",
              { class: "live-note__text" },
              entry.action,
              entry.inner_thought
                ? el("em", { text: ` · ${entry.inner_thought}` })
                : null
            )
          )
        )
      );

      if (isToday) {
        const reflectBtn = button({
          label: "现在复盘",
          iconName: "feather",
          variant: "primary",
          size: "btn--sm",
          onClick: () => reflectNow(reflectBtn),
        });
        body.append(
          el(
            "div",
            { class: "diary-note" },
            "当日暂无复盘日记。可根据已有记录发起复盘，生成成功后显示在这里。",
            el("div", { style: { marginTop: "10px" } }, reflectBtn)
          )
        );
      } else {
        body.append(
          el(
            "div",
            { class: "diary-note" },
            "这一天没有留下成篇的日记，只有几段现场记录。"
          )
        );
      }
    } else {
      body = emptyState({
        title: "当日暂无记录",
        body: "当前日期没有生活日志或复盘日记。",
        iconName: "cloudSun",
      });
    }

    return el(
      "article",
      { class: `card diary-card ${memory ? "diary-card--memory" : ""}`.trim() },
      el("span", { class: "diary-ornament", "aria-hidden": "true", text: "“" }),
      el("span", { class: "diary-sprig", "aria-hidden": "true", html: SPRIG_SVG }),
      postcard,
      head,
      body,
      memory
        ? el("div", {
            class: "diary-postcard-space",
            "aria-hidden": "true",
          })
        : null,
      memory
        ? el(
            "div",
            { class: "diary-sign" },
            el("span", { class: "diary-sign__line" }),
            el("span", { text: persona }),
            el("span", {
              class: "diary-seal",
              "aria-hidden": "true",
              text: persona.trim().slice(-1) || "记",
            })
          )
        : null
    );
  }

  async function reflectNow(buttonNode) {
    if (!buttonNode) return;
    buttonNode.disabled = true;
    buttonNode.classList.add("is-busy");
    buttonNode.querySelector("svg")?.classList.add("spin");
    try {
      const result = await runAction("canvas.reflect");
      if (result?.cancelled) return;
      await load(selected);
    } catch (error) {
      // runAction already surfaced the error toast.
    } finally {
      buttonNode.disabled = false;
      buttonNode.classList.remove("is-busy");
      buttonNode.querySelector("svg")?.classList.remove("spin");
    }
  }

  function evolutionCard() {
    const changes = data.evolution?.changes || [];
    const current = data.evolution?.current || {};
    const isToday = data.is_today;

    const items = changes.map((change) => {
      const fieldLabel =
        { traits: "性格", habits: "习惯", obsessions: "惦记" }[change.field] || change.field;
      const chip = !change.before
        ? { cls: "chip--new", text: "新", icon: "spark" }
        : !change.after
          ? { cls: "chip--fade", text: "淡了", icon: "moon" }
          : { cls: "chip--change", text: "改变", icon: "feather" };
      const tone =
        { traits: "sage", habits: "gold", obsessions: "rose" }[change.field] || "mist";
      return el(
        "div",
        { class: `evo-item evo-item--${tone}` },
        el(
          "div",
          { class: "evo-item__top" },
          el("span", { class: "evo-field", text: fieldLabel }),
          el(
            "span",
            { class: `chip ${chip.cls}` },
            icon(chip.icon),
            chip.text
          )
        ),
        change.after
          ? el("p", { class: "evo-after", text: change.after })
          : el("p", { class: "evo-empty", text: "该项内容已清除" }),
        change.before && change.after
          ? el("p", { class: "evo-before", text: change.before })
          : null
      );
    });

    if (!items.length) {
      const values = [
        ["性格", current.traits],
        ["习惯", current.habits],
        ["惦记", current.obsessions],
      ].filter(([, value]) => value);
      if (isToday && values.length) {
        items.push(
          ...values.map(([label, value]) =>
            el(
              "div",
              { class: `evo-item evo-item--${{ 性格: "sage", 习惯: "gold", 惦记: "rose" }[label] || "mist"}` },
              el("div", { class: "evo-item__top" }, el("span", { class: "evo-field", text: label })),
              el("p", { class: "evo-after", text: value }),
              el("p", { class: "evo-before", text: "当日暂无变更记录" })
            )
          )
        );
      } else {
        items.push(
          el(
            "div",
            { class: "evo-item" },
            el("div", { class: "evo-item__top" }, el("span", { class: "evo-field", text: "自我演化" })),
            el("p", {
              class: "evo-empty",
              text: "当日暂无演化记录。",
            })
          )
        );
      }
    }

    const milestone = isToday ? data.milestones?.[0] : null;

    return el(
      "article",
      { class: "card evo-card" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: isToday ? "今日变化" : "这一天的变化" }),
          el("div", {
            class: "card__hint",
            text: "来自本机保存的自我演化档案",
          })
        ),
        isToday
          ? el(
              "button",
              {
                class: "section-link",
                type: "button",
                onclick: showHistory,
              },
              "查看年轮",
              icon("arrowRight")
            )
          : null
      ),
      el(
        "div",
        { class: "card__body" },
        items,
        milestone
          ? el(
              "div",
              { class: "milestone" },
              el("span", { class: "milestone__seal" }, icon("spark")),
              el(
                "span",
                null,
                el("strong", { text: "生命印记" }),
                milestone.content
              )
            )
          : null
      )
    );
  }

  async function showHistory() {
    try {
      const api = store.get("api");
      const result = await api.get("evolution/history");
      const items = (result.items || []).slice().reverse();
      const content = items.length
        ? el(
            "div",
            null,
            el("p", {
              class: "settings-group-desc",
              style: { marginBottom: "14px" },
              text: "每一次复盘都可能让性格、习惯或惦记轻轻偏移一点。这里是留下的年轮。",
            }),
            el(
              "div",
              { class: "detail-list" },
              items.map((item) =>
                el(
                  "div",
                  { class: "detail-row" },
                  el("span", {
                    class: "detail-row__k",
                    text: dateMD(item.created_at).replace("-", "."),
                  }),
                  el(
                    "div",
                    { class: "detail-row__v" },
                    item.traits
                      ? el("div", null, el("span", { class: "evo-field", text: "性格 " }), item.traits)
                      : null,
                    item.habits
                      ? el("div", null, el("span", { class: "evo-field", text: "习惯 " }), item.habits)
                      : null,
                    item.obsessions
                      ? el("div", null, el("span", { class: "evo-field", text: "惦记 " }), item.obsessions)
                      : null,
                    !item.traits && !item.habits && !item.obsessions
                      ? el("span", { class: "faint", text: "空白的一页" })
                      : null
                  )
                )
              )
            )
          )
        : emptyState({
            title: "还没有演化年轮",
            body: "每次睡前复盘后，性格、习惯或惦记的微小偏移会留在这里。",
            iconName: "feather",
          });
      activeDrawer?.close();
      activeDrawer = openDrawer({ title: "自我演化年轮", content });
    } catch (error) {
      toast(error.message || "年轮暂时打不开", "danger");
    }
  }

  function chartCard() {
    const shell = el("div", { class: "chart-shell" });
    const legend = el(
      "div",
      { class: "chart-legend" },
      el(
        "span",
        { class: "legend-item" },
        el("i", { class: "legend-dot", style: { "--legend": "var(--chart-energy)" } }),
        "精力"
      ),
      el(
        "span",
        { class: "legend-item" },
        el("i", { class: "legend-dot", style: { "--legend": "var(--chart-social)" } }),
        "社交电量"
      ),
      el(
        "span",
        { class: "legend-item" },
        el("i", { class: "legend-dot", style: { "--legend": "var(--chart-boredom)" } }),
        "无聊度"
      ),
      el("span", { class: "legend-item" }, el("i", { class: "legend-dot legend-dot--band" }), "睡眠")
    );

    const card = el(
      "section",
      { class: "card chart-card" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "心绪光影" }),
          el("div", {
            class: "card__hint",
            text: "精力、社交电量与无聊度，在一天里慢慢流动",
          })
        ),
        legend
      ),
      el("div", { class: "card__body" }, shell)
    );

    if (!data.state_series?.length) {
      shell.append(emptyState({
        title: "当日暂无状态采样",
        body: "有状态采样后将在这里显示曲线。",
        iconName: "feather",
      }));
      return card;
    }

    requestAnimationFrame(() => {
      if (disposed) return;
      stateChart(shell, data.state_series, {
        sleepSpans: data.sleep_spans,
        date: data.date,
      });
    });
    return card;
  }

  function strokesSection() {
    const groups = groupLogs(data.logs);
    const groupNodes = groups.map((group) => {
      const range = `${timeHM(group.entries[0].ts)} — ${timeHM(group.entries[group.entries.length - 1].ts)}`;
      return el(
        "div",
        { class: "stroke-group" },
        el(
          "div",
          { class: "stroke-group__head" },
          el(
            "span",
            { class: `stroke-group__title stroke-group__title--${group.key}` },
            icon(group.icon),
            group.label
          ),
          el("span", { class: "stroke-group__range", text: range }),
          el("span", { class: "stroke-group__line" })
        ),
        el(
          "div",
          { class: "stroke-group__items" },
          group.entries.map((entry) => stroke(entry))
        )
      );
    });

    return el(
      "section",
      { class: "card strokes" },
      el(
        "div",
        { class: "section-head" },
        el(
          "div",
          null,
          el("h2", { class: "section-title", text: "今日笔触" }),
          el("div", {
            class: "section-sub",
            text: groups.length
              ? `${data.stats.moments} 个瞬间 · 从${groups[0].label}到${groups.at(-1).label}`
              : "0 条生活日志",
          })
        )
      ),
      groupNodes.length
        ? groupNodes
        : emptyState({
            title: "当日暂无生活日志",
            body: "此处仅显示当前日期已保存的记录。",
            iconName: "feather",
          })
    );
  }

  function stroke(entry) {
    const meta = moodMeta(entry.mood_label);
    return el(
      "article",
      { class: "stroke", dataset: { mood: meta.key } },
      el("time", { class: "stroke__time", text: timeHM(entry.ts) }),
      el("div", { class: "stroke__rail" }, el("span", { class: "stroke__dot" })),
      el(
        "div",
        { class: "stroke__body" },
        el(
          "div",
          { class: "stroke__meta" },
          el("span", { class: "stroke__loc", text: entry.location }),
          el("span", { class: "stroke__mood", text: entry.mood_label })
        ),
        el("p", { class: "stroke__action", text: entry.action }),
        entry.inner_thought
          ? el("p", { class: "stroke__thought", text: entry.inner_thought })
          : null,
        entry.spoken_text
          ? el(
              "blockquote",
              { class: "speech" },
              el("span", { class: "speech__label", text: "主动开口" }),
              entry.spoken_text
            )
          : null
      )
    );
  }

  function footer() {
    const parts = [
      `${data.stats.moments} 个瞬间`,
      `${data.stats.proactive} 次主动开口`,
      `清醒 ${data.stats.awake_hours} 小时`,
    ];
    return el(
      "footer",
      { class: "canvas-foot" },
      el(
        "div",
        { class: "canvas-foot__inner" },
        parts.flatMap((text, index) =>
          index === 0
            ? [text]
            : [el("span", { class: "canvas-foot__sep" }), text]
        )
      )
    );
  }

  /* --- calendar ---------------------------------------------------------- */

  function toggleCalendar() {
    if (popover) {
      closeCalendar();
      return;
    }
    const anchor = outlet.querySelector(".hero-controls .popover-anchor");
    calendarButton = anchor?.querySelector("button") || null;
    if (!calendarButton) return;
    popoverMonth = parseISO(data.date);
    popover = buildCalendar();
    popover.classList.add("calendar-pop--portal");
    document.body.append(popover);
    positionCalendar();
    openedAt = performance.now();

    setTimeout(() => {
      outsideHandler = (event) => {
        if (!popover) return;
        if (performance.now() - openedAt < 350) return;
        if (
          popover.contains(event.target) ||
          event.target.closest(".hero-controls")
        ) {
          return;
        }
        closeCalendar();
      };
      document.addEventListener("pointerdown", outsideHandler);
    }, 0);

    keyCloseHandler = (event) => {
      if (event.key === "Escape" && popover) {
        event.preventDefault();
        closeCalendar();
      }
    };
    resizeCloseHandler = () => closeCalendar();
    window.addEventListener("resize", resizeCloseHandler);
    document.addEventListener("keydown", keyCloseHandler);
  }

  function positionCalendar() {
    if (!popover || !calendarButton) return;
    const width = Math.min(292, window.innerWidth - 24);
    const rect = calendarButton.getBoundingClientRect();
    const height = popover.offsetHeight || 332;
    let left = rect.right - width;
    left = Math.max(12, Math.min(left, window.innerWidth - width - 12));
    let top = rect.bottom + 10;
    if (top + height > window.innerHeight - 12) {
      top = Math.max(12, rect.top - height - 10);
    }
    popover.style.width = `${width}px`;
    popover.style.left = `${left}px`;
    popover.style.top = `${top}px`;
  }

  function rebuildCalendar() {
    const next = buildCalendar();
    next.classList.add("calendar-pop--portal");
    popover?.replaceWith(next);
    popover = next;
    positionCalendar();
  }

  function closeCalendar() {
    if (outsideHandler) {
      document.removeEventListener("pointerdown", outsideHandler);
      outsideHandler = null;
    }
    if (resizeCloseHandler) {
      window.removeEventListener("resize", resizeCloseHandler);
      resizeCloseHandler = null;
    }
    if (keyCloseHandler) {
      document.removeEventListener("keydown", keyCloseHandler);
      keyCloseHandler = null;
    }
    popover?.remove();
    popover = null;
    calendarButton = null;
  }

  function buildCalendar() {
    const year = popoverMonth.getFullYear();
    const month = popoverMonth.getMonth();
    const first = new Date(year, month, 1);
    const startOffset = (first.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const memorySet = new Set(dateInfo.filter((item) => item.has_memory).map((item) => item.date));
    const today = todayISO();

    const head = el(
      "div",
      { class: "calendar-pop__head" },
      iconButton("chevronLeft", "上个月", () => {
        popoverMonth = new Date(year, month - 1, 1);
        rebuildCalendar();
      }, "btn--sm"),
      el("div", { class: "calendar-pop__month", text: `${year} 年 ${chineseMonth(popoverMonth)}` }),
      iconButton("chevronRight", "下个月", () => {
        popoverMonth = new Date(year, month + 1, 1);
        rebuildCalendar();
      }, "btn--sm")
    );

    const grid = el(
      "div",
      { class: "calendar-grid" },
      ["一", "二", "三", "四", "五", "六", "日"].map((dow) =>
        el("div", { class: "calendar-grid__dow", text: dow })
      )
    );

    for (let i = 0; i < startOffset; i += 1) {
      grid.append(el("span"));
    }

    for (let day = 1; day <= daysInMonth; day += 1) {
      const iso = toISO(new Date(year, month, day));
      const future = iso > today;
      const isToday = iso === today;
      const active = iso === data.date;
      grid.append(
        el(
          "button",
          {
            class: [
              "calendar-day",
              future ? "is-muted" : "",
              isToday ? "is-today" : "",
              active ? "is-active" : "",
              memorySet.has(iso) ? "has-memory" : "",
            ]
              .filter(Boolean)
              .join(" "),
            type: "button",
            disabled: future || null,
            "aria-label": iso,
            onclick: () => {
              closeCalendar();
              goDate(iso);
            },
          },
          String(day)
        )
      );
    }

    return el(
      "div",
      { class: "calendar-pop", role: "dialog", "aria-label": "选择日期" },
      head,
      grid,
      el(
        "div",
        { class: "calendar-pop__foot" },
        el("span", { class: "faint", text: "有日记忆的日子带一个小点" }),
        el(
          "button",
          {
            class: "section-link",
            type: "button",
            onclick: () => {
              closeCalendar();
              goDate(todayISO());
            },
          },
          "回到今天",
          icon("arrowRight")
        )
      )
    );
  }

  return function unmount() {
    disposed = true;
    loadToken += 1;
    window.removeEventListener("resize", onResize);
    closeCalendar();
    activeDrawer?.close();
    activeDrawer = null;
    outlet.style.opacity = "";
    outlet.style.pointerEvents = "";
  };
}
