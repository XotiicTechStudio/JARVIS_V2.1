// The project factory: one conveyor per production row, stations along it, the row's robots at
// their desks, and project cards riding the belt. Everything comes from /api/factory: a card
// moves only when its crew's run passed review or when you move it; belts roll only while a
// row's agents are really working.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { animateRobot, loadRobot, makeRobot as makeXtech, robotReady, SEAT, setRobotEnv } from "/static/robot.js";

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
async function api(path, body) {
  const o = body === undefined ? {} : { method: "POST", headers: { "X-Worlds": "1", "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const dur = s => s == null ? "" : s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const STATE = { waiting: "waiting for agents", queued: "queued (crew busy)", working: "agents working", needs_you: "waiting for you", stuck: "stuck: see report", done: "finished" };

let B = null, ROWS = [], sel = null;

// --- the board -----------------------------------------------------------------------------
function cardHTML(c) {
  const st = c.state === "working" ? `started ${clock(c.started)}` + (c.usual_seconds ? ` · usually ~${dur(c.usual_seconds)} (${c.usual_from} past)` : "") : "";
  const btn = [];
  if (["waiting", "stuck"].includes(c.state)) btn.push(`<button data-a="run" class="primary">${c.state === "stuck" ? "Retry" : "Agents: go"}</button>`);
  if (c.state === "needs_you") btn.push(`<button data-a="approve" class="primary">I did it: next</button>`);
  if (c.state === "working") btn.push(`<button data-a="stop">Stop</button>`);
  if (c.state !== "done") btn.push(`<button data-a="auto">${c.auto ? "Auto: on" : "Auto: off"}</button>`);
  if (c.station > 0 && c.state !== "working") btn.push(`<button data-a="back">Back</button>`);
  if (c.state !== "working") btn.push(`<button data-a="archive">Archive</button>`);
  return `<div class="fcard s-${c.state}${sel === c.id ? " sel" : ""}" data-id="${c.id}">
    <div class="fc-top"><b>${esc(c.title)}</b><span class="fc-st">${esc(c.station_label)}</span></div>
    <div class="small">${STATE[c.state] || c.state}${st ? " · " + st : ""}</div>
    <div class="btns">${btn.join("")}</div></div>`;
}
function renderBoard() {
  $("fBoard").innerHTML = B.rows.map(r => `<div class="frow">
    <h4 style="--c:${r.color}">${esc(r.name)} <small>${r.cards.length} card${r.cards.length === 1 ? "" : "s"}${(() => { const w = [...new Set(r.working.map(x => x.status).filter(x => x && x !== "idle"))]; return w.length ? " · crew " + esc(w.join(", ")) : ""; })()}</small></h4>
    ${r.cards.map(cardHTML).join("") || `<p class="small">Empty line.</p>`}</div>`).join("");
  if (sel) showDetail(sel);
}
async function showDetail(id) {
  sel = id;
  let c;
  try { c = await api(`/api/factory/cards/${id}`); } catch { $("fDetail").innerHTML = ""; return; }
  const row = ROWS.find(r => r.key === c.row);
  const steps = row.stations.map((s, i) => `<li class="${i < c.station ? "done" : i === c.station ? "now" : ""}">${esc(s.label)} <small>${s.who === "you" ? "you" : "agents"}</small></li>`).join("");
  const hist = c.history.slice().reverse().map(e => `<div class="fh ${e.ok === false ? "bad" : ""}">
    <small>${clock(e.at)} · ${e.by}${e.station != null && row.stations[e.station] ? " · " + esc(row.stations[e.station].label) : ""}${e.seconds != null ? " · took " + dur(e.seconds) : ""}</small>
    ${e.note ? `<div>${esc(e.note)}</div>` : ""}${e.review ? `<div class="small">Review: ${esc(e.review.slice(0, 300))}</div>` : ""}
    ${e.report ? `<details><summary>Report</summary><pre>${esc(e.report)}</pre></details>` : ""}</div>`).join("");
  const here = row.stations[c.station];
  $("fDetail").innerHTML = `<h3>${esc(c.title)}</h3><p class="small">${esc(c.brief || "")}</p>
    <ol class="fsteps">${steps}</ol>
    ${here ? `<p class="small"><b>${here.who === "you" ? "Your job" : "Agents' job"} here:</b> ${esc(here.work)}</p>` : ""}
    <h3>History <small>real events</small></h3>${hist || `<p class="small">Nothing yet.</p>`}`;
}

async function act(id, a) {
  const c = B.rows.flatMap(r => r.cards).find(x => x.id === id);
  const body = a === "auto" ? { on: !c.auto } : a === "back" ? { station: c.station - 1 } : {};
  try { await api(`/api/factory/cards/${id}/${a === "back" ? "move" : a}`, body); $("fMsg").textContent = ""; }
  catch (e) { $("fMsg").textContent = e.message; }
  load();
}

// --- 3D warehouse ----------------------------------------------------------------------------
// A big dark warehouse: tall walls with window grids, steel columns, hanging light strips, a
// concrete floor with yellow lanes. On the back wall the giant "THE FLOOR RIGHT NOW" board
// (drawn from the real cards). One conveyor per row; at each station a booth: lit frame,
// chain-link fence, shelves of binders, crates, a magenta desk with a robot on a tablet (agent
// stations) or an empty chair and "YOUR TURN" (your stations). Cards are parcels on the belt.
// Click a booth or parcel to walk up to it; "Floor" or Esc goes back.
const wrap = $("factoryWrap"), canvas = $("factory3d"), tips = $("factoryTips");
let renderer = null, scene, camera, controls, floorGroup, boardTex = null, boardCanvas = null;
const panels = {};
let belts = [], workers = [], parcels = [], booths = [], tipEls = [], fly = null;
// the crew: XTECH robots that live through rebuilds. A station that's working has its robot at the
// desk; otherwise the robot walks to the charging wall (left side) and docks until it's needed.
const crew = new Map();          // "row:station" -> robot state
let crewGroup = null, seats = [], docks = [];
const XR = 2.5, WALL_X = -52.6, DOCK_Z0 = -44, DOCK_GAP = 2.3, LANE_X = -48.5;
const clock3 = new THREE.Clock();
const GAP = 7, ROWGAP = 10.5, X0 = -22, Z0 = -34;
const HOME = { pos: new THREE.Vector3(-4, 21, 36), look: new THREE.Vector3(2, 5, -18) };

function rngOf(seed) { let s = (seed >>> 0) || 1; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296); }
function tex(w, h, draw) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
function plate(text, sub, color, w = 512, h = 128) {
  return tex(w, h, (g) => {
    g.fillStyle = "#0b0c10"; g.fillRect(0, 0, w, h); g.strokeStyle = color; g.lineWidth = 6; g.strokeRect(3, 3, w - 6, h - 6);
    g.fillStyle = "#f2f4f8"; g.font = "600 46px Segoe UI, sans-serif"; g.textBaseline = "middle"; g.fillText(text, 24, h * .4);
    if (sub) { g.fillStyle = color; g.font = "500 26px Segoe UI, sans-serif"; g.fillText(sub, 24, h * .78); }
  });
}
const M = {};
function mats() {
  const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: .7, metalness: .1, ...o });
  M.floor = std(0x5a5560, { roughness: .95 });
  M.wall = std(0x14161c, { roughness: .9 });
  M.steel = std(0x2b2f37, { metalness: .6, roughness: .45 });
  M.belt = std(0x1b1d22, { roughness: .8 });
  M.charge = new THREE.MeshBasicMaterial({ color: 0x1f5a45 });
  M.dockPlate = std(0x5a606c, { metalness: .25, roughness: .5 });
  M.roller = std(0x5d636e, { metalness: .8, roughness: .3 });
  M.desk = std(0xc8326e, { roughness: .55 });
  M.deskTop = std(0x9a9ea8, { roughness: .45, metalness: .15 });
  M.rail = std(0xf2b21c, { emissive: 0x4a3000, roughness: .4, metalness: .3 });
  M.ring = new THREE.MeshBasicMaterial({ color: 0xfff4e6 });
  M.trim = std(0xffa21f, { emissive: 0x6a3a00, roughness: .4 });
  M.white = std(0xf1f3f6, { roughness: .35, metalness: .05 });
  M.visor = std(0x0d1016, { roughness: .15, metalness: .6 });
  M.dark = std(0x23262d);
  M.crate = std(0x9a6a3c, { roughness: .9 });
  M.disc = std(0x2c2f36, { metalness: .4, roughness: .35 });
  M.yellow = new THREE.MeshBasicMaterial({ color: 0xe8b21a });
  M.fence = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide,
    map: tex(128, 128, (g) => { g.strokeStyle = "rgba(170,175,185,.55)"; g.lineWidth = 3;
      for (let i = -128; i < 256; i += 22) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i + 128, 128); g.stroke(); g.beginPath(); g.moveTo(i + 128, 0); g.lineTo(i, 128); g.stroke(); } }) });
  M.fence.map.wrapS = M.fence.map.wrapT = THREE.RepeatWrapping; M.fence.map.repeat.set(3, 2);
  M.night = tex(512, 256, (g, w, h) => {
    g.fillStyle = "#07080b"; g.fillRect(0, 0, w, h); const r = rngOf(9);
    for (let i = 0; i < 260; i++) { g.fillStyle = r() < .7 ? `rgba(255,220,170,${.2 + r() * .5})` : `rgba(120,180,255,${.2 + r() * .4})`; g.fillRect(r() * w, h * .45 + r() * h * .5, 2 + r() * 3, 2 + r() * 3); }
    g.strokeStyle = "#1c1f26"; g.lineWidth = 8; for (let x = 0; x <= w; x += 64) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); }
    for (let y = 0; y <= h; y += 64) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); } });
  // daytime: sky, a lawn and trees and palms outside a black window grid (the warehouse look)
  M.day = tex(512, 256, (g, w, h) => {
    const sky = g.createLinearGradient(0, 0, 0, h * .7); sky.addColorStop(0, "#8fc1ea"); sky.addColorStop(1, "#e4f0f7");
    g.fillStyle = sky; g.fillRect(0, 0, w, h); const r = rngOf(4);
    for (let i = 0; i < 5; i++) { g.fillStyle = "rgba(255,255,255,.55)"; const cx = r() * w, cy = 20 + r() * 60; for (let k = 0; k < 4; k++) { g.beginPath(); g.ellipse(cx + k * 14, cy + (k % 2) * 4, 18, 8, 0, 0, 7); g.fill(); } }
    g.fillStyle = "#6f9a5a"; g.fillRect(0, h * .7, w, h * .3); g.fillStyle = "#cfd6d2"; g.fillRect(0, h * .86, w, h * .05);
    for (let i = 0; i < 14; i++) { const x = r() * w, s = 14 + r() * 16; g.fillStyle = r() < .5 ? "#3f6e3a" : "#4f7f43";
      g.beginPath(); g.arc(x, h * .7 - s * .6, s, 0, 7); g.arc(x + s * .7, h * .7 - s * .3, s * .7, 0, 7); g.fill(); }
    for (let i = 0; i < 5; i++) { const x = 30 + r() * (w - 60), top = h * .25 + r() * 30;
      g.strokeStyle = "#7a6a52"; g.lineWidth = 4; g.beginPath(); g.moveTo(x, h * .72); g.quadraticCurveTo(x + 6, (top + h * .72) / 2, x + 3, top); g.stroke();
      g.strokeStyle = "#3d6b3a"; g.lineWidth = 4; for (let k = 0; k < 7; k++) { const a = -Math.PI + k * Math.PI / 6; g.beginPath(); g.moveTo(x + 3, top); g.quadraticCurveTo(x + 3 + Math.cos(a) * 16, top + Math.sin(a) * 12 - 6, x + 3 + Math.cos(a) * 28, top + 10 + Math.abs(Math.cos(a)) * 8); g.stroke(); } }
    g.strokeStyle = "#0d0f13"; g.lineWidth = 7; for (let x = 0; x <= w; x += 64) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); }
    for (let y = 0; y <= h; y += 64) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); }
    g.lineWidth = 3; for (let x = 32; x <= w; x += 64) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); } });
  M.day.wrapS = M.night.wrapS = THREE.RepeatWrapping;
  M.windows = new THREE.MeshBasicMaterial({ map: M.day, toneMapped: false });
  sky();}
