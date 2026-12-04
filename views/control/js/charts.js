/* ==========================================================================
   Charts — hand-drawn SVG curves, rings, quadrant, daily bars
   ========================================================================== */

import { parseISO, pct, timeHM } from "./format.js";

const NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    node.setAttribute(key, value);
  }
  return node;
}

function smoothPath(points) {
  if (!points.length) return "";
  if (points.length === 1) return `M${points[0].x},${points[0].y}`;
  let d = `M${points[0].x},${points[0].y}`;
  for (let i = 0; i < points.length - 1; i += 1) {
    const p0 = points[i - 1] || points[i];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[i + 2] || p2;
    const c1x = p1.x + (p2.x - p0.x) / 6;
    const c1y = p1.y + (p2.y - p0.y) / 6;
    const c2x = p2.x - (p3.x - p1.x) / 6;
    const c2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C${c1x.toFixed(2)},${c1y.toFixed(2)} ${c2x.toFixed(2)},${c2y.toFixed(2)} ${p2.x.toFixed(2)},${p2.y.toFixed(2)}`;
  }
  return d;
}

/* --- 24h state chart ----------------------------------------------------- */

export function stateChart(container, series, { sleepSpans = [], date = "" } = {}) {
  container.replaceChildren();
  if (!series || !series.length) return;

  const W = 760;
  const H = 238;
  const pad = { left: 34, right: 14, top: 16, bottom: 28 };
  const innerW = W - pad.left - pad.right;
  const innerH = H - pad.top - pad.bottom;
  const dayStart = parseISO(date || new Date().toISOString().slice(0, 10));
  dayStart.setHours(0, 0, 0, 0);
  const startTs = dayStart.getTime() / 1000;
  const endTs = startTs + 86400;

  const xOf = (ts) =>
    pad.left + Math.min(1, Math.max(0, (ts - startTs) / 86400)) * innerW;
  const yOf = (value) => pad.top + (1 - Math.max(0, Math.min(1, value))) * innerH;

  const svg = svgEl("svg", {
    class: "chart-svg",
    viewBox: `0 0 ${W} ${H}`,
    role: "img",
    "aria-label": "今日二十四小时精力、社交电量与无聊度曲线",
  });

  const defs = svgEl("defs");
  const sleepGrad = svgEl("linearGradient", {
    id: "sleepWash",
    x1: "0",
    y1: "0",
    x2: "1",
    y2: "0",
  });
  sleepGrad.append(
    svgEl("stop", {
      offset: "0%",
      style: "stop-color: var(--lavender); stop-opacity: .3",
    }),
    svgEl("stop", {
      offset: "62%",
      style: "stop-color: var(--rose); stop-opacity: .16",
    }),
    svgEl("stop", {
      offset: "100%",
      style: "stop-color: var(--lavender); stop-opacity: .2",
    })
  );
  defs.append(sleepGrad);
  svg.append(defs);

  // quiet night + sleep bands
  for (const [from, to] of [
    [0, 5],
    [21, 24],
  ]) {
    svg.append(
      svgEl("rect", {
        class: "night-band",
        x: xOf(startTs + from * 3600),
        y: pad.top,
        width: xOf(startTs + to * 3600) - xOf(startTs + from * 3600),
        height: innerH,
        rx: 4,
      })
    );
  }

  for (const span of sleepSpans || []) {
    const from = Math.max(span.start, startTs);
    const to = Math.min(span.end, endTs);
    if (to <= from) continue;
    svg.append(
      svgEl("rect", {
        class: "sleep-band",
        x: xOf(from),
        y: pad.top,
        width: Math.max(2, xOf(to) - xOf(from)),
        height: innerH,
        rx: 6,
        style: "fill: url(#sleepWash)",
      })
    );
  }

  // grid
  for (const value of [0, 0.5, 1]) {
    const y = yOf(value);
    svg.append(
      svgEl("line", {
        class: "grid-line",
        x1: pad.left,
        y1: y,
        x2: W - pad.right,
        y2: y,
      })
    );
    const label = svgEl("text", {
      class: "axis-label",
      x: pad.left - 7,
      y: y + 3.5,
      "text-anchor": "end",
    });
    label.textContent = pct(value);
    svg.append(label);
  }

  // x labels
  for (const hour of [0, 6, 12, 18, 24]) {
    const x = xOf(startTs + hour * 3600);
    const label = svgEl("text", {
      class: "axis-label",
      x: Math.min(W - pad.right, Math.max(pad.left, x)),
      y: H - 8,
      "text-anchor": hour === 0 ? "start" : hour === 24 ? "end" : "middle",
    });
    label.textContent = `${String(hour).padStart(2, "0")}:00`;
    svg.append(label);
  }

  const pointsFor = (key) =>
    series.map((item) => ({ x: xOf(item.ts), y: yOf(item[key]), item }));

  const energyPts = pointsFor("energy");
  const socialPts = pointsFor("social_battery");
  const boredomPts = pointsFor("boredom");

  const configs = [
    { key: "boredom", cls: "series-line--boredom", pts: boredomPts },
    { key: "social_battery", cls: "series-line--social", pts: socialPts },
    { key: "energy", cls: "series-line--energy", pts: energyPts },
  ];

  for (const config of configs) {
    const tone = config.key === "social_battery" ? "social" : config.key;
    svg.append(
      svgEl("path", {
        class: `series-glow series-glow--${tone}`,
        d: smoothPath(config.pts),
      })
    );
  }

  for (const config of configs) {
    svg.append(
      svgEl("path", {
        class: `series-line ${config.cls}`,
        d: smoothPath(config.pts),
      })
    );
  }

  // quiet end markers
  const last = series[series.length - 1];
  for (const config of configs) {
    svg.append(
      svgEl("circle", {
        cx: xOf(last.ts),
        cy: yOf(last[config.key]),
        r: 2.8,
        style: `fill: var(--chart-${config.key === "social_battery" ? "social" : config.key}); stroke: var(--paper-solid); stroke-width: 1.6`,
      })
    );
  }

  const hoverLine = svgEl("line", {
    class: "hover-line",
    x1: 0,
    y1: pad.top,
    x2: 0,
    y2: pad.top + innerH,
    opacity: 0,
  });
  svg.append(hoverLine);

  const hoverDots = new Map();
  for (const config of configs) {
    const dot = svgEl("circle", {
      class: "hover-dot",
      r: 3.4,
      opacity: 0,
      style: `fill: var(--chart-${config.key === "social_battery" ? "social" : config.key})`,
    });
    hoverDots.set(config.key, dot);
    svg.append(dot);
  }

  const capture = svgEl("rect", {
    x: pad.left,
    y: pad.top,
    width: innerW,
    height: innerH,
    fill: "transparent",
    style: "cursor: crosshair",
  });
  svg.append(capture);

  container.append(svg);

  const tip = document.createElement("div");
  tip.className = "chart-tip";
  container.append(tip);

  const showAt = (index) => {
    const item = series[index];
    if (!item) return;
    const x = xOf(item.ts);
    hoverLine.setAttribute("x1", x);
    hoverLine.setAttribute("x2", x);
    hoverLine.setAttribute("opacity", "1");

    const values = [
      { key: "energy", label: "精力", color: "var(--chart-energy)" },
      { key: "social_battery", label: "社交", color: "var(--chart-social)" },
      { key: "boredom", label: "无聊", color: "var(--chart-boredom)" },
    ];
    values.forEach((value) => {
      const dot = hoverDots.get(value.key);
      if (!dot) return;
      dot.setAttribute("cx", x);
      dot.setAttribute("cy", yOf(item[value.key]));
      dot.setAttribute("opacity", "1");
    });

    tip.replaceChildren();
    const time = document.createElement("div");
    time.className = "chart-tip__time";
    time.textContent = item.mood_label
      ? `${timeHM(item.ts)} · ${item.mood_label}`
      : timeHM(item.ts);
    tip.append(time);
    for (const value of values) {
      const row = document.createElement("div");
      row.className = "chart-tip__row";
      const left = document.createElement("span");
      const swatch = document.createElement("i");
      swatch.style.setProperty("--legend", value.color);
      left.append(swatch, document.createTextNode(value.label));
      const strong = document.createElement("strong");
      strong.textContent = pct(item[value.key]);
      row.append(left, strong);
      tip.append(row);
    }

    const rect = svg.getBoundingClientRect();
    const scale = rect.width / W;
    const leftPx = x * scale;
    const topPx = yOf(item.energy) * (rect.height / H);
    tip.style.left = `${Math.max(66, Math.min(rect.width - 66, leftPx))}px`;
    tip.style.top = `${topPx}px`;
    tip.classList.add("is-on");
  };

  const hide = () => {
    tip.classList.remove("is-on");
    hoverLine.setAttribute("opacity", "0");
    for (const dot of hoverDots.values()) dot.setAttribute("opacity", "0");
  };

  capture.addEventListener("pointermove", (event) => {
    const rect = svg.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * W;
    let nearest = 0;
    let best = Infinity;
    series.forEach((item, index) => {
      const distance = Math.abs(xOf(item.ts) - x);
      if (distance < best) {
        best = distance;
        nearest = index;
      }
    });
    showAt(nearest);
  });
  capture.addEventListener("pointerleave", hide);
}

/* --- ring ---------------------------------------------------------------- */

export function createRing({ value, color, soft, label, note }) {
  const size = 118;
  const r = 47;
  const circumference = 2 * Math.PI * r;
  const pctValue = Math.max(0, Math.min(1, value));

  const wrap = document.createElement("div");
  wrap.className = "ring";
  wrap.style.setProperty("--ring", color);
  if (soft) wrap.style.setProperty("--ring-soft", soft);

  const viz = document.createElement("div");
  viz.className = "ring__viz";

  const svg = svgEl("svg", {
    viewBox: `0 0 ${size} ${size}`,
    role: "img",
    "aria-label": `${label} ${pct(pctValue)}`,
  });
  svg.append(
    svgEl("circle", {
      class: "ring__track",
      cx: size / 2,
      cy: size / 2,
      r,
    })
  );
  const arc = svgEl("circle", {
    class: "ring__value",
    cx: size / 2,
    cy: size / 2,
    r,
    "stroke-dasharray": `${circumference}`,
    "stroke-dashoffset": `${circumference}`,
    style: `--ring: ${color}`,
  });
  svg.append(arc);
  viz.append(svg);

  const center = document.createElement("div");
  center.className = "ring__center";
  const num = document.createElement("div");
  num.className = "ring__num";
  num.textContent = pct(pctValue);
  const name = document.createElement("div");
  name.className = "ring__name";
  name.textContent = label;
  center.append(num, name);
  viz.append(center);

  wrap.append(viz);
  if (note) {
    const noteNode = document.createElement("div");
    noteNode.className = "ring__note";
    noteNode.textContent = note;
    wrap.append(noteNode);
  }

  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const offset = circumference * (1 - pctValue);
  if (reduce) {
    arc.setAttribute("stroke-dashoffset", `${offset}`);
  } else {
    requestAnimationFrame(() => {
      requestAnimationFrame(() => arc.setAttribute("stroke-dashoffset", `${offset}`));
    });
  }
  return wrap;
}

/* --- emotion quadrant ---------------------------------------------------- */

export function quadrantChart(container, { valence = 0, arousal = 0.4, trail = [] } = {}) {
  container.replaceChildren();
  const size = 240;
  const pad = 20;
  const plot = size - pad * 2;
  const svg = svgEl("svg", {
    viewBox: `0 0 ${size} ${size}`,
    role: "img",
    "aria-label": `情绪象限：效价 ${valence.toFixed(2)}，唤醒 ${arousal.toFixed(2)}`,
  });

  const quadrants = [
    { x: pad, y: pad, w: plot / 2, h: plot / 2, fill: "var(--rose-soft)" },
    { x: pad + plot / 2, y: pad, w: plot / 2, h: plot / 2, fill: "var(--gold-soft)" },
    { x: pad, y: pad + plot / 2, w: plot / 2, h: plot / 2, fill: "var(--lavender-soft)" },
    {
      x: pad + plot / 2,
      y: pad + plot / 2,
      w: plot / 2,
      h: plot / 2,
      fill: "var(--sage-soft)",
    },
  ];
  for (const q of quadrants) {
    svg.append(
      svgEl("rect", {
        x: q.x,
        y: q.y,
        width: q.w,
        height: q.h,
        rx: 3,
        style: `fill: ${q.fill}`,
        opacity: "0.85",
      })
    );
  }

  const midX = pad + plot / 2;
  const midY = pad + plot / 2;
  svg.append(
    svgEl("line", {
      class: "quadrant__axis",
      x1: pad,
      y1: midY,
      x2: size - pad,
      y2: midY,
    }),
    svgEl("line", {
      class: "quadrant__axis",
      x1: midX,
      y1: pad,
      x2: midX,
      y2: size - pad,
    })
  );

  const labels = [
    { x: size - pad, y: size - 6, text: "愉悦 →", anchor: "end" },
    { x: pad, y: size - 6, text: "← 不悦", anchor: "start" },
    { x: pad + 2, y: pad + 9, text: "高唤醒", anchor: "start" },
    { x: pad + 2, y: size - pad - 4, text: "低唤醒", anchor: "start" },
  ];
  for (const item of labels) {
    const node = svgEl("text", {
      class: "quadrant__tick",
      x: item.x,
      y: item.y,
      "text-anchor": item.anchor,
    });
    node.textContent = item.text;
    svg.append(node);
  }

  const xOf = (v) => pad + ((v + 1) / 2) * plot;
  const yOf = (a) => pad + (1 - a) * plot;

  for (const [index, point] of (trail || []).slice(-14).entries()) {
    svg.append(
      svgEl("circle", {
        cx: xOf(point.valence),
        cy: yOf(point.arousal),
        r: 2.4,
        style: "fill: var(--accent)",
        opacity: `${0.06 + (index / Math.max(1, trail.length)) * 0.2}`,
      })
    );
  }

  const cx = xOf(valence);
  const cy = yOf(arousal);
  const halo = svgEl("circle", {
    class: "quadrant__halo",
    cx,
    cy,
    r: 11,
  });
  halo.style.transformOrigin = `${cx}px ${cy}px`;
  svg.append(halo);
  svg.append(
    svgEl("circle", { class: "quadrant__dot", cx, cy, r: 5 })
  );

  container.append(svg);
}

/* --- 14-day bar chart ---------------------------------------------------- */

export function barChart(container, stats) {
  container.replaceChildren();
  if (!stats || !stats.length) return;

  const W = 760;
  const H = 150;
  const pad = { left: 26, right: 8, top: 12, bottom: 26 };
  const innerW = W - pad.left - pad.right;
  const innerH = H - pad.top - pad.bottom;
  const max = Math.max(1, ...stats.map((item) => item.count));
  const slot = innerW / stats.length;
  const barW = Math.max(3, slot * 0.28);

  const svg = svgEl("svg", {
    viewBox: `0 0 ${W} ${H}`,
    role: "img",
    "aria-label": "近十四天生活记录与主动发言柱状图",
  });

  const defs = svgEl("defs");
  const sageGrad = svgEl("linearGradient", {
    id: "barSage",
    x1: "0",
    y1: "0",
    x2: "0",
    y2: "1",
  });
  sageGrad.append(
    svgEl("stop", {
      offset: "0%",
      style: "stop-color: var(--chart-social); stop-opacity: .95",
    }),
    svgEl("stop", {
      offset: "100%",
      style: "stop-color: var(--sage); stop-opacity: .36",
    })
  );
  const roseGrad = svgEl("linearGradient", {
    id: "barRose",
    x1: "0",
    y1: "0",
    x2: "0",
    y2: "1",
  });
  roseGrad.append(
    svgEl("stop", {
      offset: "0%",
      style: "stop-color: var(--accent); stop-opacity: 1",
    }),
    svgEl("stop", {
      offset: "100%",
      style: "stop-color: var(--rose); stop-opacity: .45",
    })
  );
  defs.append(sageGrad, roseGrad);
  svg.append(defs);

  for (const ratio of [0, 0.5, 1]) {
    const y = pad.top + innerH * (1 - ratio);
    svg.append(
      svgEl("line", {
        class: "grid-line",
        x1: pad.left,
        y1: y,
        x2: W - pad.right,
        y2: y,
        style: "stroke: var(--chart-grid); stroke-dasharray: 2 5; stroke-width: 1",
      })
    );
  }

  stats.forEach((item, index) => {
    const x = pad.left + slot * index + slot / 2;
    const countH = (item.count / max) * innerH;
    const speechH = (item.proactive / max) * innerH;

    const countBar = svgEl("rect", {
      class: "bar",
      x: x - barW - 1,
      y: pad.top + innerH - countH,
      width: barW,
      height: Math.max(1, countH),
      rx: 2.5,
      style: "fill: url(#barSage)",
    });
    const speechBar = svgEl("rect", {
      class: "bar bar--speech",
      x: x + 1,
      y: pad.top + innerH - speechH,
      width: barW,
      height: Math.max(1, speechH),
      rx: 2.5,
      style: "fill: url(#barRose)",
    });
    const title = svgEl("title");
    title.textContent = `${item.date} · ${item.count} 个瞬间 · ${item.proactive} 次主动开口`;
    countBar.append(title);
    speechBar.append(svgEl("title"));
    speechBar.firstChild.textContent = `${item.date} · ${item.proactive} 次主动开口`;
    svg.append(countBar, speechBar);

    if (index % 2 === 0 || index === stats.length - 1) {
      const label = svgEl("text", {
        class: "bar-label",
        x,
        y: H - 8,
        "text-anchor": "middle",
      });
      label.textContent = item.date.slice(5).replace("-", ".");
      svg.append(label);
    }
  });

  container.append(svg);
}
