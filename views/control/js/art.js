/* ==========================================================================
   Impressions — original, code-drawn pigment dabs, brush strokes, lilies
   ========================================================================== */

const NS = "http://www.w3.org/2000/svg";

export const SPRIG_SVG = `
<svg viewBox="0 0 120 160" fill="none" aria-hidden="true" focusable="false">
  <path d="M13 155C37 121 43 85 69 33" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" opacity=".72"/>
  <path d="M51 110C34 107 23 94 26 76c16 1 27 15 25 34Z" fill="currentColor" opacity=".34"/>
  <path d="M45 93C61 91 71 79 69 62c-16 1-26 14-24 31Z" fill="currentColor" opacity=".3"/>
  <path d="M52 76C36 73 26 61 29 44c15 1 25 14 23 32Z" fill="currentColor" opacity=".34"/>
  <path d="M56 60C71 58 80 46 78 30c-15 1-24 13-22 30Z" fill="currentColor" opacity=".28"/>
  <path d="M64 42C50 39 42 29 44 15c14 1 22 12 20 27Z" fill="currentColor" opacity=".3"/>
  <circle cx="73" cy="27" r="4.6" fill="var(--rose)" opacity=".62"/>
  <circle cx="80" cy="20" r="2.8" fill="var(--gold)" opacity=".72"/>
  <circle cx="67" cy="20" r="2.2" fill="var(--apricot)" opacity=".6"/>
</svg>`;

export const BRUSH_SVG = `
<svg viewBox="0 0 280 18" fill="none" aria-hidden="true" focusable="false">
  <path class="hero-brush__line hero-brush__line--rose" d="M3 12C58 4 108 14 168 8S242 5 277 10" stroke-width="3.4" stroke-linecap="round" opacity=".55"/>
  <path class="hero-brush__line hero-brush__line--gold" d="M18 16C72 10 124 17 184 12S252 10 268 14" stroke-width="1.6" stroke-linecap="round" opacity=".5"/>
</svg>`;

const DABS = [
  // sun-side cluster, upper right
  { x: 1210, y: 120, rx: 9, ry: 5, rot: -22, c: "rose", o: 0.5 },
  { x: 1260, y: 86, rx: 15, ry: 7, rot: 14, c: "gold", o: 0.45 },
  { x: 1306, y: 148, rx: 22, ry: 9, rot: -8, c: "apricot", o: 0.4 },
  { x: 1360, y: 96, rx: 8, ry: 13, rot: 32, c: "rose", o: 0.42 },
  { x: 1410, y: 160, rx: 18, ry: 6, rot: 18, c: "gold", o: 0.38 },
  { x: 1452, y: 100, rx: 10, ry: 4, rot: -16, c: "rose", o: 0.45 },
  { x: 1500, y: 178, rx: 26, ry: 11, rot: 8, c: "apricot", o: 0.3 },
  { x: 1178, y: 210, rx: 7, ry: 11, rot: -38, c: "gold", o: 0.4 },
  { x: 1320, y: 238, rx: 14, ry: 5, rot: -4, c: "rose", o: 0.32 },
  { x: 1470, y: 260, rx: 11, ry: 7, rot: 24, c: "lavender", o: 0.3 },
  { x: 1248, y: 300, rx: 20, ry: 6, rot: -18, c: "apricot", o: 0.28 },

  // upper left, morning light
  { x: 90, y: 78, rx: 24, ry: 9, rot: -18, c: "gold", o: 0.36 },
  { x: 156, y: 128, rx: 11, ry: 5, rot: 22, c: "rose", o: 0.34 },
  { x: 44, y: 190, rx: 16, ry: 7, rot: 6, c: "apricot", o: 0.28 },
  { x: 228, y: 62, rx: 8, ry: 14, rot: 40, c: "gold", o: 0.32 },
  { x: 286, y: 214, rx: 19, ry: 6, rot: -12, c: "sage", o: 0.24 },
  { x: 68, y: 286, rx: 7, ry: 10, rot: -32, c: "rose", o: 0.28 },

  // left middle
  { x: 84, y: 500, rx: 13, ry: 5, rot: 12, c: "moss", o: 0.22 },
  { x: 146, y: 566, rx: 7, ry: 12, rot: -28, c: "sage", o: 0.24 },
  { x: 58, y: 628, rx: 21, ry: 7, rot: 6, c: "mist", o: 0.2 },

  // lower left, water garden
  { x: 70, y: 812, rx: 26, ry: 9, rot: -8, c: "moss", o: 0.24 },
  { x: 140, y: 872, rx: 12, ry: 6, rot: 18, c: "sage", o: 0.3 },
  { x: 216, y: 790, rx: 8, ry: 15, rot: 36, c: "mist", o: 0.24 },
  { x: 300, y: 900, rx: 30, ry: 10, rot: -14, c: "moss", o: 0.2 },
  { x: 356, y: 828, rx: 10, ry: 5, rot: 24, c: "lavender", o: 0.24 },
  { x: 172, y: 946, rx: 18, ry: 7, rot: 4, c: "rose", o: 0.22 },
  { x: 262, y: 968, rx: 7, ry: 11, rot: -34, c: "sage", o: 0.26 },

  // lower right, cool shadow
  { x: 1270, y: 820, rx: 18, ry: 8, rot: -22, c: "lavender", o: 0.24 },
  { x: 1340, y: 884, rx: 26, ry: 9, rot: 8, c: "mist", o: 0.2 },
  { x: 1426, y: 806, rx: 9, ry: 16, rot: 30, c: "sage", o: 0.2 },
  { x: 1490, y: 902, rx: 13, ry: 6, rot: -12, c: "lavender", o: 0.26 },
  { x: 1550, y: 828, rx: 22, ry: 8, rot: 16, c: "rose", o: 0.18 },
  { x: 1322, y: 956, rx: 8, ry: 12, rot: -28, c: "mist", o: 0.22 },
  { x: 1462, y: 962, rx: 19, ry: 6, rot: 4, c: "lavender", o: 0.18 },
];