// the windows follow your real clock: daylight 7 AM to 7 PM, the night city otherwise
function sky() {
  const h = new Date().getHours(), want = h >= 7 && h < 19 ? M.day : M.night;
  if (M.windows && M.windows.map !== want) { M.windows.map = want; M.windows.needsUpdate = true; }
}
const BOX = (w, h, d, m, x, y, z, parent) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); parent.add(o); return o; };

function warehouse() {
  const g = new THREE.Group(), W = 110, D = 100, H = 30;
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, D), M.floor); floor.rotation.x = -Math.PI / 2; floor.position.set(0, 0, 0); g.add(floor);
  BOX(W, H, .5, M.wall, 0, H / 2, -D / 2, g); BOX(.5, H, D, M.wall, -W / 2, H / 2, 0, g); BOX(.5, H, D, M.wall, W / 2, H / 2, 0, g);
  [[-W / 2 + .4, Math.PI / 2], [W / 2 - .4, -Math.PI / 2]].forEach(([x, ry]) => {
    const geo = new THREE.PlaneGeometry(D - 14, 15), uv = geo.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * 5);   // five window bays along the wall
    const w = new THREE.Mesh(geo, M.windows); w.position.set(x, H * .55, 2); w.rotation.y = ry; g.add(w); });
  for (let x = -W / 2 + 8; x < W / 2; x += 18) {
    const w = new THREE.Mesh(new THREE.PlaneGeometry(14, 8), M.windows); w.position.set(x, H * .84, -D / 2 + .3); g.add(w); }
  for (let x = -W / 2 + 6; x <= W / 2 - 6; x += 18) if (Math.abs(x - 2) > 25) BOX(.9, H, .9, M.steel, x, H / 2, -D / 2 + 1, g);  // none across the board
  for (let z = -D / 2 + 6; z < D / 2; z += 14) {
    BOX(W, .6, .4, M.steel, 0, H - .5, z, g);
    // hanging light bars: a dark housing with a warm orange glowing underside
    const LB = 13;   // they hang low over the lines on long cables, like the video; none in front of the board
    if (z > -40) for (const x of [-30, 0, 30]) {
      const glow = new THREE.MeshBasicMaterial({ color: 0xffa040, toneMapped: false });
      BOX(26, .4, .8, M.dark, x, LB, z, g); BOX(25.6, .08, .6, glow, x, LB - .22, z, g);
      for (const dz of [-.42, .42]) BOX(25.8, .14, .05, glow, x, LB - .08, z + dz, g);   // warm edges you see from above
      for (const dx of [-12, 12]) BOX(.04, H - LB, .04, M.steel, x + dx, (H + LB) / 2, z, g);
      const l = new THREE.PointLight(0xffc48a, 60, 45, 1.4); l.position.set(x, H - 4, z); g.add(l);   // light from high up: low lights cost far more
    }
  }
  return g;
}

