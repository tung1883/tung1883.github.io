// Space wallpapers drawn from Umbr's wallpaper.js (Stage design): stars
// for the dark theme, dusk ridges for the light one.
(function(){
'use strict';
let wallCount = 0;
const wallEl = (tag, attrs = {}) => {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
};

/** The same stars and wobbles every time: a small seeded generator. */
function wallRandom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A gradient from `stops` of [offset, colour, opacity], under a fresh id. */
function wallGradient(defs, kind, attrs, stops) {
  const id = `wall${++wallCount}`;
  const g = wallEl(kind, { id, ...attrs });
  for (const [offset, color, opacity] of stops) g.append(wallEl('stop', { offset, 'stop-color': color, 'stop-opacity': opacity }));
  defs.append(g);
  return `url(#${id})`;
}

const wallGlow = (defs, x, y, r, color, opacity) => wallGradient(defs, 'radialGradient', { cx: x, cy: y, r, gradientUnits: 'userSpaceOnUse' }, [[0, color, opacity], [1, color, 0]]);

function dusk(svg, defs, W, H, s) {
  const sky = wallGradient(defs, 'linearGradient', { x1: 0, y1: 0, x2: 0, y2: 1 },
    [[0, '#15142B', 1], [0.42, '#2E2250', 1], [0.64, '#6D3A63', 1], [0.77, '#C4685A', 1], [1, '#C4685A', 1]]);
  const [sx, sy] = [W * 0.73, H * 0.705];
  svg.append(wallEl('rect', { width: W, height: H, fill: sky }),
    wallEl('circle', { cx: sx, cy: sy, r: 150 * s, fill: wallGlow(defs, sx, sy, 150 * s, '#FFB070', 0.55) }),
    wallEl('circle', { cx: sx, cy: sy, r: 42 * s, fill: '#FFC784', 'fill-opacity': 0.9 }));
  // Four ridges, the farthest first: where each lies, how much it rises and falls.
  const rand = wallRandom(7);
  for (const [at, rise, color] of [[0.74, 0.03, '#6E3C5E'], [0.81, 0.035, '#4A2C4E'], [0.89, 0.022, '#2F2040'], [0.935, 0.025, '#1B1530']]) {
    const waves = [0, 1, 2].map(() => [1 + rand() * 2.5, rand() * Math.PI * 2]);
    let d = `M0 ${H}`;
    for (let x = 0; x <= W + 8; x += 8) {
      const t = x / W;
      const y = H * (at + rise * (0.6 * Math.sin(t * Math.PI * waves[0][0] + waves[0][1]) + 0.3 * Math.sin(t * Math.PI * 2 * waves[1][0] + waves[1][1]) + 0.1 * Math.sin(t * Math.PI * 6 * waves[2][0] + waves[2][1])));
      d += ` L${x.toFixed(1)} ${y.toFixed(1)}`;
    }
    svg.append(wallEl('path', { d: `${d} L${W + 8} ${H}Z`, fill: color }));
  }
}

function space(svg, defs, W, H, s, where, aside) {
  svg.append(wallEl('rect', { width: W, height: H, fill: '#000' }),
    wallEl('rect', { width: W, height: H, fill: wallGlow(defs, W * 0.11, H * 0.92, 300 * s, '#5A6EBE', 0.17) }),
    wallEl('rect', { width: W, height: H, fill: wallGlow(defs, W * 0.89, H * 0.78, 240 * s, '#8C5AAA', 0.12) }));
  // As many stars as the design has for its area, mostly faint.
  const rand = wallRandom(3);
  const stars = Math.round((176 * W * H) / (360 * 760));
  for (let i = 0; i < stars; i++) {
    const faint = rand();
    svg.append(wallEl('circle', { cx: (rand() * W).toFixed(1), cy: (rand() * H).toFixed(1), r: rand() < 0.3 ? 1.3 : 0.75, fill: '#fff', 'fill-opacity': (0.18 + 0.76 * faint * faint).toFixed(2) }));
  }
}


function draw(){
  var host = document.getElementById("grid-floor");
  if(!host) return;
  var W = Math.max(320, innerWidth), H = Math.max(240, innerHeight);
  var light = document.documentElement.getAttribute("data-theme") === "light";
  var svg = wallEl("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H, preserveAspectRatio: "xMidYMid slice", "aria-hidden": "true" });
  var defs = wallEl("defs");
  svg.append(defs);
  var s = Math.sqrt(W * H) / Math.sqrt(360 * 760);
  if(light) dusk(svg, defs, W, H, s); else space(svg, defs, W, H, s);
  host.replaceChildren(svg);
}
var timer = 0;
window.addEventListener("resize", function(){ clearTimeout(timer); timer = setTimeout(draw, 250); });
window.drawWallpaper = draw;
draw();
})();