const LILIES = [
  { x: 92, y: 1006, rx: 118, ry: 26, rot: -8, c: "moss", o: 0.24 },
  { x: 224, y: 1030, rx: 86, ry: 20, rot: 10, c: "sage", o: 0.28 },
  { x: 16, y: 1048, rx: 104, ry: 22, rot: 4, c: "mist", o: 0.2 },
  { x: 330, y: 992, rx: 64, ry: 15, rot: -16, c: "sage", o: 0.22 },
  { x: 1370, y: 1020, rx: 110, ry: 24, rot: 8, c: "mist", o: 0.16 },
  { x: 1510, y: 1044, rx: 78, ry: 18, rot: -10, c: "lavender", o: 0.18 },
];

const PETALS = [
  { x: 150, y: 976, rx: 12, ry: 5, rot: -24, c: "rose", o: 0.35 },
  { x: 246, y: 1000, rx: 9, ry: 4, rot: 20, c: "rose", o: 0.3 },
  { x: 1416, y: 990, rx: 11, ry: 4, rot: 14, c: "rose", o: 0.24 },
];

function svgNode(tag, attrs = {}) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    node.setAttribute(key, String(value));
  }
  return node;
}

export function installArt() {
  const host = document.querySelector(".ambient");
  if (!host || host.querySelector(".impression")) return;

  const svg = svgNode("svg", {
    class: "impression",
    viewBox: "0 0 1600 1000",
    preserveAspectRatio: "xMidYMid slice",
    "aria-hidden": "true",
    focusable: "false",
  });

  const defs = svgNode("defs");
  const sunGrad = svgNode("radialGradient", { id: "sunWash", cx: "50%", cy: "50%", r: "50%" });
  sunGrad.append(
    svgNode("stop", {
      offset: "0%",
      style: "stop-color: var(--gold); stop-opacity: .55",
    }),
    svgNode("stop", {
      offset: "48%",
      style: "stop-color: var(--rose); stop-opacity: .22",
    }),
    svgNode("stop", {
      offset: "100%",
      style: "stop-color: var(--rose); stop-opacity: 0",
    })
  );
  defs.append(sunGrad);
  svg.append(defs);

  svg.append(
    svgNode("circle", {
      class: "impression__sun",
      cx: 1288,
      cy: 186,
      r: 176,
      fill: "url(#sunWash)",
    })
  );

  const strokes = svgNode("g", { class: "impression__strokes" });
  const strokePaths = [
    {
      d: "M -90 386 C 238 304, 430 476, 722 368 S 1204 232, 1692 362",
      c: "rose",
      w: 28,
      o: 0.13,
    },
    {
      d: "M -80 744 C 286 646, 512 826, 892 704 S 1352 596, 1684 700",
      c: "sage",
      w: 34,
      o: 0.1,
    },
    {
      d: "M 980 990 C 1160 828, 1328 820, 1540 900",
      c: "gold",
      w: 18,
      o: 0.16,
    },
    {
      d: "M 420 140 C 560 96, 690 104, 812 150",
      c: "apricot",
      w: 12,
      o: 0.18,
    },
  ];
  for (const path of strokePaths) {
    strokes.append(
      svgNode("path", {
        class: `impression__stroke impression__stroke--${path.c}`,
        d: path.d,
        "stroke-width": path.w,
        opacity: path.o,
      })
    );
  }
  svg.append(strokes);

  const dabs = svgNode("g", { class: "impression__dabs" });
  for (const dab of DABS) {
    dabs.append(
      svgNode("ellipse", {
        class: `impression__dab impression__dab--${dab.c}`,
        cx: dab.x,
        cy: dab.y,
        rx: dab.rx,
        ry: dab.ry,
        opacity: dab.o,
        transform: `rotate(${dab.rot} ${dab.x} ${dab.y})`,
      })
    );
  }
  svg.append(dabs);

  const lilies = svgNode("g", { class: "impression__lilies" });
  for (const lily of LILIES) {
    lilies.append(
      svgNode("ellipse", {
        class: `impression__dab impression__dab--${lily.c}`,
        cx: lily.x,
        cy: lily.y,
        rx: lily.rx,
        ry: lily.ry,
        opacity: lily.o,
        transform: `rotate(${lily.rot} ${lily.x} ${lily.y})`,
      })
    );
  }
  for (const petal of PETALS) {
    lilies.append(
      svgNode("ellipse", {
        class: `impression__dab impression__dab--${petal.c}`,
        cx: petal.x,
        cy: petal.y,
        rx: petal.rx,
        ry: petal.ry,
        opacity: petal.o,
        transform: `rotate(${petal.rot} ${petal.x} ${petal.y})`,
      })
    );
  }
  svg.append(lilies);

  host.append(svg);
}