function drawBoard() {
  if (!boardCanvas || !B) return;
  const g = boardCanvas.getContext("2d"), w = boardCanvas.width, h = boardCanvas.height;
  g.fillStyle = "#06070a"; g.fillRect(0, 0, w, h);
  g.fillStyle = "#e9ecf2"; g.font = "600 52px Segoe UI, sans-serif"; g.fillText("T H E   F L O O R   R I G H T   N O W", 60, 90);
  g.fillStyle = "#8b93a3"; g.font = "28px Segoe UI, sans-serif"; g.fillText(new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }), w - 200, 90);
  g.fillStyle = "#e9ecf2"; g.fillRect(60, 112, w - 120, 4);
  const maxSt = Math.max(...B.rows.map(r => r.stations.length)), left = 330, colW = (w - left - 60) / maxSt, rowH = (h - 230) / B.rows.length;
  for (let i = 0; i < maxSt; i++) { g.fillStyle = "#6f7787"; g.font = "24px Segoe UI, sans-serif"; g.fillText(String(i + 1).padStart(2, "0"), left + i * colW + 16, 150); }
  const dot = { working: "#4fc3ff", queued: "#9aa3b2", waiting: "#e9ecf2", needs_you: "#ffb547", stuck: "#ff4d6d", done: "#38e08c" };
  B.rows.forEach((r, ri) => {
    const y = 175 + ri * rowH;
    g.fillStyle = r.color; g.font = "600 32px Segoe UI, sans-serif"; g.fillText(r.name.toUpperCase(), 60, y + rowH * .5);
    g.fillStyle = "#6f7787"; g.font = "22px Segoe UI, sans-serif"; g.fillText(`${r.cards.length} card${r.cards.length === 1 ? "" : "s"}`, 60, y + rowH * .5 + 30);
    r.stations.forEach((s, si) => {
      const here = r.cards.filter(c => Math.min(c.station, r.stations.length - 1) === si && c.state !== "done");
      const x = left + si * colW;
      g.fillStyle = "#8b93a3"; g.font = "18px Segoe UI, sans-serif"; g.fillText(s.label.slice(0, 14), x + 14, y + 22);
      if (here.length) { g.strokeStyle = "#e9ecf2"; g.lineWidth = 3; g.strokeRect(x + 8, y + 30, colW - 16, rowH - 44); }
      g.fillStyle = here.length ? "#ffffff" : "#2c313b"; g.font = "600 64px Consolas, monospace"; g.fillText(String(here.length), x + colW / 2 - 18, y + rowH * .62);
      here.slice(0, 6).forEach((c, k) => { g.fillStyle = dot[c.state] || "#fff"; g.beginPath(); g.arc(x + 24 + k * 18, y + rowH - 26, 6, 0, 7); g.fill(); });
    });
  });
  const leg = [["Agents working", "#4fc3ff"], ["Waiting for agents", "#e9ecf2"], ["Needs you", "#ffb547"], ["Stuck", "#ff4d6d"], ["Queued", "#9aa3b2"]];
  leg.forEach(([t, c], i) => { g.fillStyle = c; g.beginPath(); g.arc(80 + i * 300, h - 40, 9, 0, 7); g.fill(); g.fillStyle = "#aab2c0"; g.font = "24px Segoe UI, sans-serif"; g.fillText(t, 100 + i * 300, h - 32); });
  boardTex.needsUpdate = true;
  drawPanels(); sky();
}
function drawPanels() {
  const now = new Date(), cards = B.rows.flatMap(r => r.cards);
  const n = (st) => cards.filter(c => c.state === st).length;
  const panel = (key, draw) => { const p = panels[key]; if (!p) return; const g = p.c.getContext("2d"), w = p.c.width, h = p.c.height;
    g.fillStyle = "#08090c"; g.fillRect(0, 0, w, h); g.fillStyle = "#e9ecf2"; g.fillRect(48, 70, w - 96, 3); draw(g, w, h); p.t.needsUpdate = true; };
  panel("clock", (g, w) => {
    g.fillStyle = "#8b93a3"; g.font = "600 30px Segoe UI, sans-serif"; g.fillText("L O C A L   T I M E", 48, 52);
    g.fillStyle = "#ffffff"; g.font = "600 190px Segoe UI, sans-serif"; g.fillText(now.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }), 48, 290);
    g.fillStyle = "#aab2c0"; g.font = "40px Segoe UI, sans-serif"; g.fillText(now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" }), 52, 360);
    [["Working", n("working"), "#4fc3ff"], ["Needs you", n("needs_you"), "#ffb547"], ["Stuck", n("stuck"), "#ff4d6d"]].forEach(([t, v, c], i) => {
      const x = 52 + i * 310; g.fillStyle = c; g.font = "600 96px Consolas, monospace"; g.fillText(String(v), x, 510); g.fillStyle = "#8b93a3"; g.font = "30px Segoe UI, sans-serif"; g.fillText(t, x + 4, 556); });
  });
  panel("today", (g) => {
    const day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000;
    const done = cards.filter(c => c.state === "done" && c.updated >= day0).sort((a, b) => b.updated - a.updated);
    g.fillStyle = "#8b93a3"; g.font = "600 30px Segoe UI, sans-serif"; g.fillText("F I N I S H E D   T O D A Y", 48, 52);
    g.fillStyle = "#38e08c"; g.font = "600 170px Consolas, monospace"; g.fillText(String(done.length), 48, 250);
    g.font = "34px Segoe UI, sans-serif";
    if (!done.length) { g.fillStyle = "#6f7787"; g.fillText("Nothing finished yet today.", 52, 330); }
    done.slice(0, 5).forEach((c, i) => { g.fillStyle = "#e9ecf2"; g.fillText(`${clock(c.updated)}  ${c.title}`.slice(0, 44), 52, 330 + i * 52); });
  });
}

