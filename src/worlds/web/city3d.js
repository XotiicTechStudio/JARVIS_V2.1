// Trading city in 3D (three.js, MIT, vendored in vendor/three). Everything shown comes from the
// Worlds server: bot status, the signal scanner, recorded trades and P/L. Nothing is invented: a
// tower with no trades says $0, a bot with no bars says "warming up".
//
// Two views: the CITY (one tower per bot around the Vault) and a DESK (the bot's robot at its
// desk with three screens: signal scanner + thoughts, live chart, earnings). Click a tower or a
// chip to sit at its desk; "City" or Esc goes back.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { asleep as bedAsleep, bindBedtime, bedtimeHtml } from "/static/sleep.js";
import { animateRobot, isSitting, LIE, loadRobot, makeRobot, robotReady, SEAT } from "/static/robot.js";

const ET = "America/New_York";
const wrap = document.querySelector(".city-wrap");
const canvas = document.getElementById("city");
const hint = document.getElementById("cityHint");

// --- small helpers ----------------------------------------------------------------------------
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const usd = v => (v < 0 ? "-$" : "+$") + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: Math.abs(v) < 100 ? 2 : 0 });
const PT = "America/Los_Angeles";   // times are shown on Pacific time, 12-hour clock
const hhmm = iso => new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: PT });
// is the US stock market open right now? (9:30 AM to 4 PM New York time, Monday to Friday; holidays not counted)
function marketOpen(d = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: ET, weekday: "short", hour: "numeric", minute: "numeric", hour12: false }).formatToParts(d).map(x => [x.type, x.value]));
  const m = (Number(p.hour) % 24) * 60 + Number(p.minute);
  return !["Sat", "Sun"].includes(p.weekday) && m >= 570 && m < 960;
}
const dayName = iso => new Date(iso).toLocaleDateString([], { weekday: "short", month: "numeric", day: "numeric", timeZone: ET });
const dayKey = d => { const [y, m, dd] = d.split("-").map(Number); return new Date(Date.UTC(y, m - 1, dd, 17)); };
const arrow = dir => dir === "long" ? "▲" : "▼";
async function getJSON(path) { const r = await fetch(path); if (!r.ok) throw new Error(r.statusText); return r.json(); }
function rng(seed) { let s = (seed >>> 0) || 1; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296); }
function hash(str) { let h = 2166136261; for (const ch of str) h = Math.imul(h ^ ch.charCodeAt(0), 16777619); return h >>> 0; }

function canvasTex(w, h) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return { c, g: c.getContext("2d"), t };
}
function windowTex(seed, cols, rows, lit = .55) {
  const { g, t } = canvasTex(cols * 16, rows * 16), r = rng(seed);
  g.fillStyle = "#050103"; g.fillRect(0, 0, cols * 16, rows * 16);
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
    const on = r() < lit;
    g.fillStyle = on ? (r() < .3 ? "#ff3355" : "#fff1e6") : "#1c0509";
    g.fillRect(x * 16 + 4, y * 16 + 3, 8, 10);
  }
  return t;
}
function gradientTex(stops) {
  const { g, t } = canvasTex(4, 512), gr = g.createLinearGradient(0, 0, 0, 512);
  stops.forEach(([o, c]) => gr.addColorStop(o, c)); g.fillStyle = gr; g.fillRect(0, 0, 4, 512);
  return t;
}
function stars(n, radius, yMin) {
  const pos = [], r = rng(7);
  for (let i = 0; i < n; i++) {
    const a = r() * Math.PI * 2, y = yMin + r() * radius * .7, d = radius * (.7 + r() * .3);
    pos.push(Math.cos(a) * d, y, Math.sin(a) * d);
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, fog: false }));
}
function roundRect(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r); }
function fit(g, text, maxW) { // cut text to fit a width, with an ellipsis
  if (g.measureText(text).width <= maxW) return text;
  while (text.length > 1 && g.measureText(text + "…").width > maxW) text = text.slice(0, -1);
  return text + "…";
}

// --- renderer, bloom ----------------------------------------------------------------------------
let renderer, composer, renderPass, bloom;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
} catch (err) {
  hint.textContent = "This browser can't draw 3D (WebGL is off). The Dashboard tab has everything the city shows.";
}
const S3 = { state: null, perf: null, trades: [], events: {}, chart: {}, botPerf: {}, botTrades: {}, celebrate: {}, selected: null, onSelect: () => {} };

if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.25));   // more pixels cost frames, not looks
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
}
// soft studio reflections for the glossy materials (made once, from a built-in room scene)
let envTex = null;
if (renderer) { try { envTex = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .04).texture; } catch { /* plain lighting */ } }

// --- CITY scene ---------------------------------------------------------------------------------
const city = new THREE.Scene();
if (envTex) { city.environment = envTex; city.environmentIntensity = .28; }
city.background = gradientTex([[0, "#030002"], [.5, "#14020a"], [.78, "#5a0818"], [1, "#0a0003"]]);
city.fog = new THREE.FogExp2(0x1a0309, .0032);
const cityCam = new THREE.PerspectiveCamera(48, 1, .5, 1500);
cityCam.position.set(0, 55, 105);
city.add(new THREE.HemisphereLight(0xff8a9e, 0x100205, 1.0));
const moon = new THREE.DirectionalLight(0xffd6dc, 1.3); moon.position.set(-60, 120, 40); city.add(moon);
city.add(stars(700, 600, 60));

// --- the island: a raised disc of land with cliffs, a beach and a dark sea all around ----------
const ISLAND = 125;
const sea = new THREE.Mesh(new THREE.CircleGeometry(1400, 96),
  new THREE.MeshStandardMaterial({ color: 0x14040a, emissive: 0x4a0818, emissiveIntensity: .55, metalness: .6, roughness: .25 }));
sea.rotation.x = -Math.PI / 2; sea.position.y = -7; city.add(sea);
{
  // cliffs: a cone of rock, its edge pushed in and out a little so it isn't a perfect cylinder
  const cliffGeo = new THREE.CylinderGeometry(ISLAND, ISLAND * .62, 30, 120, 8, true);
  const pos = cliffGeo.attributes.position, r = rng(31), v = new THREE.Vector3();
  const bumps = Array.from({ length: 120 }, () => .94 + r() * .1);
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    const a = Math.atan2(v.z, v.x), k = bumps[Math.floor(((a + Math.PI) / (Math.PI * 2)) * 120) % 120];
    const depth = (15 - v.y) / 30; // 0 at the top edge, 1 at the bottom
    const f = 1 + (k - 1) * Math.min(1, depth * 3);
    pos.setXYZ(i, v.x * f, v.y, v.z * f);
  }
  cliffGeo.computeVertexNormals();
  const cliff = new THREE.Mesh(cliffGeo, new THREE.MeshStandardMaterial({ color: 0x4a2028, emissive: 0x2a0610, emissiveIntensity: .5, roughness: .95, flatShading: true }));
  cliff.position.y = -15.05; city.add(cliff);
  const top = new THREE.Mesh(new THREE.CircleGeometry(ISLAND, 120), new THREE.MeshStandardMaterial({ color: 0x0b0306, roughness: .9 }));
  top.rotation.x = -Math.PI / 2; city.add(top);
  // grid lines painted on the island only
  const G = canvasTex(64, 64);
  G.g.strokeStyle = "#dc143c"; G.g.globalAlpha = .55; G.g.lineWidth = 2; G.g.strokeRect(0, 0, 64, 64);
  G.t.wrapS = G.t.wrapT = THREE.RepeatWrapping; G.t.repeat.set(ISLAND / 3.5, ISLAND / 3.5);
  const gridDisc = new THREE.Mesh(new THREE.CircleGeometry(ISLAND - 6, 120), new THREE.MeshBasicMaterial({ map: G.t, transparent: true, opacity: .5, depthWrite: false, toneMapped: false }));
  gridDisc.rotation.x = -Math.PI / 2; gridDisc.position.y = .04; city.add(gridDisc);
  const beach = new THREE.Mesh(new THREE.RingGeometry(ISLAND - 6, ISLAND + .5, 120), new THREE.MeshStandardMaterial({ color: 0x3a1a20, roughness: 1 }));
  beach.rotation.x = -Math.PI / 2; beach.position.y = .03; city.add(beach);
  const edge = new THREE.Mesh(new THREE.TorusGeometry(ISLAND + .2, .25, 6, 160), new THREE.MeshBasicMaterial({ color: 0xff2a4a, toneMapped: false }));
  edge.rotation.x = Math.PI / 2; edge.position.y = .2; city.add(edge);
}
// surf: a pale ring on the water that breathes in and out
const surf = new THREE.Mesh(new THREE.RingGeometry(ISLAND * .64, ISLAND * .64 + 5, 120),
  new THREE.MeshBasicMaterial({ color: 0xffc2cc, transparent: true, opacity: .25, depthWrite: false, toneMapped: false }));
surf.rotation.x = -Math.PI / 2; surf.position.y = -6.9; city.add(surf);
// far-off islands on the horizon, dark silhouettes with a few lights
{
  const r = rng(77), tex = windowTex(13, 4, 12, .25);
  const rock = new THREE.MeshStandardMaterial({ color: 0x2a0e14, emissive: 0x1a0408, emissiveIntensity: .5, roughness: 1, flatShading: true });
  const bmat = new THREE.MeshStandardMaterial({ color: 0x080205, map: tex, emissiveMap: tex, emissive: 0xffb0bd, emissiveIntensity: .45 });
  for (let i = 0; i < 9; i++) {
    const a = i / 9 * Math.PI * 2 + r() * .3, d = 420 + r() * 180, rad = 30 + r() * 40;
    const isle = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad * 1.6, 14, 18), rock);
    isle.position.set(Math.cos(a) * d, -2, Math.sin(a) * d); city.add(isle);
    for (let j = 0; j < 6; j++) {
      const h = 10 + r() * 35, w = 6 + r() * 7, b = new THREE.Mesh(new THREE.BoxGeometry(w, h, w), bmat);
      b.position.set(isle.position.x + (r() - .5) * rad, 5 + h / 2, isle.position.z + (r() - .5) * rad); city.add(b);
    }
  }
}

// ring road with a necklace of lights
const ringMat = new THREE.MeshBasicMaterial({ color: 0xdc143c, toneMapped: false });
const ringRoad = new THREE.Mesh(new THREE.RingGeometry(27, 28.2, 96), ringMat);
ringRoad.rotation.x = -Math.PI / 2; ringRoad.position.y = .1; city.add(ringRoad);
const lampGeo = new THREE.BoxGeometry(1.2, .35, .6), lampMat = new THREE.MeshBasicMaterial({ color: 0xffe2e6, toneMapped: false });
const lamps = new THREE.InstancedMesh(lampGeo, lampMat, 48), m4 = new THREE.Matrix4();
for (let i = 0; i < 48; i++) {
  const a = i / 48 * Math.PI * 2;
  m4.makeRotationY(-a); m4.setPosition(Math.cos(a) * 29.5, .3, Math.sin(a) * 29.5); lamps.setMatrixAt(i, m4);
}
city.add(lamps);

// the background: a dense skyline, a glass grid wall (drawn only on the far side, so it's always a
// backdrop), neon billboards on poles, and a big board charting the real paper P/L by day
const billboards = [];
let chartBoard = null;
{
  const r = rng(42), tex = windowTex(99, 4, 10, .35);
  const mat = new THREE.MeshStandardMaterial({ color: 0x080205, map: tex, emissiveMap: tex, emissive: 0xffd0d8, emissiveIntensity: .42, roughness: .8 });
  for (let i = 0; i < 120; i++) {
    if (r() < .1) continue;
    const a = i / 120 * Math.PI * 2 + r() * .02, d = 100 + r() * 18, h = 8 + r() * 32 * (r() < .2 ? 1.6 : 1), w = 4 + r() * 6;
    const b = new THREE.Mesh(r() < .25 ? new THREE.CylinderGeometry(w / 2, w / 2, h, 16) : new THREE.BoxGeometry(w, h, w), mat);
    b.position.set(Math.cos(a) * d, h / 2, Math.sin(a) * d); b.rotation.y = -a; city.add(b);
  }
  const G = canvasTex(1024, 256), g = G.g;
  g.strokeStyle = "rgba(255,42,79,.55)"; g.lineWidth = 2;
  for (let x = 0; x <= 1024; x += 32) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 256); g.stroke(); }
  g.strokeStyle = "rgba(255,42,79,.3)";
  for (let y = 0; y <= 256; y += 64) { g.beginPath(); g.moveTo(0, y); g.lineTo(1024, y); g.stroke(); }
  G.t.wrapS = THREE.RepeatWrapping; G.t.repeat.set(10, 1); G.t.needsUpdate = true;
  const glass = new THREE.Mesh(new THREE.CylinderGeometry(97, 97, 36, 160, 1, true), new THREE.MeshBasicMaterial({
    map: G.t, color: 0x6a1020, transparent: true, opacity: .9, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
  glass.position.y = 18; city.add(glass);
  // billboards facing the middle of the island
  const words = ["BUY THE DIP", "VWAP", "THETA GANG", "CUT LOSSES FAST", "STONKS", "PAPER P/L"];
  const poleM = new THREE.MeshStandardMaterial({ color: 0x1b1d27, metalness: .7, roughness: .35 });
  words.forEach((w, i) => {
    const a = (i + .5) / words.length * Math.PI * 2 + .3, d = 104;
    const grp = new THREE.Group(); grp.position.set(Math.cos(a) * d, 0, Math.sin(a) * d); grp.lookAt(0, 0, 0); city.add(grp);
    const big = w === "PAPER P/L", W = big ? 30 : 22, H = big ? 13 : 6.5, y = big ? 34 : 30;
    for (const s of [-1, 1]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(.35, .35, y), poleM); p.position.set(s * W * .3, y / 2, 0); grp.add(p); }
    const T = canvasTex(1024, Math.round(1024 * H / W));
    const face = new THREE.Mesh(new THREE.PlaneGeometry(W, H), new THREE.MeshBasicMaterial({ map: T.t, toneMapped: false }));
    face.position.set(0, y + H / 2, .3); grp.add(face);
    const back = new THREE.Mesh(new THREE.BoxGeometry(W + .6, H + .6, .5), poleM); back.position.set(0, y + H / 2, 0); grp.add(back);
    if (big) chartBoard = T;
    else {
      const { g: c, c: cv } = T;
      c.fillStyle = "#0a0104"; c.fillRect(0, 0, cv.width, cv.height);
      c.strokeStyle = "#ff2a4f"; c.lineWidth = 14; c.strokeRect(12, 12, cv.width - 24, cv.height - 24);
      c.shadowColor = "#ff2a4f"; c.shadowBlur = 30; c.fillStyle = "#ffe6ea"; c.textAlign = "center"; c.textBaseline = "middle";
      c.font = `900 ${Math.min(150, 1700 / w.length)}px "Segoe UI", sans-serif`; c.fillText(w, cv.width / 2, cv.height / 2 + 6);
      T.t.needsUpdate = true;
    }
    billboards.push(grp);
  });
}
function drawChartBoard() {
  if (!chartBoard) return;
  const daily = S3.perf?.daily || {}, days = Object.keys(daily).sort();
  const key = days.map(d => d + daily[d]).join("|");
  if (chartBoard.key === key) return; chartBoard.key = key;
  const { g, c, t } = chartBoard, W = c.width, H = c.height;
  g.fillStyle = "#0a0104"; g.fillRect(0, 0, W, H);
  g.strokeStyle = "#ff2a4f"; g.lineWidth = 12; g.strokeRect(10, 10, W - 20, H - 20);
  g.fillStyle = "#ffd27a"; g.font = '800 46px "Segoe UI", sans-serif'; g.textAlign = "left"; g.fillText("PAPER P/L BY DAY", 40, 72);
  const vals = []; let run = 0;
  for (const d of days) { const v = daily[d]; run += typeof v === "number" ? v : (v?.pnl ?? 0); vals.push(run); }
  if (vals.length < 2) { g.fillStyle = "#e0c4ca"; g.font = '600 36px "Segoe UI", sans-serif'; g.fillText("no closed paper trades yet", 40, H / 2 + 20); t.needsUpdate = true; return; }
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), pad = 40, top = 110, bot = H - 50;
  const X = i => pad + i / (vals.length - 1) * (W - 2 * pad), Y = v => bot - (v - lo) / ((hi - lo) || 1) * (bot - top);
  g.strokeStyle = "rgba(255,255,255,.25)"; g.lineWidth = 2; g.beginPath(); g.moveTo(pad, Y(0)); g.lineTo(W - pad, Y(0)); g.stroke();
  g.strokeStyle = run >= 0 ? "#3dff9a" : "#ff4d6d"; g.lineWidth = 8; g.shadowColor = g.strokeStyle; g.shadowBlur = 20;
  g.beginPath(); vals.forEach((v, i) => (i ? g.lineTo(X(i), Y(v)) : g.moveTo(X(i), Y(v)))); g.stroke(); g.shadowBlur = 0;
  g.fillStyle = run >= 0 ? "#3dff9a" : "#ff6b81"; g.font = '900 58px "Segoe UI", sans-serif'; g.textAlign = "right"; g.fillText(usd(run), W - 40, 76);
  t.needsUpdate = true;
}

