/* ==========================================================================
   Life · 生活
   ========================================================================== */

import { store } from "../store.js";
import { runAction } from "../actions.js";
import { barChart } from "../charts.js";
import {
  dateMD,
  moodMeta,
  numberText,
  timeHM,
  todayISO,
} from "../format.js";
import {
  button,
  clear,
  confirmDialog,
  el,
  emptyState,
  icon,
  iconButton,
  openDrawer,
  pageSkeleton,
  segmented,
  toast,
} from "../ui.js";

export function mount(outlet) {
  let disposed = false;
  let data = null;
  let shell = null;
  let listWrap = null;
  let pagerWrap = null;
  let chartWrap = null;
  let chartHint = null;
  let countNode = null;
  let listHint = null;
  let searchInput = null;
  let moodSelect = null;
  let umoSelect = null;
  let searchTimer = null;
  let loadToken = 0;
  let activeDrawer = null;

  const query = {
    range: "7",
    mood: "",
    umo: "",
    keyword: "",
    proactive: "",
    page: 1,
    page_size: 12,
  };

  outlet.append(pageSkeleton("life"));
  boot();

  async function boot() {
    try {
      data = await store.get("api").get("logs", { ...query });
      if (disposed) return;
      buildShell();
      renderResults();
    } catch (error) {
      if (disposed) return;
      clear(outlet);
      outlet.append(
        el(
          "div",
          { class: "card", style: { marginTop: "28px" } },
          emptyState({
            title: "生活流没有打开",
            body: error.message || "请稍后重试。",
            iconName: "cloudSun",
          })
        )
      );
    }
  }

  function buildShell() {
    clear(outlet);
    countNode = el("span", { class: "filter-bar__count" });
    searchInput = el("input", {
      class: "input input--search",
      type: "search",
      placeholder: "搜索动作、独白或原话",
      "aria-label": "搜索生活记录",
      oninput: () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => {
          query.keyword = searchInput.value.trim();
          query.page = 1;
          reload();
        }, 280);
      },
    });

    const proactiveBtn = el(
      "button",
      {
        class: "chip",
        type: "button",
        "aria-pressed": "false",
        onclick: () => {
          const on = proactiveBtn.getAttribute("aria-pressed") !== "true";
          proactiveBtn.setAttribute("aria-pressed", on ? "true" : "false");
          proactiveBtn.classList.toggle("chip--rose", on);
          query.proactive = on ? "1" : "";
          query.page = 1;
          reload();
        },
      },
      icon("spark"),
      "只看主动开口"
    );

    moodSelect = el(
      "select",
      {
        class: "select",
        "aria-label": "按心情筛选",
        onchange: () => {
          query.mood = moodSelect.value;
          query.page = 1;
          reload();
        },
      },
      el("option", { value: "", text: "所有心情" }),
      (data.filters?.moods || []).map((mood) =>
        el("option", { value: mood, text: mood })
      )
    );

    umoSelect = el(
      "select",
      {
        class: "select",
        "aria-label": "按会话筛选",
        onchange: () => {
          query.umo = umoSelect.value;
          query.page = 1;
          reload();
        },
      },
      el("option", { value: "", text: "所有会话" }),
      (data.filters?.umos || []).map((umo) =>
        el("option", { value: umo.value, text: umo.label })
      )
    );

    const filterBar = el(
      "div",
      { class: "card filter-bar" },
      segmented(
        [
          { value: "today", label: "今天" },
          { value: "7", label: "近 7 天" },
          { value: "30", label: "近 30 天" },
          { value: "90", label: "近 90 天" },
        ],
        query.range,
        (value) => {
          query.range = value;
          query.page = 1;
          reload();
        }
      ),
      moodSelect,
      umoSelect,
      proactiveBtn,
      el("span", { class: "filter-bar__spacer" }),
      searchInput,
      countNode
    );

    const chartCard = el(
      "div",
      { class: "card life-chart" },
      el(
        "div",
        { class: "card__head" },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "近十四天" }),
          (chartHint = el("div", { class: "card__hint", text: "生活记录与主动开口的起伏" }))
        ),
        el(
          "div",
          { class: "chart-legend" },
          el(
            "span",
            { class: "legend-item" },
            el("i", { class: "legend-dot", style: { "--legend": "var(--chart-social)" } }),
            "生活记录"
          ),
          el(
            "span",
            { class: "legend-item" },
            el("i", { class: "legend-dot", style: { "--legend": "var(--accent)" } }),
            "主动开口"
          )
        )
      ),
      el("div", { class: "card__body" }, (chartWrap = el("div", { class: "bar-chart" })))
    );

    const listCard = el(
      "div",
      { class: "card life-card" },
      el(
        "div",
        { class: "card__head", style: { paddingBottom: "16px" } },
        el(
          "div",
          null,
          el("div", { class: "card__title", text: "生活流" }),
          (listHint = el("div", { class: "card__hint", text: "按时间倒序" }))
        )
      ),
      (listWrap = el("div", { class: "life-list" })),
      (pagerWrap = el("div", { class: "pager" }))
    );

    shell = el(
      "div",
      null,
      pageHead(),
      filterBar,
      chartCard,
      listCard
    );
    outlet.append(shell);
  }

  function pageHead() {
    return el(
      "div",
      { class: "page-head" },
      el(
        "div",
        { class: "page-head__text" },
        el("div", { class: "kicker", text: "回看" }),
        el("h1", { class: "page-title", text: "生活" }),
        el("p", {
          class: "page-sub",
          text: "所有被记下来的瞬间，都可以回看、筛选、带走。",
        })
      ),
      el(
        "div",
        { class: "page-actions" },
        button({
          label: "导出 JSON",
          iconName: "download",
          size: "btn--sm",
          onClick: () => exportData("json"),
        }),
        button({
          label: "导出 CSV",
          iconName: "download",
          size: "btn--sm",
          onClick: () => exportData("csv"),
        }),
        button({
          label: "清理旧记录",
          iconName: "trash",
          size: "btn--sm",
          variant: "btn--danger",
          onClick: pruneOld,
        })
      )
    );
  }

  async function reload() {
    const token = ++loadToken;
    if (listWrap) listWrap.style.opacity = "0.45";
    try {
      const next = await store.get("api").get("logs", { ...query });
      if (disposed || token !== loadToken) return;
      data = next;
      query.page = next.page || 1;
      syncFilterSelects();
      renderResults();
    } catch (error) {
      if (!disposed && token === loadToken) {
        toast(error.message || "筛选失败", "danger");
      }
    } finally {
      if (token === loadToken && listWrap) listWrap.style.opacity = "";
    }
  }

  function syncFilterSelects() {
    if (moodSelect && Array.isArray(data?.filters?.moods)) {
      const current = query.mood;
      const options = [el("option", { value: "", text: "所有心情" })];
      for (const mood of data.filters.moods) {
        options.push(el("option", { value: mood, text: mood }));
      }
      if (current && !data.filters.moods.includes(current)) {
        options.push(el("option", { value: current, text: current }));
      }
      moodSelect.replaceChildren(...options);
      moodSelect.value = current;
    }
    if (umoSelect && Array.isArray(data?.filters?.umos)) {
      const current = query.umo;
      const options = [el("option", { value: "", text: "所有会话" })];
      for (const umo of data.filters.umos) {
        options.push(el("option", { value: umo.value, text: umo.label }));
      }
      if (current && !data.filters.umos.some((u) => u.value === current)) {
        options.push(el("option", { value: current, text: current }));
      }
      umoSelect.replaceChildren(...options);
      umoSelect.value = current;
    }
  }

  function renderResults() {
    if (countNode) countNode.textContent = `共 ${data.total} 条`;
    if (listHint) {
      listHint.textContent = `按时间倒序 · 共 ${data.total} 条 · 当前第 ${data.page} 页`;
    }
    renderChart();
    renderList();
    renderPager();
  }

  function renderChart() {
    if (!chartWrap) return;
    barChart(chartWrap, data.stats);
    if (chartHint) {
      const total = data.stats.reduce((sum, item) => sum + item.count, 0);
      const tokens = data.stats.reduce((sum, item) => sum + item.tokens, 0);
      chartHint.textContent = `14 天共 ${total} 条记录 · ${numberText(tokens)} Token`;
    }
  }

  function renderList() {
    if (!listWrap) return;
    clear(listWrap);
    if (!data.logs.length) {
      listWrap.append(
        emptyState({
          title: "这一段日子里没有记录",
          body: "换一个筛选条件，或者让时间再走一会儿。",
          iconName: "leaf",
        })
      );
      return;
    }

    for (const entry of data.logs) {
      const mood = moodMeta(entry.mood_label);
      listWrap.append(
        el(
          "button",
          {
            class: "life-row",
            type: "button",
            onclick: () => openDetail(entry),
          },
          el(
            "span",
            { class: "life-row__time" },
            el("strong", { text: timeHM(entry.ts) }),
            el("span", { text: dateMD(entry.ts).replace("-", ".") })
          ),
          el("span", {
            class: "life-row__dot",
            dataset: { mood: mood.key },
          }),
          el(
            "span",
            { class: "life-row__action" },
            el("b", { text: entry.action }),
            el("span", {
              text: entry.inner_thought || entry.spoken_text || "没有留下独白",
            })
          ),
          el("span", {
            class: "life-row__loc",
            text: entry.umo_label || entry.target_umo || entry.location,
          }),
          el(
            "span",
            { class: "life-row__mood" },
            el(
              "span",
              {
                class: "chip",
                style: { color: mood.color, background: mood.soft, borderColor: "transparent" },
              },
              entry.mood_label
            )
          ),
          el("span", { class: "life-row__chev" }, icon("chevronRight"))
        )
      );
    }
  }

  function renderPager() {
    if (!pagerWrap) return;
    clear(pagerWrap);
    pagerWrap.append(
      el("span", {
        text: `第 ${data.page} / ${data.total_pages} 页 · 每页 ${data.page_size} 条`,
      }),
      el(
        "div",
        { class: "pager__pages" },
        iconButton("chevronLeft", "上一页", () => {
          if (data.page > 1) {
            query.page = data.page - 1;
            reload();
          }
        }, "btn--sm"),
        pageNumbers(data.page, data.total_pages).map((page) =>
          page === "…"
            ? el("span", { class: "pager__btn", text: "…" })
            : el(
                "button",
                {
                  class: `pager__btn ${page === data.page ? "is-active" : ""}`.trim(),
                  type: "button",
                  onclick: () => {
                    if (page !== data.page) {
                      query.page = page;
                      reload();
                    }
                  },
                },
                String(page)
              )
        ),
        iconButton("chevronRight", "下一页", () => {
          if (data.page < data.total_pages) {
            query.page = data.page + 1;
            reload();
          }
        }, "btn--sm")
      )
    );
  }

  function pageNumbers(current, total) {
    if (total <= 5) {
      return Array.from({ length: total }, (_, i) => i + 1);
    }
    const result = [];
    let start = Math.max(1, current - 1);
    let end = Math.min(total, start + 3);
    start = Math.max(1, end - 3);
    if (start > 1) result.push(1);
    if (start > 2) result.push("…");
    for (let page = start; page <= end; page += 1) result.push(page);
    if (end < total - 1) result.push("…");
    if (end < total) result.push(total);
    return result;
  }

  function openDetail(entry) {
    const mood = moodMeta(entry.mood_label);
    const rows = [
      ["时间", `${entry.date || dateMD(entry.ts).replace("-", ".")} · ${timeHM(entry.ts)}`],
      ["地点", entry.location],
      ["心情", entry.mood_label],
      ["会话", entry.umo_label || (entry.target_umo ? entry.target_umo : "没有指向具体会话")],
      ["Token", String(entry.token_cost || 0)],
    ];

    const content = el(
      "div",
      null,
      el("p", { class: "detail-action", text: entry.action }),
      entry.inner_thought
        ? el("p", { class: "detail-thought", style: { marginTop: "8px" }, text: entry.inner_thought })
        : null,
      entry.spoken_text
        ? el(
            "blockquote",
            { class: "detail-speech" },
            el("span", {
              class: "speech__label",
              text: "主动开口",
            }),
            entry.spoken_text
          )
        : null,
      el("div", { class: "drawer__section-title", text: "记录信息" }),
      el(
        "div",
        { class: "detail-list" },
        rows.map(([key, value]) =>
          el(
            "div",
            { class: "detail-row" },
            el("span", { class: "detail-row__k", text: key }),
            el("span", { class: "detail-row__v", text: value })
          )
        )
      ),
      el(
        "div",
        { style: { display: "flex", gap: "10px", alignItems: "center", marginTop: "16px" } },
        el("span", {
          class: "chip",
          style: { color: mood.color, background: mood.soft, borderColor: "transparent" },
        }, entry.mood_label),
        entry.want_to_talk ? el("span", { class: "chip chip--rose" }, "曾想开口") : null
      )
    );

    activeDrawer?.close();
    const drawer = openDrawer({
      title: "生活记录",
      content,
      footer: [
        button({
          label: "在画卷中查看",
          iconName: "scroll",
          variant: "ghost",
          onClick: () => {
            drawer.close();
            store.set({ date: entry.date || todayISO() });
            location.hash = "#/canvas";
          },
        }),
        button({
          label: "删除这条",
          iconName: "trash",
          variant: "btn--danger",
          onClick: async () => {
            try {
              const result = await runDelete(entry.id);
              if (result?.cancelled) return;
              drawer.close();
              await reload();
            } catch (error) {
              // toast already shown
            }
          },
        }),
      ],
    });
    activeDrawer = drawer;
  }

  async function runDelete(id) {
    return runAction("logs.delete", { id });
  }

  async function pruneOld() {
    let preview;
    try {
      preview = await store.get("api").get("logs/prune-preview", { days: 90 });
    } catch (error) {
      if (error?.message) toast(error.message, "danger");
      return;
    }
    const count = preview.count || 0;
    const ok = await confirmDialog({
      title: "清理旧记录",
      body:
        count > 0
          ? `将永久删除 90 天前的 ${count} 条生活记录。此操作不可恢复。`
          : "90 天前没有需要清理的记录。仍然要执行一次清理吗？",
      confirm: count > 0 ? `删除 ${count} 条` : "执行清理",
      danger: true,
      iconName: "trash",
    });
    if (!ok) return;
    try {
      await runAction("logs.prune", { days: 90 }, { skipConfirm: true });
      await reload();
    } catch (error) {
      // runAction already surfaced the error toast.
    }
  }

  async function fetchAll() {
    const api = store.get("api");
    const all = [];
    let page = 1;
    let totalPages = 1;
    do {
      const result = await api.get("logs", {
        ...query,
        page,
        page_size: 50,
      });
      all.push(...(result.logs || []));
      totalPages = result.total_pages || 1;
      page += 1;
    } while (page <= totalPages && page <= 20);
    return all;
  }

  async function exportData(format) {
    try {
      const all = await fetchAll();
      if (!all.length) {
        toast("当前筛选下没有可导出的记录", "info");
        return;
      }
      if (format === "json") {
        download(
          `resident-life-${todayISO()}.json`,
          JSON.stringify(all, null, 2),
          "application/json;charset=utf-8"
        );
      } else {
        const header = ["时间", "地点", "动作", "内心独白", "主动发言", "心情", "会话", "Token"];
        const lines = [header.map(csvCell).join(",")];
        for (const entry of all) {
          lines.push(
            [
              new Date(entry.ts * 1000).toLocaleString("zh-CN"),
              entry.location,
              entry.action,
              entry.inner_thought,
              entry.spoken_text,
              entry.mood_label,
              entry.umo_label || entry.target_umo,
              entry.token_cost,
            ]
              .map(csvCell)
              .join(",")
          );
        }
        download(
          `resident-life-${todayISO()}.csv`,
          `\ufeff${lines.join("\r\n")}`,
          "text/csv;charset=utf-8"
        );
      }
      toast("已导出当前筛选下的记录");
    } catch (error) {
      toast(error.message || "导出失败", "danger");
    }
  }

  function csvCell(value) {
    return `"${String(value ?? "").replace(/"/g, '""')}"`;
  }

  function download(filename, content, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = el("a", { href: url, download: filename, style: { display: "none" } });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1200);
  }

  return function unmount() {
    disposed = true;
    loadToken += 1;
    clearTimeout(searchTimer);
    activeDrawer?.close();
    activeDrawer = null;
  };
}