function robot(col) {
  const r = new THREE.Group();
  const torso = new THREE.Mesh(new THREE.CapsuleGeometry(.55, .7, 6, 16), M.white); torso.position.y = 1.55; r.add(torso);
  const chest = new THREE.Mesh(new THREE.SphereGeometry(.42, 16, 12), M.dark); chest.scale.set(1, .5, .3); chest.position.set(0, 1.75, .45); r.add(chest);
  const head = new THREE.Group(); head.position.y = 2.6; r.add(head);
  head.add(new THREE.Mesh(new THREE.SphereGeometry(.5, 24, 18), M.white));
  const visor = new THREE.Mesh(new THREE.SphereGeometry(.47, 24, 12, -1.1, 2.2, 1.0, 1.0), M.visor); visor.position.z = .06; head.add(visor);
  const eyes = new THREE.Mesh(new THREE.PlaneGeometry(.36, .06), new THREE.MeshBasicMaterial({ color: col })); eyes.position.set(0, .05, .53); head.add(eyes);
  const ear = new THREE.Mesh(new THREE.CylinderGeometry(.12, .12, .14, 12), M.dark); ear.rotation.z = Math.PI / 2; ear.position.x = .52; head.add(ear);
  const arms = [];
  for (const sx of [-1, 1]) {
    const sh = new THREE.Group(); sh.position.set(.72 * sx, 1.95, 0); r.add(sh);
    const up = new THREE.Mesh(new THREE.CapsuleGeometry(.15, .5, 4, 10), M.white); up.position.y = -.35; sh.add(up);
    const el = new THREE.Group(); el.position.y = -.7; sh.add(el);
    const lo = new THREE.Mesh(new THREE.CapsuleGeometry(.13, .45, 4, 10), M.dark); lo.position.y = -.3; el.add(lo);
    sh.rotation.x = -1.0; el.rotation.x = -.6; arms.push({ sh, el });
  }
  const chair = new THREE.Group(); r.add(chair);
  BOX(1.2, .15, 1.1, M.dark, 0, .95, -.1, chair); BOX(1.2, 1.2, .15, M.dark, 0, 1.5, -.7, chair); BOX(.12, .9, .12, M.steel, 0, .45, -.1, chair);
  r.userData = { head, eyes, arms }; return r;
}
function tabletTex(lines, lit) {
  return tex(384, 256, (g, w, h) => {
    g.fillStyle = lit ? "#0e1a2a" : "#0b0c10"; g.fillRect(0, 0, w, h);
    g.fillStyle = lit ? "#ff9a3c" : "#2a2d35"; for (let i = 0; i < 18; i++) g.fillRect(14 + i * 20, 18, 14, 10);
    g.fillStyle = lit ? "#4fc3ff" : "#30343c"; for (let i = 0; i < 40; i++) g.fillRect(14 + i * 9, 120 - (lit ? (Math.sin(i) * 20 + 30) : 6), 5, lit ? (Math.sin(i) * 20 + 30) : 6);
    g.fillStyle = "#e9ecf2"; g.font = "600 22px Segoe UI, sans-serif"; lines.forEach((t, i) => g.fillText(String(t).slice(0, 28), 14, 170 + i * 30));
  });
}
function booth(r, s, si, x, z, col, cards) {
  const b = new THREE.Group(); b.position.set(x, 0, z); floorGroup.add(b);
  const lightMat = new THREE.MeshBasicMaterial({ color: s.who === "you" ? 0xffb547 : col });
  // the booth stands on a pad in its line's colour, with a bright edge
  const pad = new THREE.Mesh(new THREE.PlaneGeometry(6.6, 5.2), new THREE.MeshStandardMaterial({ color: col.clone().multiplyScalar(.62), roughness: .85 }));
  pad.rotation.x = -Math.PI / 2; pad.position.set(0, .02, -3.3); b.add(pad);
  for (const [w, d, px, pz] of [[6.6, .08, 0, -.7], [6.6, .08, 0, -5.9], [.08, 5.2, -3.3, -3.3], [.08, 5.2, 3.3, -3.3]]) BOX(w, .03, d, lightMat, px, .03, pz, b);
  // frame over the belt with a light strip
  for (const dx of [-2.6, 2.6]) BOX(.18, 4.4, .18, M.steel, dx, 2.2, -1.2, b);
  BOX(5.4, .25, .3, M.steel, 0, 4.4, -1.2, b); BOX(5.2, .1, .12, lightMat, 0, 4.25, -1.05, b);
  BOX(.08, 3.6, .08, lightMat, -2.5, 2.4, -1.05, b);
  // fence, shelves with binders, crates, discs (decor; seeded so it never jumps around)
  const fence = new THREE.Mesh(new THREE.PlaneGeometry(6.4, 3.6), M.fence); fence.position.set(0, 1.8, -5.6); b.add(fence);
  const rr = rngOf(si * 31 + r.key.length * 7);
  if (rr() < .6) {
    BOX(1.8, .08, .6, M.steel, -1.9, 1.2, -5.1, b); BOX(1.8, .08, .6, M.steel, -1.9, 2.0, -5.1, b);
    const binders = ["#ff5a8a", "#4fc3ff", "#7dff9a", "#b388ff", "#ffb74d", "#ffffff"];
    for (const y of [1.45, 2.25]) for (let i = 0; i < 9; i++) BOX(.14, .42, .45, new THREE.MeshStandardMaterial({ color: binders[(i + Math.floor(rr() * 6)) % 6] }), -2.65 + i * .19, y, -5.1, b);
  }
  if (rr() < .5) { BOX(.9, .7, .9, M.crate, 2.2, .35, -4.8, b); if (rr() < .5) BOX(.7, .55, .7, M.crate, 2.25, .98, -4.8, b); }
  if (rr() < .5) for (let k = 0; k < 2; k++) for (let j = 0; j < 4; j++) { const d = new THREE.Mesh(new THREE.CylinderGeometry(.45, .45, .16, 24), M.disc); d.position.set(-2.3 + k * 1.0, .95 + j * .2 + 0.1, -2.6); b.add(d); }
  // desk
  BOX(4.2, .1, 1.6, M.deskTop, .3, .93, -3.2, b); BOX(4.24, .06, .08, M.trim, .3, .93, -2.4, b);
  BOX(4.1, .78, .08, M.desk, .3, .48, -2.5, b);
  for (const dx of [-1.65, 2.25]) BOX(.12, .88, 1.5, M.desk, dx, .44, -3.2, b);
  if (r.key === "video") {   // media booths film things: a ring light on a tripod and a camera on the desk
    const ring = new THREE.Mesh(new THREE.TorusGeometry(.42, .06, 10, 32), M.ring); ring.position.set(-2.4, 2.5, -3.5); ring.rotation.y = .6; b.add(ring);
    for (let k = 0; k < 3; k++) { const leg = BOX(.04, 1.4, .04, M.dark, -2.4 + Math.cos(k * 2.1) * .3, .65, -3.5 + Math.sin(k * 2.1) * .3, b); leg.rotation.set(Math.sin(k * 2.1) * .22, 0, -Math.cos(k * 2.1) * .22); }
    BOX(.05, 1.0, .05, M.dark, -2.4, 1.75, -3.5, b);
    BOX(.4, .28, .26, M.dark, 1.9, 1.32, -3.3, b); const lens = new THREE.Mesh(new THREE.CylinderGeometry(.1, .12, .22, 16), M.visor); lens.rotation.x = Math.PI / 2; lens.position.set(1.9, 1.32, -3.08); b.add(lens);
    for (let k = 0; k < 3; k++) BOX(.03, .36, .03, M.dark, 1.9 + Math.cos(k * 2.1) * .12, 1.08, -3.3 + Math.sin(k * 2.1) * .12, b);
  }
  const here = cards.filter(c => c.station === si && c.state !== "done");
  const busy = here.some(c => c.state === "working");
  // floating station badge: number + how many cards are at this station right now (real)
  const badge = new THREE.Sprite(new THREE.SpriteMaterial({ depthWrite: false, map: tex(256, 96, (g, w, h) => {
    g.fillStyle = "rgba(14,15,20,.92)"; g.beginPath(); g.roundRect(4, 8, w - 8, h - 16, 38); g.fill();
    g.strokeStyle = r.color; g.lineWidth = 4; g.stroke();
    g.fillStyle = r.color; g.font = "700 44px Segoe UI, sans-serif"; g.textBaseline = "middle"; g.fillText(String(si + 1).padStart(2, "0"), 34, h / 2 + 2);
    g.fillStyle = busy ? "#38e08c" : here.length ? "#e9ecf2" : "#3a3f4a"; g.beginPath(); g.arc(186, h / 2, 26, 0, 7); g.fill();
    g.fillStyle = busy || here.length ? "#0b0c10" : "#9aa3b2"; g.font = "700 30px Segoe UI, sans-serif"; g.textAlign = "center"; g.fillText(String(here.length), 186, h / 2 + 2); }) }));
  badge.scale.set(1.7, .64, 1); badge.position.set(1.6, 5.1, -1.2); b.add(badge);
  const screenLines = here.length ? [here[0].title, STATE[here[0].state] || here[0].state] : [s.label, s.who === "you" ? "your station" : "idle"];
  const tablet = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.0), new THREE.MeshBasicMaterial({ map: tabletTex(screenLines, busy) }));
  tablet.position.set(.3, 1.4, -2.75); tablet.rotation.x = -.35; b.add(tablet);
  BOX(1.62, 1.1, .05, new THREE.MeshStandardMaterial({ color: 0x9fd3ff, emissive: busy ? 0x1d4f7a : 0x000000 }), .3, 1.4, -2.79, b).rotation.x = -.35;
  // wall monitor grid behind
  const mon = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 1.6), new THREE.MeshBasicMaterial({ map: tex(320, 160, (g, w, h) => {
    const cs = ["#2a4f9a", "#2f8f6a", "#6a2f9a", "#1d6f8a", "#8a2f6a", "#3d7a2f"];
    for (let i = 0; i < 6; i++) { g.fillStyle = busy ? cs[i] : "#1a1c22"; g.fillRect((i % 3) * 106 + 4, Math.floor(i / 3) * 78 + 4, 100, 72); }
    if (busy) { g.strokeStyle = "#e9ecf2"; g.lineWidth = 3; g.beginPath(); g.moveTo(40, 110); g.lineTo(120, 60); g.lineTo(190, 95); g.lineTo(280, 40); g.stroke(); } }) }));
  mon.position.set(.3, 3.3, -5.5); b.add(mon);
  if (s.who === "agents" && robotReady()) {
    BOX(1.2, .15, 1.1, M.dark, .3, .95, -4.3, b); BOX(1.2, 1.2, .15, M.dark, .3, 1.5, -4.9, b); BOX(.12, .9, .12, M.steel, .3, .45, -4.3, b);
    seats.push({ key: `${r.key}:${si}`, col, busy, x: x + .3, z: z - 4.3, aisleX: x + 3.5, aisleZ: z - 7.4 });
  } else if (s.who === "agents") {
    const bot = robot(col); bot.position.set(.3, 0, -4.2); b.add(bot);
    workers.push({ bot, busy, seed: si + r.key.length * 5 });
  } else {
    BOX(1.2, .15, 1.1, M.dark, .3, .95, -4.3, b); BOX(1.2, 1.2, .15, M.dark, .3, 1.5, -4.9, b);
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(2.2, .55), new THREE.MeshBasicMaterial({ map: plate("YOUR TURN", "", "#ffb547", 256, 64) }));
    sign.position.set(.3, 2.4, -4.6); b.add(sign);
  }
  // name plate on the belt front
  const p = new THREE.Mesh(new THREE.PlaneGeometry(3.0, .75), new THREE.MeshBasicMaterial({ map: plate(`${String(si + 1).padStart(2, "0")} ${s.label}`, s.who === "you" ? "you" : "agents", s.who === "you" ? "#ffb547" : r.color) }));
  p.position.set(0, .55, 1.32); b.add(p);
  // yellow hazard lane in front
  BOX(GAP, .02, .12, M.yellow, 0, .01, 2.3, b);
  const hit = BOX(GAP - .4, 4.5, 7, new THREE.MeshBasicMaterial({ visible: false }), 0, 2.2, -2.4, b);
  hit.userData.booth = { row: r.key, station: si, x, z };
  booths.push(hit);
}
function conveyor(r, ri, z, n) {
  const len = n * GAP, x0 = X0 - GAP / 2;
  BOX(len, .3, 2.2, M.belt, x0 + len / 2, .95, z, floorGroup);
  BOX(len, .2, .15, M.steel, x0 + len / 2, 1.05, z + 1.15, floorGroup); BOX(len, .2, .15, M.steel, x0 + len / 2, 1.05, z - 1.15, floorGroup);
  for (let x = x0 + .5; x < x0 + len; x += 3) { BOX(.12, .9, .12, M.steel, x, .45, z + 1, floorGroup); BOX(.12, .9, .12, M.steel, x, .45, z - 1, floorGroup); }
  const rollers = [];
  for (let x = x0 + .3; x < x0 + len; x += .55) {
    const c = new THREE.Mesh(new THREE.CylinderGeometry(.1, .1, 2.1, 10), M.roller); c.rotation.x = Math.PI / 2; c.position.set(x, 1.13, z); floorGroup.add(c); rollers.push(c); }
  belts.push({ rollers, working: r.cards.some(c => c.state === "working") });
  BOX(len, .09, .09, M.rail, x0 + len / 2, 1.2, z + 2.1, floorGroup);
  for (let x = x0; x <= x0 + len + .01; x += GAP / 2) BOX(.09, 1.2, .09, M.rail, x, .6, z + 2.1, floorGroup);
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 1.05), new THREE.MeshBasicMaterial({ map: plate(r.name, `${r.cards.length} on the line`, r.color) }));
  sign.position.set(x0 - 2.6, 1.6, z); sign.rotation.y = Math.PI / 2 * .35; floorGroup.add(sign);
}
function init3d() {
  if (renderer) return;
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.1;
  scene = new THREE.Scene(); scene.background = new THREE.Color(0x07080b); scene.fog = new THREE.Fog(0x07080b, 60, 140);
  camera = new THREE.PerspectiveCamera(42, 2, .1, 400); camera.position.copy(HOME.pos);
  controls = new OrbitControls(camera, canvas); controls.target.copy(HOME.look); controls.enableDamping = true; controls.maxPolarAngle = 1.45; controls.maxDistance = 110;
  scene.add(new THREE.HemisphereLight(0xc9dcff, 0x3a3240, 1.0));
  const key = new THREE.DirectionalLight(0xffe6cc, .9); key.position.set(-20, 40, 30); scene.add(key);
  mats(); scene.add(warehouse());
  boardCanvas = document.createElement("canvas"); boardCanvas.width = 2048; boardCanvas.height = 1024;
  boardTex = new THREE.CanvasTexture(boardCanvas); boardTex.colorSpace = THREE.SRGBColorSpace; boardTex.anisotropy = 8;
  const board = new THREE.Mesh(new THREE.PlaneGeometry(44, 22), new THREE.MeshBasicMaterial({ map: boardTex }));
  board.position.set(2, 15.5, -49.4); scene.add(board);
  BOX(45, 23, .4, M.steel, 2, 15.5, -49.8, scene);
  for (const [x, key] of [[-40, "clock"], [34, "today"]]) {
    const c = document.createElement("canvas"); c.width = 1024; c.height = 600; const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(12, 7), new THREE.MeshBasicMaterial({ map: t })); m.position.set(x, 14, -49.4); scene.add(m);
    BOX(12.6, 7.6, .3, M.steel, x, 14, -49.7, scene); panels[key] = { c, t };
  }
  floorGroup = new THREE.Group(); scene.add(floorGroup);
  new ResizeObserver(resize).observe(wrap); resize();
  renderer.setAnimationLoop(tick);
  addEventListener("keydown", e => { if (e.key === "Escape" && document.querySelector("#tab-factory.on")) goHome(); });
}
function resize() {
  if (!renderer) return;
  const w = wrap.clientWidth, h = wrap.clientHeight || 520;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
}
// the charging wall: one dock per robot, a battery bar that fills while it rests
function dockAt(i) {
  while (docks.length <= i) {
    const k = docks.length, z = DOCK_Z0 + k * DOCK_GAP, g = new THREE.Group(); g.position.set(WALL_X, 0, z); crewGroup.add(g);
    BOX(.25, 4.2, 1.9, M.dockPlate, -.55, 2.1, 0, g);                              // back plate
    BOX(.06, 3.8, .06, M.charge, -.41, 2.1, -.9, g); BOX(.06, 3.8, .06, M.charge, -.41, 2.1, .9, g);   // thin edge lights
    for (const y of [1.2, 2.0]) BOX(.5, .1, .1, M.steel, -.2, y, -.6, g), BOX(.5, .1, .1, M.steel, -.2, y, .6, g);  // clamp arms
    BOX(1.5, .06, 1.7, M.steel, .35, .03, 0, g);                                    // floor pad
    BOX(.12, 1.56, .34, M.dark, -.38, 3.6, 0, g);                                    // battery window
    const bar = BOX(.06, 1.36, .24, new THREE.MeshBasicMaterial({ color: 0x38e08c }), -.3, 2.92, 0, g);
    bar.geometry.translate(0, .68, 0); bar.position.y = 2.92;
    g.userData = { bar, level: .6 + Math.random() * .4 };
    docks.push(g);
  }
  return docks[i];
}
function chargeSign() {
  const p = new THREE.Mesh(new THREE.PlaneGeometry(7, 1.75), new THREE.MeshBasicMaterial({ map: plate("CHARGING WALL", "robots rest here between jobs", "#38e08c") }));
  p.position.set(WALL_X + .1, 5.6, DOCK_Z0 + 4); p.rotation.y = Math.PI / 2; crewGroup.add(p);
}
function syncCrew() {
  if (!robotReady()) return;
  if (!crewGroup) {
    crewGroup = new THREE.Group(); scene.add(crewGroup); chargeSign();
    setRobotEnv(new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .04).texture, 1.1);
  }
  const keys = new Set(seats.map(s => s.key));
  for (const [k, c] of crew) if (!keys.has(k)) { crewGroup.remove(c.g); crew.delete(k); }
  seats.forEach((s, i) => {
    let c = crew.get(s.key);
    if (!c) {
      const g = makeXtech(XR, s.col); crewGroup.add(g);
      c = { g, dock: i, at: s.busy ? "desk" : "dock", path: [], phase: Math.random() * 6 };
      crew.set(s.key, c);
      if (s.busy) placeSeated(c, s); else placeDocked(c);
    }
    c.seat = s; c.dock = i; dockAt(i);
    if (s.busy && (c.at === "dock" || c.at === "toDock")) walkTo(c, "desk");
    if (!s.busy && (c.at === "desk" || c.at === "toDesk")) walkTo(c, "dock");
  });
}
const dockSpot = i => new THREE.Vector3(WALL_X + 1.1, 0, DOCK_Z0 + i * DOCK_GAP);
function placeDocked(c) { c.g.position.copy(dockSpot(c.dock)); c.g.rotation.y = Math.PI / 2; c.at = "dock"; c.path = []; }
function placeSeated(c, s) { c.g.position.set(s.x, 1.025 - SEAT * XR, s.z); c.g.rotation.y = 0; c.at = "desk"; c.path = []; }
// routes keep to the aisles: out of the booth, along the gap between rows, down the wall lane
function walkTo(c, where) {
  const s = c.seat, d = dockSpot(c.dock);
  const start = c.g.position.clone(); start.y = 0;
  const pts = where === "desk"
    ? [[LANE_X, start.z], [LANE_X, s.aisleZ], [s.aisleX, s.aisleZ], [s.aisleX, s.z], [s.x, s.z]]
    : [[s.aisleX, start.z], [s.aisleX, s.aisleZ], [LANE_X, s.aisleZ], [LANE_X, d.z], [d.x, d.z]];
  if (c.at === "desk") c.g.position.y = 0;
  c.path = pts.map(([x, z]) => new THREE.Vector3(x, 0, z)); c.at = where === "desk" ? "toDesk" : "toDock";
}
function moveCrew(t, dt) {
  for (const c of crew.values()) {
    let mode = "idle";
    if (c.path.length) {
      const p = c.path[0], v = p.clone().sub(c.g.position); v.y = 0; const d = v.length();
      if (d < .08) c.path.shift();
      else { c.g.position.addScaledVector(v.normalize(), Math.min(d, 4.2 * dt)); c.g.rotation.y = Math.atan2(v.x, v.z); }
      mode = "walk";
      if (!c.path.length) { if (c.at === "toDesk") placeSeated(c, c.seat); else placeDocked(c); }
    } else if (c.at === "desk") mode = "sittype";
    const dk = docks[c.dock];
    if (dk) {
      dk.userData.level = Math.max(.08, Math.min(1, dk.userData.level + dt * (c.at === "dock" ? 1 / 90 : c.at === "desk" ? -1 / 600 : 0)));
      dk.userData.bar.scale.y = dk.userData.level;
      dk.userData.bar.material.color.setHex(dk.userData.level < .3 ? 0xffb547 : 0x38e08c);
    }
    animateRobot(c.g, t + c.phase, mode, mode === "walk" ? 1.3 : 1);
  }
}