// the Vault: dome on a pillared drum. White = trading allowed, red = kill switch / halt.
const vault = new THREE.Group(); city.add(vault);
const vaultGlow = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffe6c8, emissiveIntensity: 1.6, roughness: .3 });
const dome = new THREE.Mesh(new THREE.SphereGeometry(9, 48, 24, 0, Math.PI * 2, 0, Math.PI / 2), vaultGlow);
dome.position.y = 6; vault.add(dome);
const drum = new THREE.Mesh(new THREE.CylinderGeometry(9, 9.6, 6, 48), new THREE.MeshStandardMaterial({ color: 0x14040a, roughness: .5 }));
drum.position.y = 3; vault.add(drum);
const pillarMat = new THREE.MeshStandardMaterial({ color: 0xff3355, emissive: 0xdc143c, emissiveIntensity: 1.3 });
for (let i = 0; i < 20; i++) {
  const a = i / 20 * Math.PI * 2, p = new THREE.Mesh(new THREE.BoxGeometry(.9, 5.6, .5), pillarMat);
  p.position.set(Math.cos(a) * 9.55, 3, Math.sin(a) * 9.55); p.rotation.y = -a + Math.PI / 2; vault.add(p);
}
const plaza = new THREE.Mesh(new THREE.RingGeometry(10.5, 13, 64), new THREE.MeshBasicMaterial({ color: 0xdc143c, toneMapped: false, transparent: true, opacity: .75 }));
plaza.rotation.x = -Math.PI / 2; plaza.position.y = .12; vault.add(plaza);
const vaultLabel = makeLabel(34, 10.5); vaultLabel.position.set(0, 27, 0); vault.add(vaultLabel);

// --- labels (canvas sprites) ------------------------------------------------------------------
function makeLabel(w = 16, h = 7) {
  const L = canvasTex(512, 224);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: L.t, transparent: true, depthWrite: false, toneMapped: false, fog: false }));
  s.scale.set(w, h, 1); s.userData.L = L; s.userData.key = ""; s.renderOrder = 5;
  return s;
}
function drawLabel(sprite, lines, accent) {
  const key = JSON.stringify([lines, accent]);
  if (sprite.userData.key === key) return;
  sprite.userData.key = key;
  const { g, t } = sprite.userData.L;
  g.clearRect(0, 0, 512, 224);
  const h = 24 + lines.reduce((a, l) => a + l.size * 1.25, 0), y0 = (224 - h) / 2;
  roundRect(g, 12, y0, 488, h, 16); g.fillStyle = "rgba(10,1,4,.88)"; g.fill();
  g.lineWidth = 4; g.strokeStyle = accent; g.stroke();
  let y = y0 + 12;
  g.textAlign = "center"; g.textBaseline = "top";
  for (const l of lines) {
    g.font = `${l.bold ? 800 : 600} ${l.size}px "Segoe UI", system-ui, sans-serif`;
    g.fillStyle = l.color; g.fillText(fit(g, l.text, 460), 256, y); y += l.size * 1.25;
  }
  t.needsUpdate = true;
}

// --- bot towers ---------------------------------------------------------------------------------
const LOOK = {
  stopped: { c: 0x553038, i: .12, css: "#9a7f86" },
  watching: { c: 0xffd6dc, i: .8, css: "#ff6b81" },
  signal: { c: 0xfff0a8, i: 1.2, css: "#ffe27a" },
  in_position: { c: 0xffd27a, i: 1.35, css: "#ffc35a" },
  paused: { c: 0xc9a0a8, i: .45, css: "#c9a0a8" },
  stopping: { c: 0xffa0c0, i: .6, css: "#ff9fc0" },
  error: { c: 0xff0022, i: 1.1, css: "#ff2a3a" },
};
const towers = new Map(); // bot id -> {group, mats, label, beam, halo, hit, line}
const hitTargets = [];

// each bot gets a whole city block: a plaza, its own building (five styles, so neighbours differ),
// a cluster of smaller buildings with roof details, trees, a name sign and its own light beam.
// The main building grows with the bot's real earnings rank (best earner = tallest).
const BEAMS = [0xff2a4f, 0xff5cc8, 0xffe6ea, 0xffb547, 0xff7a3a, 0xc85cff];
const STYLES = ["stepped", "cylinder", "twist", "spire", "slab"];
function buildTower(id, k, n) {
  const g = new THREE.Group(), r = rng(hash(id));
  const R = Math.min(78, Math.max(44, n * 6.2)), a = -Math.PI / 2 + ((k + .5) / n) * Math.PI * 2;
  g.position.set(Math.cos(a) * R, 0, Math.sin(a) * R);
  g.rotation.y = -a - Math.PI / 2; // the block's front (+z) faces the Vault
  const mats = [];
  const winMat = (seed, cols, rows, lit = .6) => {
    const tex = windowTex(seed, cols, rows, lit);
    const m = new THREE.MeshStandardMaterial({ color: 0x080205, map: tex, emissiveMap: tex, emissive: 0xffd6dc, emissiveIntensity: 1, roughness: .3, metalness: .5 });
    mats.push(m); return m;
  };
  const neonM = new THREE.MeshBasicMaterial({ color: 0xff2a4f, toneMapped: false });
  const darkM = new THREE.MeshStandardMaterial({ color: 0x14040a, roughness: .5, metalness: .4 });
  // plaza with a glowing edge
  const plazaM = new THREE.Mesh(new RoundedBoxGeometry(19, .8, 19, 2, .3), new THREE.MeshPhysicalMaterial({ color: 0x12040a, roughness: .35, metalness: .5, clearcoat: .7 }));
  plazaM.position.y = .4; g.add(plazaM);
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(19.2, .05, 19.2)), new THREE.LineBasicMaterial({ color: 0xff2a4f, toneMapped: false }));
  edge.position.y = .82; g.add(edge);
  // the main building
  const main = new THREE.Group(); main.position.y = .8; g.add(main);
  const style = STYLES[k % STYLES.length];
  let y = 0;
  if (style === "stepped") {
    let w = 8.5;
    const tiers = 4 + Math.floor(r() * 2);
    for (let i = 0; i < tiers; i++) {
      const h = 6.5 + r() * 3.5, rad = Math.min(1.2, w * .13);
      const m = new THREE.Mesh(new RoundedBoxGeometry(w, h, w, 3, rad), winMat(hash(id) + i, 7, 9)); m.position.y = y + h / 2; main.add(m);
      const c = w / 2 - rad + rad * Math.SQRT1_2 + .05;
      for (const [sx, sz] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { const s = new THREE.Mesh(new THREE.BoxGeometry(.15, h * .92, .15), neonM); s.position.set(sx * c, y + h / 2, sz * c); main.add(s); }
      const trim = new THREE.Mesh(new RoundedBoxGeometry(w + .6, .4, w + .6, 2, .18), neonM); trim.position.y = y + h; main.add(trim);
      y += h; w *= .8;
    }
  } else if (style === "cylinder") {
    let rad = 4.6;
    for (let i = 0; i < 4; i++) {
      const h = 8 + r() * 4, m = new THREE.Mesh(new THREE.CylinderGeometry(rad * .94, rad, h, 40), winMat(hash(id) + i, 16, 9));
      m.position.y = y + h / 2; main.add(m);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(rad + .1, .14, 8, 48), neonM); ring.rotation.x = Math.PI / 2; ring.position.y = y + h; main.add(ring);
      y += h; rad *= .78;
    }
  } else if (style === "twist") {
    const floors = 9, h = 4.4;
    for (let i = 0; i < floors; i++) {
      const w = 7.6 - i * .32, m = new THREE.Mesh(new RoundedBoxGeometry(w, h, w, 2, .5), winMat(hash(id) + (i % 3), 6, 4));
      m.position.y = y + h / 2; m.rotation.y = i * .13; main.add(m);
      const t = new THREE.Mesh(new RoundedBoxGeometry(w + .4, .18, w + .4, 1, .08), neonM); t.position.y = y + h; t.rotation.y = i * .13; main.add(t);
      y += h;
    }
  } else if (style === "spire") {
    const h = 34 + r() * 8, m = new THREE.Mesh(new RoundedBoxGeometry(6, h, 6, 3, 1.4), winMat(hash(id), 5, 22));
    m.position.y = h / 2; main.add(m);
    for (const s of [-1, 1]) { const fin = new THREE.Mesh(new THREE.BoxGeometry(.3, h * .9, 2.2), neonM); fin.position.set(s * 3.1, h * .45, 0); main.add(fin); }
    const cap = new THREE.Mesh(new THREE.ConeGeometry(4.3, 7, 4), new THREE.MeshPhysicalMaterial({ color: 0x1a0509, metalness: .8, roughness: .2, emissive: 0x5a0818 }));
    cap.position.y = h + 3.5; cap.rotation.y = Math.PI / 4; main.add(cap);
    y = h + 5;
  } else { // slab: a wide glass slab with a side tower
    const h = 26 + r() * 6, m = new THREE.Mesh(new RoundedBoxGeometry(10, h, 4.5, 3, .8), winMat(hash(id), 10, 16));
    m.position.y = h / 2; main.add(m);
    const side = new THREE.Mesh(new THREE.CylinderGeometry(2, 2, h + 7, 28), winMat(hash(id) + 5, 8, 18)); side.position.set(4.4, (h + 7) / 2, 1.6); main.add(side);
    for (let i = 1; i < 6; i++) { const s = new THREE.Mesh(new THREE.BoxGeometry(10.3, .16, .2), neonM); s.position.set(0, i * h / 6, 2.3); main.add(s); }
    y = h + 7;
  }
  // a lit glass lobby at the front with a canopy and two lamp posts
  {
    const fz = style === "slab" ? 2.3 : style === "spire" ? 3.1 : style === "cylinder" ? 4.5 : 4.3;
    const lobby = new THREE.Mesh(new THREE.BoxGeometry(5, 3, 1.6), new THREE.MeshStandardMaterial({ color: 0x2a1208, emissive: 0xffc890, emissiveIntensity: .9, transparent: true, opacity: .9 }));
    lobby.position.set(0, 1.5, fz + .4); main.add(lobby);
    const canopy = new THREE.Mesh(new THREE.BoxGeometry(6.2, .25, 2.6), darkM); canopy.position.set(0, 3.2, fz + 1); main.add(canopy);
    const strip = new THREE.Mesh(new THREE.BoxGeometry(6.2, .08, .08), neonM); strip.position.set(0, 3.1, fz + 2.3); main.add(strip);
    for (const sx of [-3.6, 3.6]) {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(.06, .08, 2.6, 6), darkM); pole.position.set(sx, 1.3, fz + 2.4); main.add(pole);
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(.22, 8, 6), new THREE.MeshBasicMaterial({ color: 0xffe2c4, toneMapped: false })); bulb.position.set(sx, 2.7, fz + 2.4); main.add(bulb);
    }
  }
  const spire = new THREE.Mesh(new THREE.ConeGeometry(.7, 6, 8), new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffd6dc, emissiveIntensity: 1.5 }));
  spire.position.y = y + 3; main.add(spire); mats.push(spire.material);
  const blink = new THREE.Mesh(new THREE.SphereGeometry(.35, 12, 10), new THREE.MeshBasicMaterial({ color: 0xff1030, toneMapped: false }));
  blink.position.y = y + 6.3; main.add(blink);
  // name sign on the front, at the foot of the building
  const signT = canvasTex(512, 160);
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(7, 2.2), new THREE.MeshBasicMaterial({ map: signT.t, transparent: true, toneMapped: false }));
  sign.position.set(0, 6.5, style === "slab" ? 2.4 : style === "spire" ? 3.15 : style === "cylinder" ? 4.75 : 4.45); main.add(sign);
  // the cluster: smaller buildings of different shapes around the plaza, with roof details
  const spots = [[-6.5, -6.5], [0, -7], [6.5, -6.5], [-7, 0], [7, 0], [-6.5, 6.5], [6.5, 6.5]];
  const roofM = new THREE.MeshStandardMaterial({ color: 0x2a0812, emissive: 0xdc143c, emissiveIntensity: .6 });
  spots.forEach(([x, z], i) => {
    if (r() < .12) return;
    const w = 2.6 + r() * 2, d = 2.6 + r() * 2, h = 3 + r() * 9, round = r() < .3;
    const geo = round ? new THREE.CylinderGeometry(w / 2, w / 2, h, 20) : new RoundedBoxGeometry(w, h, d, 2, .3);
    const b = new THREE.Mesh(geo, winMat(hash(id) + 30 + i, 3, Math.max(2, Math.round(h / 1.4)), .5)); b.position.set(x, .8 + h / 2, z); g.add(b);
    const roof = new THREE.Mesh(new THREE.BoxGeometry(w * .45, .6, d * .45), roofM); roof.position.set(x, .8 + h + .3, z); g.add(roof);
    if (r() < .4) { const ant = new THREE.Mesh(new THREE.CylinderGeometry(.05, .05, 2.5), darkM); ant.position.set(x + w * .2, .8 + h + 1.25, z); g.add(ant); }
  });
  // trees at the plaza corners and along the front
  const treeM = new THREE.MeshStandardMaterial({ color: 0x2a0710, emissive: 0xff2a4f, emissiveIntensity: .35, roughness: .6 });
  for (const [x, z] of [[-8.6, -8.6], [8.6, -8.6], [-8.6, 2], [8.6, 2]]) {
    const t = new THREE.Mesh(new THREE.ConeGeometry(.75, 2.2, 10), treeM); t.position.set(x, 1.9, z); g.add(t);
  }
  // halo + beam (each bot its own colour) and a label above
  const color = BEAMS[k % BEAMS.length];
  const halo = new THREE.Mesh(new THREE.TorusGeometry(5, .16, 8, 64), new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false }));
  halo.rotation.x = Math.PI / 2; g.add(halo);
  const beam = new THREE.Mesh(new THREE.CylinderGeometry(1.1, 2.2, 140, 24, 1, true),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: .3, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }));
  g.add(beam);
  const label = makeLabel(22, 9.6); g.add(label);
  const cross = new THREE.Group(); g.add(cross); cross.visible = false; // goal hit: the big ring and crosshair
  const cm = new THREE.MeshBasicMaterial({ color: 0xffe9a8, toneMapped: false });
  const ring = new THREE.Mesh(new THREE.TorusGeometry(10, .22, 8, 96), cm); cross.add(ring);
  for (const [w, h] of [[26, .3], [.3, 26]]) cross.add(new THREE.Mesh(new THREE.BoxGeometry(w, h, .3), cm));
  const hit = new THREE.Mesh(new THREE.BoxGeometry(19, 60, 19), new THREE.MeshBasicMaterial({ visible: false }));
  hit.position.y = 30; hit.userData.bot = id; g.add(hit); hitTargets.push(hit);
  // a thin light line to the Vault (in the block's own space)
  const toVault = new THREE.Vector3(0, 14, 0); g.updateMatrixWorld(); g.worldToLocal(toVault);
  const lineGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, y, 0), toVault]);
  const line = new THREE.Line(lineGeo, new THREE.LineBasicMaterial({ color: 0xff4d6d, transparent: true, opacity: .35, toneMapped: false }));
  g.add(line);
  city.add(g);
  const tw = { group: g, main, mats, label, beam, halo, hit, line, blink, sign, signT, color, cross, baseTop: y + .8, top: y + .8, scale: 1 };
  placeTop(tw, 1);
  return tw;
}
// grow / shrink the main building and move what sits on top of it
function placeTop(tw, s) {
  tw.scale = s; tw.main.scale.y = s; tw.top = tw.baseTop * s;
  tw.halo.position.y = tw.top + 1; tw.beam.position.y = tw.top + 70; tw.label.position.y = tw.top + 13;
  tw.cross.position.y = tw.top + 13;
  const p = tw.line.geometry.attributes.position; p.setY(0, tw.top); p.needsUpdate = true;
}
function drawSign(tw, name, earned) {
  const key = name + "|" + earned.toFixed(2);
  if (tw.signT.key === key) return; tw.signT.key = key;
  const { g, c, t } = tw.signT;
  g.clearRect(0, 0, c.width, c.height);
  roundRect(g, 6, 6, c.width - 12, c.height - 12, 18); g.fillStyle = "rgba(12,2,6,.92)"; g.fill();
  g.lineWidth = 6; g.strokeStyle = earned > 0 ? "#3dff9a" : earned < 0 ? "#ff4d6d" : "#ff2a4f"; g.stroke();
  g.textAlign = "center"; g.fillStyle = "#ffffff"; g.font = '800 52px "Segoe UI", sans-serif'; g.fillText(fit(g, name, 470), c.width / 2, 66);
  g.fillStyle = earned > 0 ? "#3dff9a" : earned < 0 ? "#ff6b81" : "#e0c4ca"; g.font = '800 46px "Segoe UI", sans-serif'; g.fillText(usd(earned), c.width / 2, 126);
  t.needsUpdate = true;
}
// a floating price sign per stock, over the first block that trades it (real last price)
const quoteSigns = new Map();
function drawQuotes(S) {
  const seen = new Set();
  for (const b of S.bots) {
    const sym = b.config.symbol, q = S.quotes?.[sym], tw = towers.get(b.id);
    if (seen.has(sym) || !q || !tw) continue;
    seen.add(sym);
    let s = quoteSigns.get(sym);
    if (!s) { s = makeLabel(18, 7); city.add(s); quoteSigns.set(sym, s); }
    const p = tw.group.position;
    s.position.set(p.x * .82, tw.top + 26, p.z * .82);
    const ch = q.change_pct;
    drawLabel(s, [
      { text: sym, color: "#ffffff", size: 44, bold: true },
      { text: `${q.last.toFixed(2)}${ch == null ? "" : `  ${ch >= 0 ? "+" : ""}${ch.toFixed(2)}%`}`, color: ch == null ? "#e0c4ca" : ch >= 0 ? "#3dff9a" : "#ff6b81", size: 40, bold: true },
    ], ch == null ? "#ff2a4f" : ch >= 0 ? "#3dff9a" : "#ff4d6d");
  }
  for (const [sym, s] of quoteSigns) s.visible = seen.has(sym);
}
// payroll: tap the Vault to see what each bot earned (real closed paper trades)
function showPayroll() {
  const S = S3.state; if (!S) return;
  const by = S3.perf?.by_bot || {};
  const rows = [...S.bots].sort((a, b) => (by[b.id] || 0) - (by[a.id] || 0)).map(b => {
    const e = by[b.id] || 0, on = !["stopped", "error"].includes(b.status);
    return `<tr><td>${esc(b.config.name)}</td><td>${on ? "on shift" : "off"}</td><td class="num">${b.today.trades ?? 0}</td><td class="num ${b.today.pnl >= 0 ? "pos" : "neg"}">${esc(usd(b.today.pnl || 0))}</td><td class="num ${e >= 0 ? "pos" : "neg"}"><b>${esc(usd(e))}</b></td></tr>`;
  }).join("");
  const box = $("c3Payroll");
  box.innerHTML = `<div class="c3-pay-head"><b>PAYROLL</b> · paper money, closed trades only <button id="c3PayX">✕</button></div>
    <table class="grid"><tr><th>Worker</th><th>Shift</th><th>Trades today</th><th>Today</th><th>All time</th></tr>${rows}</table>`;
  box.hidden = false;
  $("c3PayX").onclick = () => { box.hidden = true; };
}
function rebuildTowers(bots) {
  for (const t of towers.values()) city.remove(t.group);
  towers.clear(); hitTargets.length = 0;
  bots.forEach((b, k) => towers.set(b.id, buildTower(b.id, k, bots.length)));
}

