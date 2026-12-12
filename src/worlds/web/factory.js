// The project factory: one conveyor per production row, stations along it, the row's robots at
// their desks, and project cards riding the belt. Everything comes from /api/factory: a card
// moves only when its crew's run passed review or when you move it; belts roll only while a
// row's agents are really working.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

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
  if (c.station > 0 && c.state !== "working") btn.push(`<button data-a="back">◀ Back</button>`);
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

// --- 3D floor ------------------------------------------------------------------------------
const wrap = $("factoryWrap"), canvas = $("factory3d");
let renderer = null, scene, camera, controls, floorGroup, belts = [], workers = [], clockT = new THREE.Clock();

function label(text, color = "#fff", w = 256, h = 64, size = 26) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d"); g.font = `600 ${size}px Segoe UI, sans-serif`; g.fillStyle = color;
  g.textAlign = "center"; g.textBaseline = "middle";
  const words = String(text); g.fillText(words.length > 22 ? words.slice(0, 21) + "…" : words, w / 2, h / 2);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false }));
  s.scale.set(w / 44, h / 44, 1); return s;
}
function robot(color) {
  const g = new THREE.Group();
  const metal = new THREE.MeshStandardMaterial({ color: 0xdfe6ee, metalness: .6, roughness: .3 });
  const body = new THREE.Mesh(new RoundedBoxGeometry(.9, 1.1, .6, 4, .2), metal); body.position.y = .9; g.add(body);
  const head = new THREE.Mesh(new RoundedBoxGeometry(.8, .6, .6, 4, .2), metal); head.position.y = 1.85; g.add(head);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(.6, .35), new THREE.MeshBasicMaterial({ color: 0x0a1a22 }));
  face.position.set(0, 1.85, .31); g.add(face);
  const eyes = new THREE.Mesh(new THREE.PlaneGeometry(.4, .08), new THREE.MeshBasicMaterial({ color }));
  eyes.position.set(0, 1.88, .315); g.add(eyes);
  const desk = new THREE.Mesh(new THREE.BoxGeometry(1.6, .1, .9), new THREE.MeshStandardMaterial({ color: 0x2a2f38 }));
  desk.position.set(0, .8, .8); g.add(desk);
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(1.1, .65), new THREE.MeshBasicMaterial({ color: 0x111111 }));
  screen.position.set(0, 1.35, 1.05); screen.rotation.y = Math.PI; g.add(screen);
  g.userData = { head, eyes, screen }; return g;
}
function init3d() {
  if (renderer) return;
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  scene = new THREE.Scene(); scene.background = new THREE.Color(0x0b0d12); scene.fog = new THREE.Fog(0x0b0d12, 40, 90);
  camera = new THREE.PerspectiveCamera(45, 2, .1, 200); camera.position.set(-9, 13, 33);
  controls = new OrbitControls(camera, canvas); controls.target.set(11, 0, 11); controls.enableDamping = true; controls.maxPolarAngle = 1.4;
  scene.add(new THREE.HemisphereLight(0xcfe3ff, 0x20242c, 1.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(10, 30, 20); scene.add(sun);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(120, 80), new THREE.MeshStandardMaterial({ color: 0x15181f, roughness: .9 }));
  floor.rotation.x = -Math.PI / 2; floor.position.set(12, 0, 10); scene.add(floor);
  scene.add(new THREE.GridHelper(120, 60, 0x222833, 0x1a1e26).translateX(12).translateZ(10));
  floorGroup = new THREE.Group(); scene.add(floorGroup);
  new ResizeObserver(resize).observe(wrap); resize();
  renderer.setAnimationLoop(tick);
}
function resize() {
  if (!renderer) return;
  const w = wrap.clientWidth, h = wrap.clientHeight || 420;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
}
const GAP = 4.2, ROWGAP = 5;
function build() {
  if (!renderer || !B) return;
  floorGroup.clear(); belts = []; workers = [];
  B.rows.forEach((r, ri) => {
    const z = ri * ROWGAP, n = r.stations.length, col = new THREE.Color(r.color);
    const len = (n - 1) * GAP + 3, working = r.working.length > 0;
    const belt = new THREE.Mesh(new THREE.BoxGeometry(len, .25, 1.4), new THREE.MeshStandardMaterial({ color: 0x30343c, roughness: .6 }));
    belt.position.set((n - 1) * GAP / 2, .5, z); floorGroup.add(belt);
    const stripes = [];
    for (let i = 0; i < len; i += .8) {
      const s = new THREE.Mesh(new THREE.BoxGeometry(.08, .02, 1.35), new THREE.MeshBasicMaterial({ color: 0x4a505a }));
      s.position.set(i - 1.5, .64, z); floorGroup.add(s); stripes.push(s);
    }
    belts.push({ stripes, working, start: -1.5, len });
    const rl = label(r.name, r.color, 320, 64, 30); rl.position.set(-5.2, 1.2, z); floorGroup.add(rl);
    r.stations.forEach((s, si) => {
      const x = si * GAP;
      const gate = new THREE.Mesh(new THREE.TorusGeometry(1.1, .07, 8, 24, Math.PI),
        new THREE.MeshStandardMaterial({ color: s.who === "you" ? 0xffb547 : col, emissive: s.who === "you" ? 0x553300 : col.clone().multiplyScalar(.35) }));
      gate.position.set(x, .6, z); floorGroup.add(gate);
      const sl = label(`${String(si + 1).padStart(2, "0")} ${s.label}`, s.who === "you" ? "#ffd38a" : "#e8eef5", 256, 48, 20);
      sl.position.set(x, 2.1, z); floorGroup.add(sl);
      if (s.who === "agents") {
        const bot = robot(col); bot.position.set(x, 0, z - 2.1); bot.scale.setScalar(.7); floorGroup.add(bot);
        const busy = r.cards.some(c => c.state === "working" && c.station === si);
        workers.push({ bot, busy, seed: si + ri * 7 });
      } else {
        const you = label("YOU", "#ffb547", 128, 48, 26); you.position.set(x, 1.1, z - 1.8); floorGroup.add(you);
      }
    });
    const per = {};
    r.cards.forEach(c => {
      const k = Math.min(c.station, n - 1) + (c.state === "done" ? 1 : 0); per[k] = (per[k] || 0) + 1;
      const box = new THREE.Mesh(new RoundedBoxGeometry(.9, .5, .9, 3, .08), new THREE.MeshStandardMaterial({
        color: { working: 0x4fc3ff, stuck: 0xff4d6d, needs_you: 0xffb547, done: 0x38e08c, queued: 0x8a93a3 }[c.state] || 0xdfe6ee,
        emissive: c.state === "working" ? 0x0b3a55 : 0x000000 }));
      box.position.set(c.state === "done" ? (n - 1) * GAP + 2 : c.station * GAP, .9 + (per[k] - 1) * .55, z);
      box.userData = { id: c.id, pulse: c.state === "working" }; floorGroup.add(box);
      if (per[k] === 1) { const t = label(c.title, "#ffffff", 256, 40, 18); t.position.set(box.position.x, 1.6, z + .9); floorGroup.add(t); }
    });
  });
}
function tick() {
  const dt = clockT.getDelta(), t = clockT.elapsedTime;
  belts.forEach(b => { if (b.working) b.stripes.forEach(s => { s.position.x += dt * .8; if (s.position.x > b.start + b.len) s.position.x -= b.len; }); });
  workers.forEach(w => {
    const { head, eyes, screen } = w.bot.userData;
    head.rotation.y = w.busy ? Math.sin(t * 3 + w.seed) * .25 : Math.sin(t * .4 + w.seed) * .08;
    eyes.scale.y = (Math.sin(t * 2 + w.seed * 3) > .97) ? .1 : 1;
    screen.material.color.setHex(w.busy ? ((Math.floor(t * 4 + w.seed) % 2) ? 0x1d6fa5 : 0x2a8fd0) : 0x111111);
  });
  floorGroup?.children.forEach(o => { if (o.userData?.pulse) o.position.y = .9 + Math.abs(Math.sin(t * 3)) * .15; });
  controls.update(); renderer.render(scene, camera);
}
canvas.addEventListener("click", e => {
  if (!renderer) return;
  const r = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
  const hit = ray.intersectObjects(floorGroup.children.filter(o => o.userData?.id)).at(0);
  if (hit) { showDetail(hit.object.userData.id); renderBoard(); }
});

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
window.Factory = {
  async open() {
    init3d(); resize();
    if (!ROWS.length) { ROWS = await api("/api/factory/rows"); }
    start(); await load(); loadJarvis(); live();
  },
};
setInterval(() => { if (document.querySelector("#tab-factory.on")) load(); }, 15000);