function build() {
  if (!renderer || !B) return;
  floorGroup.traverse(o => { if (o.material?.map) o.material.map.dispose(); o.geometry?.dispose?.(); });
  floorGroup.clear(); belts = []; workers = []; parcels = []; booths = []; seats = [];
  tips.innerHTML = ""; tipEls = [];
  B.rows.forEach((r, ri) => {
    const z = Z0 + ri * ROWGAP, n = r.stations.length, col = new THREE.Color(r.color);
    conveyor(r, ri, z, n);
    r.stations.forEach((s, si) => booth(r, s, si, X0 + si * GAP, z, col, r.cards));
    const per = {};
    r.cards.forEach(c => {
      const k = c.state === "done" ? n : Math.min(c.station, n - 1); per[k] = (per[k] || 0) + 1;
      const color = { working: 0x4fc3ff, stuck: 0xff4d6d, needs_you: 0xffb547, done: 0x38e08c, queued: 0x8a93a3 }[c.state] || 0xc79a62;
      const box = new THREE.Mesh(new RoundedBoxGeometry(1.1, .8, 1.1, 3, .06), new THREE.MeshStandardMaterial({ color, roughness: .6, emissive: c.state === "working" ? 0x0b3a55 : 0 }));
      box.position.set(X0 + k * GAP + (per[k] - 1) * 1.3 - .6, 1.65, z);
      box.userData = { id: c.id, pulse: c.state === "working" }; floorGroup.add(box); parcels.push(box);
      if (c.state === "working" || c.id === sel) {
        const el = document.createElement("div"); el.className = "ftip s-" + c.state;
        const el_ = c.started ? Math.max(0, Date.now() / 1000 - c.started) : 0;
        const prog = c.state === "working" && c.usual_seconds ? Math.min(1, el_ / c.usual_seconds) : null;
        const ready = c.state === "working" && c.usual_seconds ? `Ready ~${clock(c.started + c.usual_seconds)} <small>(estimate from ${c.usual_from} past)</small>` : c.state === "working" ? "Working on it" : c.state === "needs_you" ? "Your turn" : "Stuck: open it";
        el.innerHTML = `<div class="ft-a">● ${esc(c.station_label)}: ${esc(c.title)}</div><div class="ft-b">${ready}</div>
          ${c.started ? `<div class="small">started ${clock(c.started)}</div>` : ""}${prog != null ? `<div class="ft-bar"><i style="width:${Math.round(prog * 100)}%"></i></div>` : ""}
          <div class="small">${esc(r.name)} crew</div>`;
        el.onclick = () => { showDetail(c.id); renderBoard(); };
        tips.appendChild(el); tipEls.push({ el, obj: box });
      }
    });
  });
  drawBoard(); syncCrew();
}
function goTo(x, z) {
  fly = { t: 0, fromP: camera.position.clone(), fromL: controls.target.clone(),
    toP: new THREE.Vector3(x + 1.2, 3.4, z + 4.2), toL: new THREE.Vector3(x + .2, 2.0, z - 3.6) };
  $("factoryHome").hidden = false;
}
function goHome() { fly = { t: 0, fromP: camera.position.clone(), fromL: controls.target.clone(), toP: HOME.pos.clone(), toL: HOME.look.clone() }; $("factoryHome").hidden = true; }
const v3 = new THREE.Vector3();
function tick() {
  if (!document.querySelector("#tab-factory.on")) { clock3.getDelta(); return; }
  const dt = Math.min(clock3.getDelta(), .1), t = clock3.elapsedTime;
  if (fly) {
    fly.t = Math.min(1, fly.t + dt * 1.1); const e = fly.t < .5 ? 2 * fly.t * fly.t : 1 - (-2 * fly.t + 2) ** 2 / 2;
    camera.position.lerpVectors(fly.fromP, fly.toP, e); controls.target.lerpVectors(fly.fromL, fly.toL, e);
    if (fly.t >= 1) fly = null;
  }
  belts.forEach(b => { if (b.working) b.rollers.forEach(r => { r.rotation.y += dt * 4; }); });
  workers.forEach(w => {
    const { head, eyes, arms } = w.bot.userData;
    head.rotation.y = w.busy ? Math.sin(t * 1.3 + w.seed) * .3 : Math.sin(t * .3 + w.seed) * .1;
    head.rotation.x = w.busy ? .25 + Math.sin(t * 2 + w.seed) * .05 : .05;
    eyes.scale.y = Math.sin(t * 1.7 + w.seed * 3) > .985 ? .1 : 1;
    arms.forEach((a, i) => { a.el.rotation.x = w.busy ? -.6 + Math.sin(t * 9 + i * 2 + w.seed) * .18 : -.4; });
  });
  moveCrew(t, dt);
  parcels.forEach(o => { if (o.userData.pulse) o.position.y = 1.65 + Math.abs(Math.sin(t * 2.5)) * .12; });
  controls.update(); renderer.render(scene, camera);
  const W = wrap.clientWidth, H = wrap.clientHeight;
  tipEls.forEach(({ el, obj }) => {
    v3.copy(obj.position); v3.y += 1.3; v3.project(camera);
    const vis = v3.z < 1 && Math.abs(v3.x) < 1.1 && Math.abs(v3.y) < 1.1;
    el.style.display = vis ? "" : "none";
    if (vis) el.style.transform = `translate(${(v3.x * .5 + .5) * W}px, ${(-v3.y * .5 + .5) * H}px) translate(-50%, -100%)`;
  });
}
canvas.addEventListener("click", e => {
  if (!renderer) return;
  const r = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
  const p = ray.intersectObjects(parcels).at(0);
  if (p) { showDetail(p.object.userData.id); renderBoard(); }
  const b = ray.intersectObjects(booths).at(0);
  if (b && !p) goTo(b.object.userData.booth.x, b.object.userData.booth.z);
  else if (p) goTo(p.object.position.x, p.object.position.z);
});
$("factoryHome").addEventListener("click", goHome);