// what a bot is doing, in a few words (from its real status)
function statusLine(b) {
  if (b.killed) return { text: "killed: no new orders", look: LOOK.error };
  if (b.status === "error") return { text: "error: " + (b.error || "stopped"), look: LOOK.error };
  if (b.status === "stopped") return { text: b.finished ? "stopped · " + b.finished : "stopped", look: LOOK.stopped };
  if (b.status === "paused") return { text: "paused", look: LOOK.paused };
  if (b.status === "stopping") return { text: "closing up", look: LOOK.stopping };
  if (b.position) {
    const p = b.position, mark = p.mark ?? p.entry, open = (mark - p.entry) * p.qty * (p.direction === "long" ? 1 : -1);
    return { text: `in ${p.direction} ${p.qty} @ ${p.entry.toFixed(2)} · ${usd(open)}`, look: LOOK.in_position };
  }
  const sc = b.scanner;
  const watch = b.config.auto_trade ? "" : " · watch only";
  if (!sc) return { text: "watching · warming up" + watch, look: LOOK.watching };
  return { text: `charging ${arrow(sc.direction)} ${sc.direction.toUpperCase()} ${Math.round(sc.charge * 100)}%${watch}`, look: b.status === "signal" ? LOOK.signal : LOOK.watching };
}
function goalHit(b) {
  const p = b.profile?.profit_brake_pct, eq = S3.state?.account?.start_cash;
  return p > 0 && eq && b.today.pnl >= eq * p / 100;
}

function updateTowers() {
  const S = S3.state; if (!S) return;
  const ids = S.bots.map(b => b.id).join("|");
  if (ids !== [...towers.keys()].join("|")) rebuildTowers(S.bots);
  const earnedOf = b => S3.perf?.by_bot?.[b.id] ?? 0;
  const ranked = [...S.bots].sort((x, y) => earnedOf(y) - earnedOf(x));
  for (const b of S.bots) {
    const t = towers.get(b.id), st = statusLine(b), look = st.look;
    const rank = ranked.indexOf(b), n = S.bots.length;
    const s = earnedOf(b) === 0 && ranked.every(x => earnedOf(x) === 0) ? 1 : 1.3 - .55 * rank / Math.max(1, n - 1);
    if (Math.abs(s - t.scale) > .01) placeTop(t, s);
    drawSign(t, b.config.name, earnedOf(b));
    for (const m of t.mats) { m.emissive.setHex(look.c); m.emissiveIntensity = look.i; }
    const working = !["stopped", "error"].includes(b.status) && !b.killed;
    t.halo.visible = working;
    t.halo.material.color.setHex(look.c);
    const goal = goalHit(b);
    t.beam.visible = working || goal;
    t.beam.material.color.setHex(goal ? 0xffe9a8 : t.color);
    t.beam.userData.boost = b.position || goal ? 1.8 : 1;
    t.cross.visible = goal;
    t.line.material.opacity = working ? .45 : .1;
    const earned = S3.perf?.by_bot?.[b.id] ?? 0;
    drawLabel(t.label, [
      { text: (goal ? "★ " : "") + b.config.name, color: "#ffffff", size: 40, bold: true },
      { text: goal ? "goal hit · off duty · " + usd(b.today.pnl) : st.text, color: goal ? "#ffe27a" : look.css, size: 28 },
      { text: `earned ${usd(earned)} · ${b.config.symbol}`, color: earned > 0 ? "#3dff9a" : earned < 0 ? "#ff5d7a" : "#e0c4ca", size: 28, bold: true },
    ], goal ? "#ffe27a" : look.css);
  }
  drawChartBoard();
  drawQuotes(S);
  // the Vault
  const blocked = S.global_kill || S.halt;
  vaultGlow.emissive.setHex(blocked ? 0xff0022 : 0xffe6c8);
  pillarMat.emissive.setHex(blocked ? 0xff0022 : 0xdc143c);
  vault.userData.blocked = !!blocked;
  const net = S3.perf?.metrics?.net_pnl ?? 0, days = Object.keys(S3.perf?.daily || {}).length;
  drawLabel(vaultLabel, [
    { text: blocked ? "RISK CONTROL · TRADING BLOCKED" : `THE VAULT · ${days} TRADING DAY${days === 1 ? "" : "S"}`, color: blocked ? "#ff8a9e" : "#ffd27a", size: 30, bold: true },
    { text: usd(net), color: net > 0 ? "#3dff9a" : net < 0 ? "#ff5d7a" : "#ffffff", size: 64, bold: true },
    { text: `${S.bots.filter(x => !["stopped", "error"].includes(x.status)).length} workers on shift · tap for payroll`, color: "#e0c4ca", size: 22 },
  ], blocked ? "#ff4d6d" : "#ffd27a");
}

// --- DESK scene: the bot's office high up in its tower, a glass wall looking out on the city -----
const desk = new THREE.Scene();
desk.background = new THREE.Color(0x050103);
const deskCam = new THREE.PerspectiveCamera(42, 1, .1, 400);
deskCam.position.set(12, 7.2, 4);
desk.add(new THREE.HemisphereLight(0xffc4cc, 0x14030a, .75));
const key = new THREE.DirectionalLight(0xfff0f2, 1.0); key.position.set(6, 12, 8); desk.add(key);
const rim = new THREE.PointLight(0xff2a4a, 40, 26); rim.position.set(-6, 7, -6); desk.add(rim);
const screenGlow = new THREE.PointLight(0xff6b81, 10, 9); screenGlow.position.set(0, 4.6, -1.2); desk.add(screenGlow);
if (envTex) { desk.environment = envTex; desk.environmentIntensity = .3; }

const RB = (w, h, d, r = .1, seg = 3) => new RoundedBoxGeometry(w, h, d, seg, Math.min(r, w / 2 - .001, h / 2 - .001, d / 2 - .001));
const glossBlack = new THREE.MeshPhysicalMaterial({ color: 0x0b0306, roughness: .22, metalness: .55, clearcoat: 1, clearcoatRoughness: .2 });
const gunmetal = new THREE.MeshStandardMaterial({ color: 0x1b1d27, roughness: .35, metalness: .75 });
const neon = new THREE.MeshBasicMaterial({ color: 0xff2a4f, toneMapped: false });
const neonSoft = new THREE.MeshStandardMaterial({ color: 0x2a0710, emissive: 0xdc143c, emissiveIntensity: 1.1 });
const legMat = gunmetal; // screen stands
const addM = (parent, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); parent.add(m); return m; };

// the room: glossy floor, walls, ceiling lights
{
  const floor = addM(desk, new THREE.PlaneGeometry(34, 26), new THREE.MeshPhysicalMaterial({ color: 0x0a0306, roughness: .18, metalness: .6, clearcoat: .8 }), 0, 0, -1);
  floor.rotation.x = -Math.PI / 2;
  const rug = addM(desk, new THREE.CircleGeometry(6.5, 64), new THREE.MeshStandardMaterial({ color: 0x1a050b, roughness: .95 }), 0, .01, -1.2);
  rug.rotation.x = -Math.PI / 2;
  const rugRing = addM(desk, new THREE.RingGeometry(6.35, 6.5, 96), neon, 0, .02, -1.2); rugRing.rotation.x = -Math.PI / 2;
  const wallMat = new THREE.MeshStandardMaterial({ color: 0x12040a, roughness: .6, metalness: .3 });
  for (const s of [-1, 1]) {
    const wall = addM(desk, new THREE.PlaneGeometry(26, 15), wallMat, s * 16, 7.5, -1); wall.rotation.y = -s * Math.PI / 2;
    for (let i = 0; i < 5; i++) addM(desk, new THREE.BoxGeometry(.08, 13, .08), neonSoft, s * 15.9, 7.5, -10 + i * 4.5);
  }
  const ceil = addM(desk, new THREE.PlaneGeometry(34, 26), wallMat, 0, 15, -1); ceil.rotation.x = Math.PI / 2;
  for (const x of [-8, 0, 8]) addM(desk, new THREE.BoxGeometry(5, .08, .5), new THREE.MeshBasicMaterial({ color: 0xffe4e8, toneMapped: false }), x, 14.9, -2);
  // shelf with a trophy and a plant on the left wall
  addM(desk, RB(1.4, .25, 5, .08), glossBlack, -15.2, 5, -4);
  const cupMat = new THREE.MeshPhysicalMaterial({ color: 0xffc35a, metalness: 1, roughness: .2, emissive: 0x3a2000 });
  addM(desk, new THREE.CylinderGeometry(.45, .2, .8, 24), cupMat, -15, 5.75, -5);
  addM(desk, new THREE.CylinderGeometry(.15, .3, .3, 16), cupMat, -15, 5.25, -5);
  addM(desk, new THREE.CylinderGeometry(.4, .3, .7, 20), glossBlack, -15, 5.5, -3);
  const leafMat = new THREE.MeshStandardMaterial({ color: 0x1f7a4a, roughness: .6 });
  for (let i = 0; i < 7; i++) { const l = addM(desk, new THREE.SphereGeometry(.32, 12, 8), leafMat, -15 + Math.cos(i) * .3, 6.1 + (i % 3) * .25, -3 + Math.sin(i) * .3); l.scale.set(.6, 1.3, .6); l.rotation.z = Math.cos(i * 2) * .6; }
  // a server rack with blinking lights on the right
  const rack = addM(desk, RB(2.2, 7, 1.8, .1), glossBlack, 14.4, 3.5, -6);
  rack.userData.leds = [];
  for (let r = 0; r < 12; r++) for (let c = 0; c < 4; c++) {
    const m = new THREE.MeshBasicMaterial({ color: 0xff2a4f, toneMapped: false });
    const led = addM(desk, new THREE.BoxGeometry(.02, .08, .14), m, 13.28, 1 + r * .5, -6.6 + c * .3);
    rack.userData.leds.push(m);
  }
  desk.userData.rack = rack;
}

// the window: a glass wall with the real city rendered behind it from this tower's height
const winRT = renderer ? new THREE.WebGLRenderTarget(1280, 560, { type: THREE.HalfFloatType, samples: 4 }) : null;
const winCam = new THREE.PerspectiveCamera(58, 1280 / 560, .5, 1600);
{
  const W = 32, H = 14, z = -11;
  const view = addM(desk, new THREE.PlaneGeometry(W, H), new THREE.MeshBasicMaterial({ map: winRT?.texture || null, color: winRT ? 0xbdbdbd : 0x1a0408 }), 0, H / 2 + .2, z);
  view.renderOrder = -1;
  const glass = addM(desk, new THREE.PlaneGeometry(W, H), new THREE.MeshPhysicalMaterial({ color: 0x220810, roughness: .05, metalness: 0, transparent: true, opacity: .12, clearcoat: 1 }), 0, H / 2 + .2, z + .15);
  glass.renderOrder = 1;
  for (let i = 0; i <= 6; i++) addM(desk, RB(.28, H + .4, .35, .08), gunmetal, -W / 2 + i * W / 6, H / 2 + .2, z + .2);
  for (const y of [.2, H * .55, H + .2]) addM(desk, RB(W + .4, .28, .35, .08), gunmetal, 0, y, z + .2);
  addM(desk, new THREE.BoxGeometry(W, .06, .06), neon, 0, .45, z + .4);
}

// the desk: rounded glossy top, panel legs with light strips
const deskMat = glossBlack;
{
  addM(desk, RB(12, .3, 3.9, .12), deskMat, 0, 2.2, -2.7);
  addM(desk, new THREE.BoxGeometry(11.6, .05, .05), neon, 0, 2.04, -.78);
  for (const x of [-5.4, 5.4]) {
    addM(desk, RB(.35, 2.05, 3.4, .1), gunmetal, x, 1.03, -2.7);
    addM(desk, new THREE.BoxGeometry(.05, 1.7, .05), neon, x + (x < 0 ? .2 : -.2), 1.03, -1.05);
  }
  const mat = addM(desk, RB(5.5, .04, 2.2, .02), new THREE.MeshStandardMaterial({ color: 0x170409, roughness: .9 }), 0, 2.37, -2.2);
  mat.userData = {};
}
// keyboard with keys that light up while the robot types
const kb = addM(desk, RB(2.3, .12, .8, .05), gunmetal, -.1, 2.42, -1.8);
const keyMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: .5, emissive: 0xffffff, emissiveIntensity: .25 });
const keys = new THREE.InstancedMesh(new THREE.BoxGeometry(.13, .05, .13), keyMat, 48);
{
  const m = new THREE.Matrix4();
  for (let i = 0; i < 48; i++) {
    m.makeTranslation(-1.05 + (i % 12) * .175, 2.5, -2.07 + Math.floor(i / 12) * .175); keys.setMatrixAt(i, m);
    keys.setColorAt(i, new THREE.Color(0x3a0a14));
  }
  desk.add(keys);
}
const mouse = addM(desk, new THREE.CapsuleGeometry(.14, .2, 6, 12), gunmetal, 1.55, 2.44, -2.1); mouse.rotation.x = Math.PI / 2; mouse.scale.y = .9;
// the red kill button in a ring housing
addM(desk, new THREE.CylinderGeometry(.82, .9, .14, 40), gunmetal, 3.2, 2.42, -2.25);
const redBtnMat = new THREE.MeshPhysicalMaterial({ color: 0xff3a5a, emissive: 0xff1a3a, emissiveIntensity: .9, roughness: .25, clearcoat: 1 });
const redBtn = addM(desk, new THREE.CylinderGeometry(.62, .66, .3, 40), redBtnMat, 3.2, 2.6, -2.25);
// coffee mug with steam
const cup = new THREE.Group(); cup.position.set(2.25, 2.35, -1.3); desk.add(cup);
addM(cup, new THREE.CylinderGeometry(.27, .23, .55, 28), new THREE.MeshPhysicalMaterial({ color: 0xf4eef0, roughness: .3, clearcoat: 1 }), 0, .28, 0);
addM(cup, new THREE.CylinderGeometry(.24, .24, .02, 28), new THREE.MeshStandardMaterial({ color: 0x2b130a, roughness: .2 }), 0, .53, 0);
const handle = addM(cup, new THREE.TorusGeometry(.14, .04, 10, 20), new THREE.MeshPhysicalMaterial({ color: 0xf4eef0, roughness: .3 }), .3, .3, 0); handle.rotation.y = 0;
const steamTex = (() => { const T = canvasTex(64, 64), g = T.g, gr = g.createRadialGradient(32, 32, 0, 32, 32, 30); gr.addColorStop(0, "rgba(255,255,255,.55)"); gr.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); T.t.needsUpdate = true; return T.t; })();
const steam = [0, 1, 2, 3].map(i => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: steamTex, transparent: true, depthWrite: false })); s.userData.o = i / 4; cup.add(s); return s; });
// a small desk plant
{
  addM(desk, new THREE.CylinderGeometry(.3, .24, .45, 20), glossBlack, -4.7, 2.58, -1.8);
  const leaf = new THREE.MeshStandardMaterial({ color: 0x2a9a5e, roughness: .55 });
  for (let i = 0; i < 6; i++) { const l = addM(desk, new THREE.SphereGeometry(.2, 10, 8), leaf, -4.7 + Math.cos(i * 1.1) * .15, 2.95 + (i % 2) * .15, -1.8 + Math.sin(i * 1.1) * .15); l.scale.set(.55, 1.4, .55); l.rotation.set(Math.sin(i) * .5, 0, Math.cos(i) * .5); }
}

// screens on arms: a canvas each, redrawn from real data
function makeScreen(w, h, x, y, z, ry, px = 1024) {
  const T = canvasTex(px, Math.round(px * h / w));
  const frame = addM(desk, RB(w + .22, h + .22, .16, .08), glossBlack, x, y, z);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: T.t, toneMapped: false }));
  face.position.z = .085; frame.add(face);
  const edge = new THREE.Mesh(new THREE.BoxGeometry(w * .5, .03, .03), neon); edge.position.set(0, -h / 2 - .1, .07); frame.add(edge);
  frame.rotation.y = ry;
  const armH = y - h / 2 - 2.35;
  addM(desk, new THREE.CylinderGeometry(.07, .07, armH), legMat, x, 2.35 + armH / 2, z - .12);
  addM(desk, RB(1, .06, .6, .03), legMat, x, 2.38, z - .12);
  return T;
}
const scrScan = makeScreen(5, 3.4, -4.8, 4.7, -3.3, .42);
const scrChart = makeScreen(6.4, 3.8, 0, 5.1, -4.25, 0);
const scrEarn = makeScreen(5, 3.4, 5, 4.7, -3.3, -.42);

// --- the robot: rounded glossy shell, a black visor face with expressive eyes, posed by code ------
const shell = new THREE.MeshPhysicalMaterial({ color: 0xc9c1c5, roughness: .3, metalness: .05, clearcoat: 1, clearcoatRoughness: .12 });
const joint = gunmetal;
const visorMat = new THREE.MeshPhysicalMaterial({ color: 0x030305, roughness: .06, metalness: .4, clearcoat: 1, clearcoatRoughness: .03 });
const faceT = canvasTex(320, 200);
const robot = (() => {
  const glow = new THREE.MeshStandardMaterial({ color: 0x000000, emissive: 0xff2a4a, emissiveIntensity: 2.2 });
  const tip = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffd6dc, emissiveIntensity: 2 });
  // swivel chair (the robot sits in it and turns with it)
  const swivel = new THREE.Group(); swivel.position.set(0, 0, .5); desk.add(swivel);
  {
    const seatMat = new THREE.MeshPhysicalMaterial({ color: 0x140408, roughness: .5, clearcoat: .4 });
    addM(swivel, new THREE.CylinderGeometry(.12, .14, 1.1, 16), gunmetal, 0, .75, 0);
    for (let i = 0; i < 5; i++) {
      const a = i / 5 * Math.PI * 2, leg = addM(swivel, RB(1.3, .12, .2, .05), gunmetal, Math.cos(a) * .62, .22, Math.sin(a) * .62);
      leg.rotation.y = -a;
      addM(swivel, new THREE.SphereGeometry(.13, 12, 10), glossBlack, Math.cos(a) * 1.2, .13, Math.sin(a) * 1.2);
    }
    addM(swivel, RB(2.4, .38, 2.2, .16), seatMat, 0, 1.45, 0);
    const back = addM(swivel, RB(2.2, 3.1, .38, .18), seatMat, 0, 3.05, .95); back.rotation.x = -.1;
    addM(back, new THREE.BoxGeometry(.5, 2.6, .02), neon, 0, 0, -.2);
    addM(back, RB(1.3, .5, .3, .12), seatMat, 0, 1.25, -.25);
    for (const s of [-1, 1]) { addM(swivel, RB(.25, .1, 1.3, .05), gunmetal, s * 1.15, 2.25, .15); addM(swivel, new THREE.BoxGeometry(.1, .7, .1), gunmetal, s * 1.15, 1.9, .4); }
  }
  const root = new THREE.Group(); swivel.add(root);
  addM(root, new THREE.CylinderGeometry(.62, .56, .5, 32), joint, 0, 1.9, 0);                     // hips
  const torso = addM(root, new THREE.SphereGeometry(.9, 48, 32), shell, 0, 2.85, 0); torso.scale.set(1, 1.1, .8);
  const chest = addM(root, new THREE.CircleGeometry(.26, 32), glow, 0, 2.95, -.73); chest.rotation.y = Math.PI;
  addM(root, new THREE.TorusGeometry(.3, .05, 10, 32), joint, 0, 2.95, -.71);
  addM(root, new THREE.CylinderGeometry(.22, .28, .4, 20), joint, 0, 3.75, 0);                   // neck
  const head = new THREE.Group(); head.position.set(0, 4.45, 0); root.add(head);
  addM(head, RB(1.9, 1.5, 1.65, .55, 5), shell, 0, 0, 0);
  addM(head, RB(1.62, 1.08, .3, .22, 4), visorMat, 0, -.02, -.72);
  const face = addM(head, new THREE.PlaneGeometry(1.44, .9), new THREE.MeshBasicMaterial({ map: faceT.t, transparent: true, toneMapped: false }), 0, -.02, -.875);
  face.rotation.y = Math.PI;
  for (const s of [-1, 1]) {
    const ear = addM(head, new THREE.CylinderGeometry(.34, .34, .22, 32), joint, s * .98, 0, 0); ear.rotation.z = Math.PI / 2;
    const ring = addM(head, new THREE.TorusGeometry(.22, .05, 10, 32), glow, s * 1.1, 0, 0); ring.rotation.y = Math.PI / 2;
  }
  addM(head, new THREE.CylinderGeometry(.035, .035, .7), joint, .35, 1.05, 0).rotation.z = -.15;
  const antenna = addM(head, new THREE.SphereGeometry(.13, 16, 12), tip, .4, 1.42, 0);
  const arms = [-1, 1].map(s => {
    const shoulder = new THREE.Group(); shoulder.position.set(s * 1, 3.25, 0); root.add(shoulder);
    addM(shoulder, new THREE.SphereGeometry(.3, 24, 18), joint, 0, 0, 0);
    addM(shoulder, new THREE.CapsuleGeometry(.2, .62, 8, 16), shell, 0, -.52, 0);
    const elbow = new THREE.Group(); elbow.position.set(0, -1.02, 0); shoulder.add(elbow);
    addM(elbow, new THREE.SphereGeometry(.2, 18, 14), joint, 0, 0, 0);
    addM(elbow, new THREE.CapsuleGeometry(.18, .55, 8, 16), shell, 0, -.45, 0);
    const hand = new THREE.Group(); hand.position.set(0, -.92, 0); elbow.add(hand);
    addM(hand, new THREE.SphereGeometry(.19, 18, 14), joint, 0, 0, 0).scale.set(1, .8, 1.15);
    const fingers = [-1, 0, 1].map(f => { const p = new THREE.Group(); p.position.set(f * .09, -.12, -.06); hand.add(p); addM(p, new THREE.CapsuleGeometry(.04, .14, 4, 8), shell, 0, -.08, 0); return p; });
    return { shoulder, elbow, hand, fingers, s };
  });
  const legs = [-1, 1].map(s => { // seated: thigh forward, shin down
    const hip = new THREE.Group(); hip.position.set(s * .36, 1.8, 0); hip.rotation.x = Math.PI / 2; root.add(hip);
    addM(hip, new THREE.CapsuleGeometry(.24, .75, 8, 16), shell, 0, -.55, 0);
    const knee = new THREE.Group(); knee.position.set(0, -1.2, 0); knee.rotation.x = -Math.PI / 2; hip.add(knee);
    addM(knee, new THREE.SphereGeometry(.23, 16, 12), joint, 0, 0, 0);
    addM(knee, new THREE.CapsuleGeometry(.2, .75, 8, 16), shell, 0, -.6, 0);
    addM(knee, RB(.42, .22, .7, .1), joint, 0, -1.2, -.15);
    return { hip, knee, s };
  });
  // floating Z's (asleep) and confetti (a winning trade)
  const zTex = (() => { const T = canvasTex(64, 64); T.g.font = "bold 50px Segoe UI"; T.g.fillStyle = "#ffd6dc"; T.g.textAlign = "center"; T.g.fillText("Z", 32, 50); T.t.needsUpdate = true; return T.t; })();
  const zs = [0, 1, 2].map(i => { const z = new THREE.Sprite(new THREE.SpriteMaterial({ map: zTex, transparent: true, depthWrite: false, toneMapped: false })); z.userData.o = i / 3; desk.add(z); return z; });
  const confetti = new THREE.InstancedMesh(new THREE.PlaneGeometry(.12, .2), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false }), 140);
  const cr = rng(9), cols = [0xff2a4f, 0xffc35a, 0xffffff, 0x3dff9a];
  confetti.userData.p = Array.from({ length: 140 }, (_, i) => { confetti.setColorAt(i, new THREE.Color(cols[i % 4])); return { x: (cr() - .5) * 9, z: (cr() - .5) * 5 - 1.5, s: .6 + cr(), r: cr() * 6, w: cr() * 6 }; });
  confetti.visible = false; desk.add(confetti);
  return { swivel, root, head, torso, chest, arms, legs, tip, glow, antenna, zs, confetti };
})();

// --- the face: eyes drawn on the visor, by mood ---------------------------------------------------
let faceKey = "";
function drawFace(mood, lx, ly, blink) {
  const k = `${mood}|${lx.toFixed(1)}|${ly.toFixed(1)}|${blink.toFixed(1)}`;
  if (k === faceKey) return; faceKey = k;
  const { g, c, t } = faceT, W = c.width, H = c.height;
  g.clearRect(0, 0, W, H);
  const col = { happy: "#7dffb8", sad: "#7ab8ff", dead: "#ff2a3a", sleep: "#ff8095", alert: "#ffe27a", focus: "#ff5c7a" }[mood] || "#ff5c7a";
  g.strokeStyle = g.fillStyle = col; g.shadowColor = col; g.shadowBlur = 18; g.lineWidth = 12; g.lineCap = "round";
  for (const s of [-1, 1]) {
    const cx = W / 2 + s * 70 + lx * 16, cy = H / 2 + ly * 12;
    g.beginPath();
    if (mood === "happy") { g.arc(cx, cy + 14, 30, Math.PI * 1.15, Math.PI * 1.85); g.stroke(); }
    else if (mood === "sleep") { g.moveTo(cx - 28, cy + 6); g.lineTo(cx + 28, cy + 6); g.stroke(); }
    else if (mood === "dead") { g.moveTo(cx - 22, cy - 22); g.lineTo(cx + 22, cy + 22); g.moveTo(cx + 22, cy - 22); g.lineTo(cx - 22, cy + 22); g.stroke(); }
    else if (mood === "sad") { g.ellipse(cx, cy + 6, 24, 30 * Math.max(.1, blink), 0, 0, Math.PI * 2); g.fill(); g.fillStyle = "#000"; g.shadowBlur = 0; g.beginPath(); g.moveTo(cx - 34, cy - 32 + s * 10); g.lineTo(cx + 34, cy - 32 - s * 10); g.lineTo(cx + 34, cy - 60); g.lineTo(cx - 34, cy - 60); g.fill(); g.fillStyle = col; g.shadowBlur = 18; }
    else {
      const ry = (mood === "alert" ? 40 : mood === "focus" ? 22 : 32) * Math.max(.08, blink), rx = mood === "alert" ? 30 : 26;
      roundRect(g, cx - rx, cy - ry, rx * 2, ry * 2, Math.min(rx, ry)); g.fill();
    }
  }
  t.needsUpdate = true;
}