// --- loading, live updates and forms --------------------------------------------------------
let loading = false, again = false;
async function load() {
  if (loading) { again = true; return; }
  loading = true;
  try {
    B = await api("/api/factory"); ROWS = B.rows;
    renderBoard(); build();
  } catch (e) { $("fMsg").textContent = "Can't load the factory: " + e.message; }
  loading = false;
  if (again) { again = false; load(); }
}
async function loadJarvis() {
  const list = await api("/api/factory/jarvis").catch(() => []);
  $("fJarvis").innerHTML = list.length ? list.map(p => `<div class="fj"><b>${esc(p.title)}</b> <small>→ ${esc(p.row)}</small>
    ${p.on_floor ? `<small>on the floor</small>` : `<button data-j="${esc(p.id)}" data-row="${esc(p.row)}">Put on the floor</button>`}</div>`).join("")
    : `<p class="small">No JARVIS projects yet (ask JARVIS to plan one).</p>`;
}
function start() {
  $("fRow").innerHTML = (ROWS.length ? ROWS : []).map(r => `<option value="${r.key}">${esc(r.name)}</option>`).join("");
}
$("fBoard").addEventListener("click", e => {
  const card = e.target.closest(".fcard"); if (!card) return;
  const b = e.target.closest("button[data-a]");
  if (b) act(card.dataset.id, b.dataset.a); else { showDetail(card.dataset.id); renderBoard(); }
});
$("fAdd").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    await api("/api/factory/cards", { row: $("fRow").value, title: $("fTitle").value, brief: $("fBrief").value, auto: $("fAuto").checked });
    $("fTitle").value = $("fBrief").value = ""; $("fMsg").textContent = "";
  } catch (err) { $("fMsg").textContent = err.message; }
  load();
});
$("fJarvis").addEventListener("click", async e => {
  const b = e.target.closest("button[data-j]"); if (!b) return;
  try { await api("/api/factory/jarvis", { id: b.dataset.j, row: b.dataset.row }); } catch (err) { $("fMsg").textContent = err.message; }
  load(); loadJarvis();
});
let es = null;
function live() {
  if (es) return;
  es = new EventSource("/api/agents/stream");
  let t = null;
  es.onmessage = m => {
    const k = JSON.parse(m.data).kind || "";
    if (k.startsWith("factory.") || k === "agent.status" || k === "run.finished") { clearTimeout(t); t = setTimeout(load, 250); }
  };
}
function look(x, z, d = 14) {
  fly = { t: 0, fromP: camera.position.clone(), fromL: controls.target.clone(),
    toP: new THREE.Vector3(x + d * .9, d * .55, z + d * .35), toL: new THREE.Vector3(x, 2, z) };
  $("factoryHome").hidden = false;
}
$("factoryCharge").addEventListener("click", () => look(WALL_X + 1, DOCK_Z0 + Math.max(4, Math.min(docks.length, 16)) * DOCK_GAP / 2, 16));
window.Factory = {
  booth: (row, i) => { const ri = B.rows.findIndex(r => r.key === row); if (ri >= 0) goTo(X0 + i * GAP, Z0 + ri * ROWGAP); },   // console check: walk up to a booth
  look,
  // for checking by hand in the console: send one robot to its desk or back to its charger
  walk(key, where) {
    const c = crew.get(key); if (c && where) walkTo(c, where === "desk" ? "desk" : "dock");
    return Object.fromEntries([...crew].map(([k, v]) => [k, [+v.g.position.x.toFixed(1), +v.g.position.y.toFixed(2), +v.g.position.z.toFixed(1), v.at]]));
  },
  async open() {
    await loadRobot().catch(() => null);   // the XTECH robot (simple desk robots if it can't load)
    init3d(); resize();
    if (!ROWS.length) { ROWS = await api("/api/factory/rows"); }
    start(); await load(); loadJarvis(); live();
  },
};
setInterval(() => { if (document.querySelector("#tab-factory.on")) load(); }, 15000);