// --- animation: each state sets target angles, joints ease toward them (no snapping) --------------
const _v = new THREE.Vector3();
const DESK_H = 6.4;
const anim = { last: 0, blinkAt: 2, lookAt: 0, look: 0, sipAt: 12, sipUntil: 0, pointUntil: {}, sadUntil: {} };
const ease = (obj, prop, target, k) => { obj[prop] += (target - obj[prop]) * k; };
function poseRobot(t, b) {
  const dt = Math.min(.1, t - anim.last); anim.last = t;
  const k = 1 - Math.exp(-dt * 7);
  const now = performance.now();
  const celebrating = b && S3.celebrate[b.id] > now;
  const sad = b && anim.sadUntil[b.id] > now;
  const pointing = b && anim.pointUntil[b.id] > now;
  const dead = b && (b.killed || b.status === "error");
  const asleep = !b || dead || ["stopped", "paused"].includes(b.status);
  const inTrade = b && b.position, signal = b && b.status === "signal";
  const R = robot;
  // blink every few seconds; glance between the three screens
  if (t > anim.blinkAt + .15) anim.blinkAt = t + 2.5 + Math.random() * 3;
  const blink = t > anim.blinkAt ? Math.abs(Math.cos((t - anim.blinkAt) / .15 * Math.PI)) : 1;
  if (t > anim.lookAt) { anim.look = [-1, 0, 0, 1, 0][Math.floor(Math.random() * 5)]; anim.lookAt = t + 2 + Math.random() * 3; }
  if (!asleep && !inTrade && !signal && !celebrating && !sad && t > anim.sipAt) { anim.sipUntil = t + 3.2; anim.sipAt = t + 18 + Math.random() * 14; }
  const sipping = t < anim.sipUntil && !asleep;
  const mood = dead ? "dead" : asleep ? "sleep" : celebrating ? "happy" : sad ? "sad" : signal ? "alert" : inTrade ? "focus" : "idle";
  drawFace(mood, celebrating ? 0 : anim.look * .9, asleep ? .6 : sad ? .4 : 0, asleep || dead ? 1 : blink);
  R.tip.emissive.setHex(!b ? 0x443338 : dead ? 0xff0022 : inTrade ? 0xffc35a : asleep ? 0x331a20 : 0xffd6dc);
  R.tip.emissiveIntensity = signal ? (Math.sin(t * 14) > 0 ? 3 : .4) : 2;
  R.glow.emissiveIntensity = asleep ? .35 : (inTrade ? 2.4 : 1.8) + Math.sin(t * 2.4) * .4;
  R.chest.scale.setScalar(1 + Math.sin(t * 2.4) * .06);
  // body: breathe, lean in on a signal, slump asleep; the chair turns toward the camera to celebrate
  ease(R.swivel.rotation, "y", celebrating ? -2.3 + Math.sin(t * 3) * .35 : asleep ? -1.0 : sad ? -.7 : -.18 + anim.look * .05, k * .6);
  ease(R.root.rotation, "x", asleep ? .22 : signal || inTrade ? -.12 : sad ? .12 : 0, k);
  R.root.position.y = (celebrating ? Math.abs(Math.sin(t * 7)) * .25 : 0) + Math.sin(t * 1.7) * .025;
  R.torso.scale.y = 1.1 + Math.sin(t * 1.7) * .012;
  ease(R.head.rotation, "x", asleep ? .45 + Math.sin(t * .8) * .05 : sad ? .3 : sipping ? -.25 : signal ? -.08 : Math.sin(t * .7) * .04, k);
  ease(R.head.rotation, "y", celebrating ? 0 : sad ? Math.sin(t * 5) * .35 : asleep ? 0 : anim.look * .4, k);
  ease(R.head.rotation, "z", celebrating ? Math.sin(t * 6) * .15 : asleep ? .18 : 0, k);
  for (const a of R.arms) {
    let sx, sz, ex, fc = .3;
    if (celebrating) { sx = 2.8 + Math.sin(t * 9 + a.s) * .2; sz = a.s * (.4 + Math.sin(t * 6) * .15); ex = .3; fc = 1.2; }
    else if (sad && a.s < 0) { sx = 2.1; sz = -.35; ex = 2.1; fc = .2; }                    // facepalm
    else if (pointing && a.s > 0) { sx = 1.75; sz = .15; ex = .1; fc = 1.4; }                // points at the chart
    else if (sipping && a.s > 0) { const p = Math.min(1, (anim.sipUntil - t) / .8, (t - anim.sipUntil + 3.2) / .8); sx = .9 + p * .9; sz = .25; ex = .6 + p * 1.3; fc = 1; }
    else if (asleep) { sx = .7; sz = a.s * .08; ex = .55; fc = .1; }
    else {
      const typing = Math.sin(t * (inTrade ? 10 : 15) + (a.s > 0 ? 0 : Math.PI)) * .07;
      sx = 1.05 + typing; sz = a.s * .14; ex = .62 - typing; fc = .5 + Math.sin(t * 20 + a.s) * .3;
    }
    ease(a.shoulder.rotation, "x", sx, k); ease(a.shoulder.rotation, "z", sz, k); ease(a.elbow.rotation, "x", ex, k);
    for (const f of a.fingers) ease(f.rotation, "x", fc, k);
  }
  for (const l of R.legs) l.knee.rotation.x = -Math.PI / 2 + (celebrating ? Math.sin(t * 7 + l.s) * .25 : Math.sin(t * .9 + l.s) * .03);
  // keys light up while typing
  const typingNow = !asleep && !celebrating && !sad && !sipping && !pointing;
  if (typingNow || keys.userData.lit) {
    const c = new THREE.Color();
    for (let i = 0; i < 48; i++) keys.setColorAt(i, c.setHex(typingNow && Math.random() < .06 ? 0xff5c7a : 0x3a0a14));
    keys.instanceColor.needsUpdate = true; keys.userData.lit = typingNow;
  }
  // Z's while asleep
  R.zs.forEach(z => { const p = (t * .35 + z.userData.o) % 1; z.visible = asleep && !dead; z.position.set(.8 + p * 1.2, 5.6 + p * 2.4, .4); z.scale.setScalar(.35 + p * .5); z.material.opacity = Math.sin(p * Math.PI); });
  // confetti while celebrating
  R.confetti.visible = !!celebrating;
  if (celebrating) {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), one = new THREE.Vector3(1, 1, 1), v = new THREE.Vector3();
    R.confetti.userData.p.forEach((p, i) => {
      const y = 11 - ((t * p.s * 2.2 + p.r) % 11);
      m.compose(v.set(p.x + Math.sin(t * p.s + p.w) * .4, y, p.z), q.setFromEuler(e.set(t * p.s * 3, t * p.w, 0)), one); R.confetti.setMatrixAt(i, m);
    });
    R.confetti.instanceMatrix.needsUpdate = true;
  }
  // steam, server lights, chair-side light
  steam.forEach(s => { const p = (t * .25 + s.userData.o) % 1; s.position.set(Math.sin(t + s.userData.o * 6) * .08, .65 + p * 1.1, 0); s.scale.setScalar(.25 + p * .45); s.material.opacity = Math.sin(p * Math.PI) * .5; });
  const home = cup.userData.home ||= cup.position.clone();
  if (sipping) { R.arms[1].hand.getWorldPosition(_v); _v.y -= .25; cup.position.lerp(_v, k * 1.5); } else cup.position.lerp(home, k);
  const leds = desk.userData.rack.userData.leds;
  if (Math.random() < .3) leds[Math.floor(Math.random() * leds.length)].color.setHex(Math.random() < .5 ? 0x330810 : Math.random() < .8 ? 0xff2a4f : 0x3dff9a);
  screenGlow.intensity = 8 + Math.sin(t * 3) * 1.5;
  // the XTECH robot stands at the desk in place of the old cartoon robot and its chair
  if (robotReady()) {
    if (!R.x) {
      R.root.visible = false; R.x = makeRobot(DESK_H); R.x.rotation.y = Math.PI; R.swivel.add(R.x); R.x.userData.sitK = 1;
      // a bed in the corner of the room for when the bot is done for the day
      const bed = new THREE.Group(); bed.position.set(-6, 0, 4); bed.rotation.y = Math.PI / 2; desk.add(bed); R.bed = bed;
      const bm = (w, h, d, m, x, y, z) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; bed.add(o); };
      bm(2.5, .5, 7.6, gunmetal, 0, .5, 0);
      bm(2.3, .4, 7.2, new THREE.MeshStandardMaterial({ color: 0xe8e4e6, roughness: .9 }), 0, .9, 0);
      const blanketMat = new THREE.MeshStandardMaterial({ color: 0x4a0d1a, roughness: .8 });
      bm(2.5, .3, 4, blanketMat, 0, 1.02, 1.6); R.flatBlanket = bed.children[bed.children.length - 1];
      const cover = new THREE.Group(); bed.add(cover); R.cover = cover;   // tucked in over the sleeping robot
      for (const [w, h, d, x, y] of [[2.6, .16, 4.6, 0, 1.95], [.12, 1.0, 4.6, -1.3, 1.45], [.12, 1.0, 4.6, 1.3, 1.45]]) {
        const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), blanketMat); o.position.set(x, y, 1.9); cover.add(o);
      }
      bm(1.7, .28, .85, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: .9 }), 0, 1.22, -3.0);
      bm(2.5, 2.1, .25, gunmetal, 0, 1.05, -3.85);
      bm(2.1, .06, .06, neon, 0, 2.0, -3.7);
    }
    anim.sipAt = Infinity;                 // the XTECH robot doesn't hold the old robot's cup
    const offDay = bedAsleep("stock", b?.id, !b || (!marketOpen() && !inTrade) || ["stopped", "paused"].includes(b?.status));
    const mode = celebrating ? "cheer" : sad ? "sad" : pointing ? "wave" : dead ? "sad" : offDay ? "sleep" : "sittype";
    animateRobot(R.x, t, mode, inTrade || signal ? 1.7 : 1);
    if (mode === "sleep") {                 // tucked into bed
      if (R.x.parent !== R.bed) { R.bed.add(R.x); R.x.rotation.set(0, 0, 0); }
      R.x.position.set(0, 1.1 - LIE * DESK_H, .4);
    }
    // the camera glides to the bed when the robot goes to sleep, and back to the desk when it wakes
    if ((mode === "sleep") !== R.sawSleep) {
      R.sawSleep = mode === "sleep";
      R.fly = R.sawSleep ? { to: new THREE.Vector3(-6, 1.5, 4), eye: new THREE.Vector3(3.5, 8, 11), k: 0 }
        : { to: new THREE.Vector3(0, 4.2, -2.6), eye: new THREE.Vector3(12, 7.2, 4), k: 0 };
    }
    if (R.fly && R.fly.k < 1) {
      R.fly.k = Math.min(1, R.fly.k + .02);
      deskCtl.target.lerp(R.fly.to, .08); deskCam.position.lerp(R.fly.eye, .08);
    }
    R.cover.visible = mode === "sleep"; R.flatBlanket.visible = mode !== "sleep";
    R.zs.forEach(z => {                     // Z's float up from the pillow
      const p = (t * .35 + z.userData.o) % 1;
      z.visible = mode === "sleep";
      if (z.visible) { z.position.set(-8.7 + p * .8, 2.4 + p * 2.6, 4 - p * .6); z.scale.setScalar(.5 + p * .6); z.material.opacity = Math.sin(p * Math.PI); }
    });
    if (mode !== "sleep") {
      if (R.x.parent !== R.swivel) { R.swivel.add(R.x); R.x.rotation.set(0, Math.PI, 0); R.x.userData.sitK = 1; }
      const sk = R.x.userData.sitK += ((isSitting(mode) ? 1 : 0) - R.x.userData.sitK) * .1;
      R.x.position.set(0, sk * (1.64 - SEAT * DESK_H), (1 - sk) * .9);
    }
  }
}

// the view out of the window: the real city scene from this bot's tower, every other frame
let winFrame = 0;
function renderWindow(t) {
  if (!winRT) return;
  if (winFrame++ % 2) return;
  const tw = towers.get(S3.selected);
  if (tw) {
    const p = tw.group.position, h = Math.max(18, tw.top * .8), d = Math.hypot(p.x, p.z) || 1;
    const a = Math.atan2(-p.z, -p.x) + .62; // across the city: the Vault on one side, towers and sea beyond
    winCam.position.set(p.x * (1 - 9 / d), h, p.z * (1 - 9 / d));
    winCam.lookAt(winCam.position.x + Math.cos(a) * 80, 0, winCam.position.z + Math.sin(a) * 80);
    tw.group.visible = false;
  } else { winCam.position.set(0, 30, 90); winCam.lookAt(0, 8, 0); }
  for (const x of towers.values()) { x.blink.visible = (t + x.top) % 1.6 < .25; x.halo.rotation.z = t * .8; x.beam.material.opacity = .22 + Math.sin(t * 3) * .08; }
  const labels = [vaultLabel, ...[...towers.values()].map(x => x.label)];
  labels.forEach(l => { l.visible = false; });
  renderer.setRenderTarget(winRT); renderer.render(city, winCam); renderer.setRenderTarget(null);
  labels.forEach(l => { l.visible = true; });
  if (tw) tw.group.visible = true;
}

// --- desk screens ---------------------------------------------------------------------------------
function screenBg(g, w, h, accent) {
  g.fillStyle = "#050103"; g.fillRect(0, 0, w, h);
  g.strokeStyle = accent; g.lineWidth = 6; g.strokeRect(3, 3, w - 6, h - 6);
}
function drawScanner(b) {
  const { c, g, t } = scrScan, W = c.width, H = c.height;
  screenBg(g, W, H, "#8a0f26");
  g.textBaseline = "top"; g.textAlign = "left";
  g.fillStyle = "#ff3355"; g.font = "800 58px 'Segoe UI', sans-serif"; g.fillText("SIGNAL SCANNER", 34, 26);
  const sc = b?.scanner;
  g.fillStyle = "#ffffff"; g.font = "700 34px 'Segoe UI', sans-serif";
  const sub = !b ? "no bot" : !sc ? (b.status === "stopped" ? "bot stopped" : "warming up: needs more bars")
    : `${sc.label} ${arrow(sc.direction)} ${sc.direction.toUpperCase()} · ${sc.away} ${sc.unit} away`;
  g.fillText(fit(g, sub, W - 70), 34, 96);
  const charge = sc ? sc.charge : 0;
  g.fillStyle = "#2a0610"; g.fillRect(34, 148, W - 68, 46);
  g.fillStyle = charge > .66 ? "#3dff9a" : charge > .33 ? "#ffd23d" : "#ff4d6d"; g.fillRect(34, 148, (W - 68) * charge, 46);
  g.fillStyle = "#050103"; g.font = "800 28px 'Segoe UI', sans-serif";
  g.fillText(`${Math.round(charge * 100)}% CHARGED`, 46, 156);
  if (sc && sc.direction === "short" && !sc.short_allowed) {
    g.fillStyle = "#e0c4ca"; g.font = "600 24px 'Segoe UI', sans-serif"; g.fillText("shorts are off: this side won't trade", 34, 204);
  }
  g.fillStyle = "#ffffff"; g.font = "800 32px 'Segoe UI', sans-serif"; g.fillText("THOUGHTS", 34, 246);
  const evs = (b && S3.events[b.id]) || [];
  g.font = "600 27px Consolas, 'Cascadia Mono', monospace";
  evs.slice(0, 11).forEach((e, i) => {
    const y = 290 + i * 36;
    g.fillStyle = "#ff6b81"; g.fillText(hhmm(e.ts), 34, y);
    const col = { entry: "#3dff9a", exit: /[-]\d/.test(e.text.split(":").pop()) ? "#ff7a90" : "#3dff9a", signal: "#ffe27a", rejected: "#a08a90", kill: "#ff4d6d" }[e.kind] || "#f0dde1";
    g.fillStyle = col; g.fillText(fit(g, e.text, W - 190), 150, y);
  });
  if (!evs.length) { g.fillStyle = "#a08a90"; g.fillText("nothing yet: real events show up here", 34, 290); }
  t.needsUpdate = true;
}
function drawChart(b) {
  const { c, g, t } = scrChart, W = c.width, H = c.height, ch = b && S3.chart[b.id];
  screenBg(g, W, H, "#dc143c");
  g.textBaseline = "top"; g.textAlign = "left";
  const bars = ch?.bars?.slice(-150) || [];
  const last = bars[bars.length - 1];
  g.fillStyle = "#ffffff"; g.font = "800 44px 'Segoe UI', sans-serif";
  g.fillText(`${b?.config.symbol ?? "—"} · ${(b?.config.timeframe ?? "1Min").replace("Min", "-MIN").toUpperCase()}${last ? " · " + hhmm(last[0]) : ""}`, 32, 24);
  g.textAlign = "right"; g.font = "800 30px 'Segoe UI', sans-serif";
  g.fillStyle = "#c08bff"; g.fillText("VWAP", W - 170, 32); g.fillStyle = "#ffb03d"; g.fillText("EMA50", W - 34, 32);
  if (bars.length < 2) {
    g.textAlign = "center"; g.fillStyle = "#a08a90"; g.font = "600 32px 'Segoe UI', sans-serif";
    g.fillText(b ? "no bars yet: start the bot with a data feed" : "", W / 2, H / 2); t.needsUpdate = true; return;
  }
  const off = ch.bars.length - bars.length;
  const vw = ch.vwap.slice(off), e50 = ch.ema50.slice(off);
  let lo = Infinity, hi = -Infinity;
  bars.forEach((x, i) => { lo = Math.min(lo, x[3], vw[i] ?? lo, e50[i] ?? lo); hi = Math.max(hi, x[2], vw[i] ?? hi, e50[i] ?? hi); });
  const pad = (hi - lo) * .08 || 1; lo -= pad; hi += pad;
  const X0 = 30, X1 = W - 150, Y0 = 100, Y1 = H - 30;
  const X = i => X0 + (X1 - X0) * i / (bars.length - 1), Y = v => Y1 - (Y1 - Y0) * (v - lo) / (hi - lo);
  const line = (vals, color, w) => {
    g.strokeStyle = color; g.lineWidth = w; g.beginPath(); let on = false;
    vals.forEach((v, i) => { if (v == null) { on = false; return; } on ? g.lineTo(X(i), Y(v)) : g.moveTo(X(i), Y(v)); on = true; });
    g.stroke();
  };
  line(e50, "#ffb03d", 4); line(vw, "#c08bff", 4); line(bars.map(x => x[4]), "#ffffff", 4);
  // trade marks
  const times = bars.map(x => Date.parse(x[0]));
  for (const m of ch.markers || []) {
    const ts = Date.parse(m.ts); if (ts < times[0]) continue;
    let i = times.findIndex(v => v >= ts); if (i < 0) i = times.length - 1;
    g.fillStyle = m.kind === "entry" ? "#3dff9a" : /-\d/.test(m.text) ? "#ff4d6d" : "#ffe27a";
    g.beginPath(); g.arc(X(i), Y(m.price), 10, 0, Math.PI * 2); g.fill();
  }
  // last price tag
  const y = Y(last[4]);
  g.fillStyle = "#ffffff"; g.fillRect(X1 + 14, y - 22, 120, 44);
  g.fillStyle = "#050103"; g.textAlign = "center"; g.textBaseline = "middle"; g.font = "800 28px 'Segoe UI', sans-serif";
  g.fillText(last[4].toFixed(2), X1 + 74, y);
  t.needsUpdate = true;
}
function drawEarned(b) {
  const { c, g, t } = scrEarn, W = c.width, H = c.height;
  screenBg(g, W, H, "#8a0f26");
  const p = b && S3.botPerf[b.id], m = p?.metrics, days = Object.keys(p?.daily || {}).length;
  g.textBaseline = "top"; g.textAlign = "left";
  g.fillStyle = "#ffd27a"; g.font = "800 40px 'Segoe UI', sans-serif";
  g.fillText(`EARNED · ${days} TRADING DAY${days === 1 ? "" : "S"}`, 34, 28);
  const net = m?.net_pnl ?? 0;
  g.fillStyle = net > 0 ? "#3dff9a" : net < 0 ? "#ff5d7a" : "#ffffff"; g.font = "800 110px 'Segoe UI', sans-serif";
  g.fillText(usd(net), 30, 80);
  g.fillStyle = "#ffffff"; g.font = "700 30px 'Segoe UI', sans-serif";
  g.fillText(m ? `${m.trades} trades · ${(m.win_rate ?? 0).toFixed(0)}% win rate · paper` : "no trades yet", 34, 206);
  g.fillStyle = "#e0c4ca"; g.font = "800 26px 'Segoe UI', sans-serif"; g.fillText("LAST TRADES", 34, 262);
  g.font = "600 27px Consolas, 'Cascadia Mono', monospace";
  ((b && S3.botTrades[b.id]) || []).slice(0, 7).forEach((tr, i) => {
    const y = 302 + i * 38;
    g.textAlign = "left"; g.fillStyle = "#ffffff"; g.fillText(hhmm(tr.exit_ts), 34, y);
    g.fillStyle = "#f0dde1"; g.fillText(fit(g, `${tr.direction} ${tr.qty} · ${tr.exit_reason}`, W - 360), 150, y);
    g.textAlign = "right"; g.fillStyle = tr.pnl >= 0 ? "#3dff9a" : "#ff5d7a"; g.fillText(usd(tr.pnl), W - 34, y);
  });
  t.needsUpdate = true;
}
function drawDesk() {
  const b = S3.state?.bots.find(x => x.id === S3.selected);
  drawScanner(b); drawChart(b); drawEarned(b);
  redBtnMat.emissiveIntensity = b?.killed ? 2.2 : .9;
}

// --- HTML overlays: clock, chips, day strip, ticker, speed ---------------------------------------
wrap.insertAdjacentHTML("beforeend", `
  <div class="c3-top"><div class="c3-clock" id="c3Clock"></div>
    <div class="c3-row"><button class="c3-back" id="c3Back" hidden>◀ City</button><button class="c3-team" id="c3Team">▶ Start team</button><button class="c3-team c3-botsbtn" id="c3BotsBtn" title="Show or hide the list of bots" aria-expanded="false" aria-controls="c3Drawer">🤖 Bots</button></div></div>
  <aside class="c3-drawer" id="c3Drawer" hidden aria-label="Bots"><div class="c3-drawer-head"><b>BOTS</b><span>pick one to see its desk</span><button class="c3-drawer-x" id="c3DrawerX" title="Hide the list" aria-label="Hide the list">✕</button></div><div class="c3-chips" id="c3Chips"></div></aside>
  <div class="c3-speed" id="c3Speed" hidden></div>
  <div class="c3-payroll" id="c3Payroll" hidden></div>
  <div class="c3-bottom"><div class="c3-days" id="c3Days"></div><div class="c3-ticker"><div class="c3-tape" id="c3Tape"></div></div></div>`);
const $ = id => document.getElementById(id);

const PHRASES = { "trailing stop": "rode the trail", "quick target": "hit the target", "profit lock": "locked the profit",
  "stop loss": "stopped out", "end of day": "closed for the day", "time exit": "timed out" };
function phrase(t) {
  const p = PHRASES[t.exit_reason] || t.exit_reason;
  return (t.pnl > 0 ? "💰 " : "") + p;
}
function updateOverlays() {
  const S = S3.state; if (!S) return;
  const lastBars = S.bots.map(b => b.last_bar?.ts).filter(Boolean).sort();
  const lb = lastBars[lastBars.length - 1];
  $("c3Clock").innerHTML = lb ? `<span>MARKET TIME</span> ${esc(dayName(lb))} · ${esc(hhmm(lb))} PT <em>${esc(S.feed?.mode || "")}${S.feed && !S.feed.realtime ? " · not live" : ""}</em>`
    : `<span>MARKET TIME</span> no bars yet <em>${esc(S.feed ? S.feed.mode : "no data feed")}</em>`;
  $("c3Chips").innerHTML = S.bots.map(b => {
    const st = statusLine(b);
    return `<button class="c3-chip${b.id === S3.selected && view === "desk" ? " on" : ""}" data-id="${esc(b.id)}" style="--c:${st.look.css}"><b>${esc(b.config.name)}</b> ${esc(st.text)}</button>`;
  }).join("");
  $("c3BotsBtn").textContent = `🤖 Bots (${S.bots.length}) ${drawerOpen() ? "◂" : "▸"}`;
  hint.textContent = S.bots.length ? "" : "No bots yet. Press Start team, or make one on the Setup Card.";
  const running = S.bots.filter(b => !["stopped", "error"].includes(b.status));
  const tb = $("c3Team");
  tb.textContent = running.length ? `■ Stop team (${running.length})` : "▶ Start team";
  tb.classList.toggle("on", running.length > 0);
  // replay speed (only for a replay feed)
  const sp = $("c3Speed");
  if (S.feed && !S.feed.realtime && S.feed.speed != null) {
    sp.hidden = false;
    const cur = S.feed.speed;
    const key = String(cur);
    if (sp.dataset.key !== key) {
      sp.dataset.key = key;
      sp.innerHTML = `<span>replay speed</span>` + [60, 300, 1000, 3000].map(v => `<button data-speed="${v}" class="${v === cur ? "on" : ""}">${v}x</button>`).join("")
        + (cur === 0 || ![60, 300, 1000, 3000].includes(cur) ? `<i>${cur === 0 ? "instant" : cur + "x"}</i>` : "");
    }
  } else sp.hidden = true;
  updateStrip();
}
function updateStrip() {
  const daily = (view === "desk" ? S3.botPerf[S3.selected]?.daily : S3.perf?.daily) || {};
  const days = Object.keys(daily).sort().slice(-18);
  const k = JSON.stringify([view, days.map(d => daily[d])]);
  const el = $("c3Days");
  if (el.dataset.key !== k) {
    el.dataset.key = k;
    el.innerHTML = days.length ? days.map(d => {
      const v = daily[d];
      return `<div class="c3-day ${v > 0 ? "pos" : v < 0 ? "neg" : ""}"><small>${esc(dayKey(d).toLocaleDateString([], { weekday: "short", month: "numeric", day: "numeric", timeZone: "UTC" }))}</small><b>${esc(usd(v))}</b></div>`;
    }).join("") : `<div class="c3-day empty"><small>trading days</small><b>no closed trades yet</b></div>`;
  }
  const trades = view === "desk" ? (S3.botTrades[S3.selected] || []) : S3.trades;
  const tk = trades.map(t => t.id ?? t.exit_ts).join(",");
  const tape = $("c3Tape");
  if (tape.dataset.key !== tk) {
    tape.dataset.key = tk;
    const names = Object.fromEntries((S3.state?.bots || []).map(b => [b.id, b.config.name]));
    const items = trades.slice(0, 20).map(t => `<span><b>${esc(names[t.bot] || t.bot)}</b> ${esc(dayName(t.exit_ts))} ${esc(hhmm(t.exit_ts))} ${t.direction === "long" ? "▲" : "▼"} ${esc(t.direction)} ${t.qty} @ ${t.entry_price.toFixed(2)} → ${t.exit_price.toFixed(2)} <i class="${t.pnl >= 0 ? "pos" : "neg"}">${esc(usd(t.pnl))}</i> · ${esc(phrase(t))}</span>`).join("");
    tape.innerHTML = items ? items + items : `<span>No trades yet. Every trade the bots make shows up here.</span>`;
    tape.style.animationDuration = Math.max(20, trades.length * 6) + "s";
    tape.classList.toggle("still", !items);
  }
}

// the bot list lives in a side menu (closed by default, remembered) so it doesn't cover the view
const DRAWER_KEY = "worlds.city.botsOpen";
function drawerOpen() { return !$("c3Drawer").hidden; }
function setDrawer(open) {
  $("c3Drawer").hidden = !open;
  $("c3BotsBtn").setAttribute("aria-expanded", String(open));
  $("c3BotsBtn").classList.toggle("on", open);
  $("c3BotsBtn").textContent = `🤖 Bots (${S3.state?.bots.length ?? 0}) ${open ? "◂" : "▸"}`;
  try { localStorage.setItem(DRAWER_KEY, open ? "1" : "0"); } catch { /* private mode */ }
}
setDrawer((() => { try { return localStorage.getItem(DRAWER_KEY) === "1"; } catch { return false; } })());
$("c3BotsBtn").addEventListener("click", () => setDrawer(!drawerOpen()));
$("c3DrawerX").addEventListener("click", () => setDrawer(false));
$("c3Chips").addEventListener("click", e => {
  const b = e.target.closest(".c3-chip");
  if (b) { setDrawer(false); enterDesk(b.dataset.id); }   // close it so the desk is in full view
});
$("c3Back").addEventListener("click", () => leaveDesk());
// Start team: the whole team trades SIMULATED money on the live market (never broker orders)
$("c3Team").addEventListener("click", async () => {
  const S = S3.state; if (!S) return;
  const running = S.bots.filter(b => !["stopped", "error"].includes(b.status));
  try {
    if (running.length) {
      if (!await window.confirmBox(`Stop all ${running.length} running bots? Open paper positions close at the next bar's open.`)) return;
      for (const b of running) await window.api(`/api/bots/${encodeURIComponent(b.id)}/stop`, { method: "POST" });
      hint.textContent = "Team stopped.";
    } else {
      if (!await window.confirmBox("Start the whole team? Every bot trades simulated (paper) money on the live market, low risk. No broker orders. Outside market hours they wait for 9:30 AM New York time (use the Paper Test tab to replay recent days instead).")) return;
      const r = await window.api("/api/papertest", { method: "POST", body: { kind: "live" } });
      hint.textContent = `Team started: ${r.started.length} bots on paper.`;
    }
  } catch (err) { hint.textContent = err.message; }
});
$("c3Speed").addEventListener("click", async e => {
  const b = e.target.closest("button[data-speed]"); if (!b) return;
  try { const S = await window.api("/api/speed", { method: "POST", body: { speed: Number(b.dataset.speed) } }); City.update(S); }
  catch (err) { hint.textContent = err.message; }
});
addEventListener("keydown", e => { if (e.key === "Escape" && view === "desk" && !document.querySelector("dialog[open]")) leaveDesk(); });

// --- views, picking, controls ------------------------------------------------------------------
let view = "city";
let cityCtl, deskCtl;
if (renderer) {
  cityCtl = new OrbitControls(cityCam, canvas);
  cityCtl.target.set(0, 10, 0); cityCtl.enableDamping = true; cityCtl.maxPolarAngle = 1.25; cityCtl.minDistance = 30; cityCtl.maxDistance = 330;
  cityCtl.autoRotate = true; cityCtl.autoRotateSpeed = .35;
  cityCtl.addEventListener("start", () => { cityCtl.autoRotate = false; clearTimeout(cityCtl._t); });
  cityCtl.addEventListener("end", () => { cityCtl._t = setTimeout(() => { cityCtl.autoRotate = true; }, 15000); });
  deskCtl = new OrbitControls(deskCam, canvas);
  deskCtl.target.set(0, 4.2, -2.6); deskCtl.enableDamping = true; deskCtl.minDistance = 4; deskCtl.maxDistance = 19;
  deskCtl.maxPolarAngle = 1.5; deskCtl.minAzimuthAngle = -1.2; deskCtl.maxAzimuthAngle = 1.2; deskCtl.enabled = false;
}
function enterDesk(id) {
  if (!S3.state?.bots.some(b => b.id === id)) return;
  S3.selected = id; City.selected = id; view = "desk";
  if (cityCtl) { cityCtl.enabled = false; deskCtl.enabled = true; }
  $("c3Back").hidden = false;
  loadDesk(); updateOverlays(); kick();
}
function leaveDesk() {
  view = "city"; $("c3Back").hidden = true;
  if (cityCtl) { cityCtl.enabled = true; deskCtl.enabled = false; }
  updateOverlays(); kick();
}

const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
let down = null;
canvas.addEventListener("pointerdown", e => { down = [e.clientX, e.clientY]; });
canvas.addEventListener("pointerup", async e => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
  const r = canvas.getBoundingClientRect();
  ptr.set((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  if (view === "city") {
    ray.setFromCamera(ptr, cityCam);
    const hit = ray.intersectObjects(hitTargets)[0];
    if (hit) enterDesk(hit.object.userData.bot);
    else if (ray.intersectObject(vault, true)[0]) showPayroll();
  } else {
    ray.setFromCamera(ptr, deskCam);
    if (ray.intersectObject(redBtn)[0]) await pressRedButton();
  }
});
canvas.addEventListener("pointermove", e => {
  if (!renderer || down) return;
  const r = canvas.getBoundingClientRect();
  ptr.set((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ptr, view === "city" ? cityCam : deskCam);
  const over = view === "city" ? ray.intersectObjects(hitTargets).length || ray.intersectObject(vault, true).length : ray.intersectObject(redBtn).length;
  canvas.style.cursor = over ? "pointer" : "grab";
});
addEventListener("pointerup", () => { setTimeout(() => { down = null; }, 0); });

// the red button on the desk is this bot's own kill switch (a real control, with a confirm)
async function pressRedButton() {
  const b = S3.state?.bots.find(x => x.id === S3.selected); if (!b) return;
  const on = !b.killed;
  const ok = await window.confirmBox(on
    ? `Kill ${b.config.name}? New orders stop at once; an open position closes at the next bar's open.`
    : `Turn ${b.config.name}'s kill switch off? It can trade again (paper) when started.`);
  if (!ok) return;
  try { await window.api(`/api/bots/${encodeURIComponent(b.id)}/${on ? "kill" : "unkill"}`, { method: "POST" }); }
  catch (err) { hint.textContent = err.message; }
}

// --- data loading -------------------------------------------------------------------------------
let lastCityLoad = 0, lastDeskLoad = 0;
async function loadCity() {
  lastCityLoad = Date.now();
  try {
    const [perf, trades] = await Promise.all([getJSON("/api/performance"), getJSON("/api/trades?limit=25")]);
    S3.perf = perf; S3.trades = trades; updateTowers(); updateOverlays();
  } catch { /* the next poll tries again */ }
}
async function loadDesk() {
  const id = S3.selected; if (!id) return;
  lastDeskLoad = Date.now();
  const q = encodeURIComponent(id);
  try {
    const [chart, perf, trades] = await Promise.all([
      getJSON(`/api/bots/${q}/chart?limit=150`), getJSON(`/api/performance?bot=${q}`), getJSON(`/api/trades?bot=${q}&limit=10`)]);
    S3.chart[id] = chart; S3.botPerf[id] = perf; S3.botTrades[id] = trades;
    drawDesk(); updateStrip();
  } catch { /* the next poll tries again */ }
}
async function loadEvents() {
  try { (await getJSON("/api/events")).slice().reverse().forEach(addEvent); } catch { /* ignore */ }
}
function addEvent(e) {
  if (!e.bot || e.bot === "*") return;
  const list = (S3.events[e.bot] ||= []);
  if (list.some(x => x.id === e.id && e.id != null)) return;
  list.unshift(e); if (list.length > 40) list.length = 40;
}

// --- life: traffic on the ring road, boats round the island, drones between the towers,
// people on the plaza, and effects for real trades (a pulse on entry, fireworks on a winning exit,
// red smoke on a losing one). Decoration only: nothing here is data except the trade effects.
const life = (() => {
  const r = rng(404), carGeo = new THREE.BoxGeometry(1.6, .7, .9);
  const carMats = [0xf2f2f6, 0x22252c, 0xdc143c, 0x3a6fd8, 0xffb547].map(c => new THREE.MeshStandardMaterial({ color: c, metalness: .6, roughness: .35 }));
  const head = new THREE.MeshBasicMaterial({ color: 0xfff4d6, toneMapped: false }), tail = new THREE.MeshBasicMaterial({ color: 0xff2a3a, toneMapped: false });
  const lightGeo = new THREE.BoxGeometry(.12, .18, .7);
  const cars = [];
  for (let i = 0; i < 26; i++) {
    const g = new THREE.Group(), dir = i % 2 ? 1 : -1;
    g.add(new THREE.Mesh(carGeo, carMats[i % carMats.length]));
    const h = new THREE.Mesh(lightGeo, head); h.position.x = .82 * dir; g.add(h);
    const tl = new THREE.Mesh(lightGeo, tail); tl.position.x = -.82 * dir; g.add(tl);
    g.position.y = .45; city.add(g);
    cars.push({ g, dir, a: r() * Math.PI * 2, sp: (.12 + r() * .1), rad: dir > 0 ? 27.25 : 27.95 });
  }
  const boatMat = new THREE.MeshStandardMaterial({ color: 0xe9e9ee, roughness: .4 }), boatLight = new THREE.MeshBasicMaterial({ color: 0xffd1d9, toneMapped: false });
  const boats = [];
  for (let i = 0; i < 7; i++) {
    const g = new THREE.Group();
    const hull = new THREE.Mesh(new THREE.BoxGeometry(6, 1.2, 2.2), boatMat); g.add(hull);
    const cab = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.2, 1.6), boatMat); cab.position.set(-.6, 1.1, 0); g.add(cab);
    const l = new THREE.Mesh(new THREE.SphereGeometry(.25, 8, 6), boatLight); l.position.set(-.6, 1.9, 0); g.add(l);
    g.position.y = -6.4; city.add(g);
    boats.push({ g, a: r() * Math.PI * 2, rad: 150 + r() * 90, sp: .01 + r() * .015 });
  }
  const droneMat = new THREE.MeshBasicMaterial({ color: 0xff5cc8, toneMapped: false });
  const drones = Array.from({ length: 10 }, () => {
    const m = new THREE.Mesh(new THREE.OctahedronGeometry(.6, 0), droneMat); city.add(m);
    return { m, a: r() * Math.PI * 2, rad: 35 + r() * 50, h: 25 + r() * 40, sp: .05 + r() * .08, bob: r() * 6 };
  });
  const walkerGeo = new THREE.CapsuleGeometry(.28, .6, 3, 6), walkerMat = new THREE.MeshStandardMaterial({ color: 0xf5e9eb, emissive: 0x401018 });
  const walkers = Array.from({ length: 30 }, () => {
    const m = new THREE.Mesh(walkerGeo, walkerMat); m.position.y = .6; city.add(m);
    return { m, a: r() * Math.PI * 2, rad: 15 + r() * 9, sp: (r() < .5 ? -1 : 1) * (.03 + r() * .04) };
  });
  // trade effects
  const bursts = [];
  const sparkGeo = new THREE.SphereGeometry(.8, 6, 4);
  function towerTop(bot) {
    const tw = towers.get(bot); if (!tw) return null;
    const p = new THREE.Vector3(0, tw.top + 2, 0); tw.group.localToWorld(p); return p;
  }
  function fireworks(bot, good) {
    const at = towerTop(bot); if (!at) return;
    const cols = good ? [0x38e08c, 0xffe29a, 0xffffff, 0xff5cc8] : [0xff2a3a, 0x7a1020];
    const n = good ? 70 : 26;
    for (let i = 0; i < n; i++) {
      const m = new THREE.Mesh(sparkGeo, new THREE.MeshBasicMaterial({ color: cols[i % cols.length], toneMapped: false, transparent: true }));
      m.position.copy(at); if (good) m.position.y += 8; city.add(m);
      const v = good ? new THREE.Vector3(r() - .5, r() - .3, r() - .5).normalize().multiplyScalar(10 + r() * 8)
        : new THREE.Vector3((r() - .5) * 2, 2 + r() * 3, (r() - .5) * 2);
      bursts.push({ m, v, t: 0, life: good ? 2.2 : 3, grav: good ? 9 : -0.5, shrink: !good });
    }
  }
  function pulse(bot) {
    const at = towerTop(bot); if (!at) return;
    const m = new THREE.Mesh(new THREE.TorusGeometry(3, .25, 6, 40), new THREE.MeshBasicMaterial({ color: 0xffe6ea, toneMapped: false, transparent: true }));
    m.rotation.x = Math.PI / 2; m.position.copy(at); city.add(m);
    bursts.push({ m, v: new THREE.Vector3(0, 6, 0), t: 0, life: 1.6, grav: 0, ring: true });
  }
  let last = 0;
  function tick(t) {
    const dt = Math.min(.1, t - last); last = t;
    for (const c of cars) { c.a += c.dir * c.sp * dt; c.g.position.x = Math.cos(c.a) * c.rad; c.g.position.z = Math.sin(c.a) * c.rad; c.g.rotation.y = -c.a + (c.dir > 0 ? -Math.PI / 2 : Math.PI / 2); }
    for (const b of boats) { b.a += b.sp * dt; b.g.position.x = Math.cos(b.a) * b.rad; b.g.position.z = Math.sin(b.a) * b.rad; b.g.rotation.y = -b.a - Math.PI / 2; b.g.position.y = -6.4 + Math.sin(t * 1.3 + b.rad) * .15; }
    for (const d of drones) { d.a += d.sp * dt; d.m.position.set(Math.cos(d.a) * d.rad, d.h + Math.sin(t + d.bob) * 2, Math.sin(d.a) * d.rad); d.m.rotation.y = t * 2; }
    for (const w of walkers) { w.a += w.sp * dt; w.m.position.x = Math.cos(w.a) * w.rad; w.m.position.z = Math.sin(w.a) * w.rad; w.m.position.y = .6 + Math.abs(Math.sin(t * 8 + w.rad)) * .08; }
    for (let i = bursts.length - 1; i >= 0; i--) {
      const b = bursts[i]; b.t += dt;
      b.v.y -= b.grav * dt; b.m.position.addScaledVector(b.v, dt);
      const k = 1 - b.t / b.life; b.m.material.opacity = Math.max(0, k);
      if (b.ring) b.m.scale.setScalar(1 + b.t * 2.5);
      if (b.shrink) b.m.scale.setScalar(1 + b.t * 1.5);
      if (b.t >= b.life) { city.remove(b.m); b.m.material.dispose(); bursts.splice(i, 1); }
    }
    return bursts.length > 0;
  }
  return { tick, fireworks, pulse };
})();

// --- the crew: each bot is an XTECH robot in front of its tower, with its latest real thought in a
// bubble over its head. Beams light up only when a bot just did something. The demo show plays
// pretend events (clearly labelled) so you can see every animation when the market is closed.
loadRobot().catch(() => null);
const KINDS = { signal: "💡", skipped: "✋", rejected: "⛔", entry: "🟢", exit: "🏁", stop_moved: "🛡", info: "ℹ", error: "⚠" };
// asleep by the user's bedtime setting; "automatic" = the market is closed or the bot is off (never mid-trade)
function stockAsleep(b, id) {
  const running = b && !["stopped", "paused", "error"].includes(b.status) && !b.killed;
  return bedAsleep("stock", id, (!marketOpen() || !running) && !b?.position);
}
const crew = (() => {
  const layer = document.createElement("div"); layer.className = "c3-thoughts"; wrap.appendChild(layer);
  const bubbles = new Map();   // bot id -> element
  const pulses = {};           // bot id -> {at, color}
  const demo = { on: false, timer: 0, thoughts: {} };
  const v = new THREE.Vector3();
  function pulse(bot, color) { pulses[bot] = { at: performance.now(), color }; }
  // each bot's workstation in front of its tower: chair, desk, keyboard and a monitor glowing in
  // the bot's colour (it flashes when the bot acts). The robot sits and types while it runs.
  const RH = 7, SEAT_TOP = 1.9;
  const deskMat = new THREE.MeshStandardMaterial({ color: 0x1a1216, roughness: .35, metalness: .6 });
  const chairMat = new THREE.MeshStandardMaterial({ color: 0x0c0a0c, roughness: .55, metalness: .3 });
  function station(tw) {
    const g = new THREE.Group(); g.position.set(0, .8, 15.5); g.rotation.y = .35;   // in the office in front of the tower
    const box = (w, h, d, m, x, y, z) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); o.castShadow = true; g.add(o); return o; };
    box(1.7, .25, 1.6, chairMat, 0, SEAT_TOP - .12, -.15);                      // seat
    box(1.7, 2.3, .22, chairMat, 0, SEAT_TOP + 1.2, -1.05).rotation.x = -.12;    // backrest
    box(.18, SEAT_TOP - .25, .18, deskMat, 0, (SEAT_TOP - .25) / 2, -.15);       // pole
    box(1.4, .12, .14, deskMat, 0, .06, -.15); box(.14, .12, 1.4, deskMat, 0, .06, -.15);
    box(4.6, .16, 1.8, deskMat, 0, 2.95, 1.85);                                  // desk top
    for (const x of [-2.1, 2.1]) box(.14, 2.9, 1.6, deskMat, x, 1.45, 1.85);
    const glow = new THREE.MeshBasicMaterial({ color: tw.color, toneMapped: false });
    box(4.4, .06, .06, glow, 0, 2.98, 0.96);                                     // neon edge
    box(1.9, .08, .55, chairMat, 0, 3.07, 1.3);                                  // keyboard
    // two monitors angled in at the desk ends, a gap in the middle so the robot shows through
    const screenMat = new THREE.MeshBasicMaterial({ color: tw.color, toneMapped: false, transparent: true, opacity: .55 });
    const screen = { material: screenMat };
    for (const sx of [-1, 1]) {
      const mon = box(1.9, 1.2, .1, deskMat, sx * 1.45, 3.95, 2.25); mon.rotation.set(.06, -sx * .5, 0);
      const sc = new THREE.Mesh(new THREE.PlaneGeometry(1.75, 1.05), screenMat); sc.position.z = -.06; sc.rotation.y = Math.PI; mon.add(sc);
      const back = new THREE.Mesh(new THREE.PlaneGeometry(1.5, .06), glow); back.position.set(0, -.45, .06); mon.add(back);
      box(.14, .75, .14, deskMat, sx * 1.5, 3.35, 2.35);
    }
    // a bed beside the desk for when the bot is done for the day
    const bed = new THREE.Group(); bed.position.set(-4.6, 0, .4); g.add(bed);
    const bbox = (w, h, d, m, x, y, z) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); o.castShadow = true; bed.add(o); return o; };
    bbox(2.6, .5, 8.2, deskMat, 0, .55, 0);                                                        // frame
    bbox(2.4, .4, 7.8, new THREE.MeshStandardMaterial({ color: 0xe8e4e6, roughness: .9 }), 0, 1.0, 0);   // mattress
    const blMat = new THREE.MeshStandardMaterial({ color: new THREE.Color(tw.color).multiplyScalar(.45), roughness: .8 });
    const flat = bbox(2.6, .32, 4.4, blMat, 0, 1.12, 1.6);                      // blanket, bed made
    const cover = new THREE.Group(); bed.add(cover); cover.visible = false;   // blanket over a sleeping robot
    for (const [w, h, d, x, y] of [[2.7, .18, 4.8, 0, 2.3], [.14, 1.1, 4.8, -1.35, 1.75], [.14, 1.1, 4.8, 1.35, 1.75]]) {
      const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), blMat); o.position.set(x, y, 1.9); cover.add(o);
    }
    bed.userData = { flat, cover };
    bbox(1.8, .3, .9, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: .9 }), 0, 1.32, -3.3);   // pillow
    bbox(2.6, 2.2, .25, deskMat, 0, 1.1, -4.1);                                                   // headboard
    bbox(2.2, .06, .06, glow, 0, 2.1, -3.96);                                                     // neon trim
    // the office around desk and bed: floor, a solid back wall, glass sides and a glass roof with neon
    // edges, so you look in from the plaza. No lights of its own (lights were what made the city slow).
    const office = new THREE.Group(); g.add(office);
    const W = 11.6, D = 10.6, H = 9.2, cx = -1.5, cz = .3;
    const floorM = new THREE.MeshStandardMaterial({ color: 0x1b0a10, roughness: .4, metalness: .3 });
    const wallM = new THREE.MeshStandardMaterial({ color: 0x14060b, roughness: .6, emissive: new THREE.Color(tw.color).multiplyScalar(.08) });
    const glassM = new THREE.MeshBasicMaterial({ color: 0xffe6ea, transparent: true, opacity: .025, depthWrite: false, side: THREE.DoubleSide, toneMapped: false });
    const ob = (w, h, d, m, x, y, z) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(cx + x, y, cz + z); office.add(o); return o; };
    ob(W, .2, D, floorM, 0, .1, 0);
    ob(W, H, .3, wallM, 0, H / 2, -D / 2);                       // back wall
    ob(.12, H, D, glassM, -W / 2, H / 2, 0); ob(.12, H, D, glassM, W / 2, H / 2, 0);
    ob(W, H, .12, glassM, 0, H / 2, D / 2);   // open roof: you look in from above
    const frame = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(W, H, D)), new THREE.LineBasicMaterial({ color: tw.color, toneMapped: false }));
    frame.position.set(cx, H / 2, cz); office.add(frame);
    ob(W - 1, .08, .3, glow, 0, H - .25, -D / 2 + .3);            // ceiling light strip
    const light = { intensity: 0, color: new THREE.Color() };    // kept so older code paths stay simple
    tw.group.add(g);
    g.traverse(o => { if (o.isMesh) { o.userData.bot = tw.hit.userData.bot; } });
    return { g, screen, light, bed };
  }
  function robotOf(tw) {
    if (tw.robot || !robotReady()) return tw.robot;
    tw.station = station(tw);
    const r = makeRobot(RH, tw.color); tw.station.g.add(r); tw.robot = r; r.userData.sitK = 1;
    r.traverse(o => { if (o.isMesh) o.userData.bot = tw.hit.userData.bot; });
    return r;
  }
  function thought(id) {
    if (demo.on && demo.thoughts[id]) return demo.thoughts[id];
    const e = (S3.events[id] || [])[0];
    return e ? { kind: e.kind, text: e.text, at: Date.parse(e.ts) || 0 } : null;
  }
  function hide() { layer.hidden = true; }
  function tick(t) {
    layer.hidden = false;
    const now = performance.now(), rect = wrap.getBoundingClientRect();
    const seen = new Set();
    // only the five newest thoughts get a full bubble; the rest show a small icon
    const newest = new Set([...towers.keys()].map(id => [id, thought(id)]).filter(([, th]) => th && th.kind !== "info")
      .sort((a, b) => b[1].at - a[1].at).slice(0, 5).map(([id]) => id));
    for (const [id, tw] of towers) {
      seen.add(id);
      const th = thought(id);
      // the beam: dark until the bot does something, then a bright pulse that fades
      const p = pulses[id], age = p ? (now - p.at) / 1000 : 99;
      const k = age < 4 ? (1 - age / 4) : 0;
      tw.beam.visible = k > 0;
      if (k > 0) { tw.beam.material.opacity = .55 * k * (1 + Math.sin(age * 14) * .25); tw.beam.material.color.set(p.color ?? tw.color); }
      const r = robotOf(tw);
      const b = S3.state?.bots.find(x => x.id === id);
      const fresh = th && newest.has(id) && (Date.now() - th.at < 20000);
      if (r) {
        const running = b && !["stopped", "paused", "error"].includes(b.status) && !b.killed;
        // done for the day (market closed, or the bot is switched off): asleep in bed. The demo show wakes everyone.
        const asleep = !demo.on && stockAsleep(b, id);
        tw.asleep = asleep;
        let mode = asleep ? "sleep" : running || demo.on ? "sittype" : "sit", speed = 1;
        if ((S3.celebrate[id] || 0) > now) mode = "cheer";
        else if ((anim.sadUntil[id] || 0) > now) mode = "sad";
        else if ((anim.pointUntil[id] || 0) > now) mode = "wave";
        else if (b?.position || (fresh && th.kind === "signal")) speed = 1.8;   // busy hands
        animateRobot(r, t, mode, speed);
        // sit in the chair, or stand up beside it to celebrate
        const k = r.userData.sitK += ((isSitting(mode) ? 1 : 0) - r.userData.sitK) * .12;
        const zk = r.userData.bedK = (r.userData.bedK ?? 0) + ((mode === "sleep" ? 1 : 0) - (r.userData.bedK ?? 0)) * .12;
        r.position.set((1 - k) * 2.7 * (1 - zk) + zk * -4.6, k * (SEAT_TOP - SEAT * RH) + zk * (1.2 - LIE * RH), (1 - k) * .4 * (1 - zk) + zk * .9);
        tw.station.bed.userData.cover.visible = zk > .9; tw.station.bed.userData.flat.visible = zk <= .9;
        const st = tw.station, glowK = age < 4 ? 1 - age / 4 : 0;
        st.screen.material.opacity = .45 + glowK * .5 + (mode === "sittype" ? Math.sin(t * 9) * .04 : 0);
      }
      // the thought bubble over the robot's head
      let el = bubbles.get(id);
      if (!el) { el = document.createElement("div"); el.className = "c3-thought"; layer.appendChild(el); bubbles.set(id, el); }
      if (!r || (!th && r.userData.robot.cur !== "Sleep")) { el.hidden = true; continue; }
      v.set(r.position.x, r.userData.robot.cur === "Sleep" ? 3.2 : 7.6, r.position.z); tw.station.g.localToWorld(v); v.project(cityCam);
      const vis = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05 && view === "city";
      el.hidden = !vis; if (!vis) continue;
      el.style.transform = `translate(${(v.x * .5 + .5) * rect.width}px, ${(-v.y * .5 + .5) * rect.height}px) translate(-50%, -100%)`;
      el.classList.toggle("fresh", !!fresh);
      const html = r.userData.robot.cur === "Sleep" && !fresh ? "💤" : fresh ? `<b>${esc(b?.config.name || id)}</b> ${KINDS[th.kind] || "💭"} ${esc(String(th.text || "").slice(0, 120))}` : `${KINDS[th.kind] || "💭"}`;
      if (el._h !== html) { el.innerHTML = html; el._h = html; }
    }
    for (const [id, el] of bubbles) if (!seen.has(id)) { el.remove(); bubbles.delete(id); }
    if (demo.on && now > demo.timer) { demo.timer = now + 1300; demoStep(); }
  }
  // the demo show: pretend events only (labelled DEMO), nothing is traded or saved
  const SCRIPT = [
    ["signal", "price bounced off VWAP with rising volume: watching for an entry"],
    ["skipped", "chop filter: the market is going sideways, no trade"],
    ["entry", "bought 12 shares at 512.40, stop 511.10"],
    ["stop_moved", "up 1R: stop moved to lock in profit"],
    ["exit", "trailing stop: +38.20"],
    ["rejected", "risk rules: daily loss limit reached, trade blocked"],
    ["exit", "stop loss: -14.60"],
  ];
  function demoStep() {
    const ids = [...towers.keys()]; if (!ids.length) return;
    const id = ids[Math.floor(Math.random() * ids.length)];
    const [kind, text] = SCRIPT[Math.floor(Math.random() * SCRIPT.length)];
    demo.thoughts[id] = { kind, text: "(demo) " + text, at: Date.now() };
    effect({ bot: id, kind, text });
  }
  function effect(e) {
    const now = performance.now();
    if (e.kind === "entry") { anim.pointUntil[e.bot] = now + 2600; life.pulse(e.bot); pulse(e.bot, 0xffffff); }
    else if (e.kind === "exit") {
      const m = /([+-]?\d+(?:\.\d+)?)\s*$/.exec(e.text || "");
      const win = m && Number(m[1]) > 0;
      if (!m) pulse(e.bot, 0xffffff);
      else if (win) { S3.celebrate[e.bot] = now + 5000; life.fireworks(e.bot, true); pulse(e.bot, 0x38e08c); }
      else { anim.sadUntil[e.bot] = now + 4000; life.fireworks(e.bot, false); pulse(e.bot, 0xff2a3a); }
    } else if (e.kind === "signal") pulse(e.bot, 0xffd36b);
    else if (e.kind === "rejected") pulse(e.bot, 0xff9f43);
    else if (e.kind === "stop_moved") pulse(e.bot, 0x7fe3ff);
  }
  function setDemo(on) {
    demo.on = on; demo.thoughts = {};
    document.getElementById("c3Demo").classList.toggle("on", on);
    document.getElementById("c3Demo").textContent = on ? "■ Stop demo" : "✨ Demo show";
    document.getElementById("c3DemoBanner").hidden = !on;
  }
  return { tick, hide, effect, setDemo, demo };
})();
wrap.insertAdjacentHTML("beforeend", `<div class="c3-demo-banner" id="c3DemoBanner" hidden>DEMO SHOW: pretend events to show the animations. No trades, nothing saved, not real data.</div>`);
document.getElementById("c3Team").insertAdjacentHTML("afterend", `<button class="c3-team" id="c3Demo" title="Plays pretend events so you can see the animations (nothing is traded)">✨ Demo show</button>`);
document.getElementById("c3Demo").addEventListener("click", () => crew.setDemo(!crew.demo.on));
// bedtime: automatic (asleep when the market is closed or the bot is off), the user's own times, or never
document.getElementById("c3Demo").insertAdjacentHTML("afterend", `<button class="c3-team" id="c3Bed" title="When the robots sleep, and waking them up">🌙 Bedtime</button>`);
wrap.insertAdjacentHTML("beforeend", `<div class="c3-bedpanel" id="c3BedPanel" hidden></div>`);
function drawBedtime() {
  const el = document.getElementById("c3BedPanel");
  const rows = (S3.state?.bots || []).map(b => ({ id: b.id, name: b.config.name, asleep: !crew.demo.on && stockAsleep(b, b.id) }));
  el.innerHTML = `<h4>Bedtime <button class="bt-x" title="Close">✕</button></h4>
    <p>Robots sleep in the bed next to their desk. Waking one keeps it at its desk for a while. Bots keep trading by their own rules either way: this only changes what you see.</p>
    ${bedtimeHtml("stock", rows, "market closed or bot off")}`;
  el.querySelector(".bt-x").addEventListener("click", () => { el.hidden = true; });
  bindBedtime("stock", el, () => setTimeout(drawBedtime, 60));
}
document.getElementById("c3Bed").addEventListener("click", () => {
  const el = document.getElementById("c3BedPanel"); el.hidden = !el.hidden; if (!el.hidden) drawBedtime();
});

// --- render loop: runs only while the City tab is on screen -------------------------------------
const clock = new THREE.Clock();
let raf = 0, size = [0, 0];
function visible() { return wrap.offsetWidth > 50 && wrap.offsetHeight > 50 && !document.hidden; }
function resize() {
  const w = wrap.clientWidth, h = wrap.clientHeight;
  if (w === size[0] && h === size[1]) return;
  size = [w, h];
  renderer.setSize(w, h, false); composer.setSize(w, h); bloom?.setSize(Math.round(w / 2), Math.round(h / 2));
  for (const cam of [cityCam, deskCam]) { cam.aspect = w / h; cam.updateProjectionMatrix(); }
}
function frame() {
  raf = 0;
  if (!renderer || !visible()) return;
  resize();
  const t = clock.getElapsedTime();
  if (view === "city") {
    cityCtl.update();
    for (const tw of towers.values()) { tw.blink.visible = (t + tw.top) % 1.6 < .25; tw.halo.rotation.z = t * .8; tw.halo.position.y = tw.top + 1 + Math.sin(t * 2) * .4; }
    plaza.rotation.z = t * .1;
    life.tick(t); crew.tick(t);
    surf.material.opacity = .14 + Math.sin(t * .9) * .1; surf.scale.setScalar(1 + Math.sin(t * .9) * .012);
    if (vault.userData.blocked) vaultGlow.emissiveIntensity = 1.2 + Math.sin(t * 6) * .6; else vaultGlow.emissiveIntensity = 1.6;
    renderPass.scene = city; renderPass.camera = cityCam;
  } else {
    deskCtl.update(); crew.hide();
    poseRobot(t, S3.state?.bots.find(x => x.id === S3.selected));
    renderWindow(t);
    renderPass.scene = desk; renderPass.camera = deskCam;
  }
  composer.render();
  raf = requestAnimationFrame(frame);
}
function kick() { if (!raf && renderer) raf = requestAnimationFrame(frame); }
document.addEventListener("visibilitychange", kick);

if (renderer) {
  composer = new EffectComposer(renderer);
  renderPass = new RenderPass(city, cityCam); composer.addPass(renderPass);
  bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), .6, .5, .66); composer.addPass(bloom);
  composer.addPass(new OutputPass());
  new ResizeObserver(kick).observe(wrap);
}

// --- public API used by app.js --------------------------------------------------------------------
const City = {
  selected: null,
  update(S) {
    S3.state = S;
    if (S3.selected && !S.bots.some(b => b.id === S3.selected)) { S3.selected = null; if (view === "desk") leaveDesk(); }
    updateTowers(); updateOverlays();
    if (Date.now() - lastCityLoad > 4000) loadCity();
    if (view === "desk") { drawDesk(); if (Date.now() - lastDeskLoad > 2000) loadDesk(); }
    kick();
  },
  event(e) {
    addEvent(e);
    if (e.bot && e.bot !== "*") crew.effect(e);
    if (view === "desk" && e.bot === S3.selected) drawScanner(S3.state?.bots.find(x => x.id === S3.selected));
  },
  redraw() { kick(); },
  onSelect(cb) { S3.onSelect = cb; },
  open(id) { enterDesk(id); },
  // fly the city camera to a bot's workstation in front of its tower
  visit(id) {
    const tw = towers.get(id); if (!tw?.station) return false;
    const p = new THREE.Vector3(0, 3.5, 0); tw.station.g.localToWorld(p);
    const eye = new THREE.Vector3(5, 6.2, 7.5); tw.station.g.localToWorld(eye);
    cityCtl.target.copy(p); cityCam.position.copy(eye); cityCtl.update(); kick();
    return true;
  },
};
window.City = City;
loadEvents();
drawDesk();
