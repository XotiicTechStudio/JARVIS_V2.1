// Agent World: a little planet after dark. Every building is a kind of work, and the robots in it
// are your real agents (from /api/agents). A robot glows and walks to its door only while it is
// really thinking or working; signs count who is really there. Click anything: buildings open their
// panel, robots open the agent, the fountain is the job board, and the Builders building is the
// project warehouse (the factory), kept as it was and entered from here.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { asleep as bedAsleep, bindBedtime, bedtimeHtml, override as bedOverride } from "/static/sleep.js";
import { animateRobot, LIE, loadRobot, makeRobot as makeXtech, robotReady, setRobotEnv } from "/static/robot.js";
import { mindHtml } from "/static/mind.js";

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
async function api(path, body, method) {
  const o = body === undefined && !method ? {} : { method: method || "POST", headers: { "X-Worlds": "1", "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) };
  const r = await fetch(path, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const BUSY = new Set(["thinking", "working", "planning", "reviewing", "executing"]);

// --- the places -----------------------------------------------------------------------------
const PLACES = {
  brain:   { name: "THE BRAIN", x: 0, z: -30, color: "#c9a4ff", deps: ["command_room", "agent_management"],
             about: "Managers think here: they split a job into tasks and hand them out. Every orb on the lamp posts is one agent; it pulses while that agent is thinking." },
  idea:    { name: "IDEA LAB", x: 30, z: -10, color: "#ffd36b", deps: ["planning", "research"],
             about: "Planners and researchers: plans, steps, looking things up." },
  studio:  { name: "FILM STUDIO", x: -30, z: -8, color: "#ff7fd0", deps: ["media"],
             about: "Media agents: scripts, captions, shot lists for your videos." },
  exam:    { name: "EXAM HALL", x: -28, z: 22, color: "#7fe3ff", deps: ["qa"],
             about: "Reviewers check every result against the real files. A job only passes when the review starts with PASS." },
  post:    { name: "POST OFFICE", x: 30, z: 22, color: "#9fffc8", deps: ["storage"],
             about: "Finished reports go out from here. A letter flies off the dish each time a job really finishes." },
  data:    { name: "DATA TOWER", x: 40, z: -40, color: "#8fb3ff", deps: ["data"],
             about: "Analysts: numbers, tables, checking sums." },
  builders:{ name: "BUILDERS", x: 0, z: -62, color: "#ffa21f", deps: ["development", "automation", "workstations"],
             about: "Writers and makers, and the project warehouse: conveyors for video, coding, Roblox, 3D, music and more. Go inside to see the floor." },
};
const DEP_PLACE = {};
for (const [k, p] of Object.entries(PLACES)) p.deps.forEach(d => { DEP_PLACE[d] = k; });

let AG = [], RUNS = [], FACTORY_ROWS = [], TEMPLATES = {}, sel = { kind: "", id: "" };
const feed = [];          // the brain's live feed: real events only
const wrap = $("planetWrap"), canvas = $("planet3d"), tips = $("planetTips");
let renderer, scene, camera, controls, sun, hemi, fly = null, night = true;
const clock3 = new THREE.Clock();
const HOME = { pos: new THREE.Vector3(14, 50, 78), look: new THREE.Vector3(0, 2, -16) };
const pick = [];          // meshes you can click
const robots = new Map(); // agent id -> robot
const signs = {};         // place key -> {sprite, draw}
const orbs = [];          // brain lamp orbs
let dish, train = [], letters = [], fountainJet, beams = {};
let composer, bloom;
const life = { cars: [], drones: [], smoke: [], links: {} };   // things that move all the time

function rngOf(seed) { let s = (seed >>> 0) || 1; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296); }
function tex(w, h, draw) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: .75, metalness: .1, ...o });
const M = {};
function windowsTex(seed, cols, rows, tint) {
  return tex(256, 256, (g, w, h) => {
    g.fillStyle = "#15161d"; g.fillRect(0, 0, w, h); const r = rngOf(seed);
    const cw = w / cols, rh = h / rows;
    for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
      const lit = r() < .62;
      g.fillStyle = lit ? (tint ? tint[Math.floor(r() * tint.length)] : `rgba(255,${200 + r() * 40 | 0},${130 + r() * 60 | 0},${.75 + r() * .25})`) : "#20222b";
      g.fillRect(x * cw + cw * .14, y * rh + rh * .18, cw * .72, rh * .62);
    }
  });
}
function mats() {
  M.ground = std(0x272938, { roughness: .95 });
  M.road = std(0x1c1d24, { roughness: .9 });
  M.paving = std(0x434456, { roughness: .9 });
  M.stone = std(0x585a6c, { roughness: .85 });
  M.glow = new THREE.MeshBasicMaterial({ color: 0xffd98a });
  M.wall = std(0x2c2e3c);
  M.dark = std(0x121318);
  M.roof = std(0x34363f, { roughness: .6 });
  M.steel = std(0x5a5f6b, { metalness: .6, roughness: .4 });
  M.gold = std(0xf2b632, { metalness: .8, roughness: .25, emissive: 0x4a2a00 });
  M.green = std(0x2c5236, { roughness: .8 });
  M.trunk = std(0x3b2b22);
  M.cliff = std(0x3a3340, { roughness: 1 });
  M.white = std(0xe9ebf0, { roughness: .4 });
  M.visor = std(0x0b0d12, { roughness: .15, metalness: .6 });
  M.lamp = new THREE.MeshBasicMaterial({ color: 0xffe2a8 });
  M.dash = new THREE.MeshBasicMaterial({ color: 0xd8c27a });
}
const BOX = (w, h, d, m, x, y, z, parent) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); parent.add(o); return o; };
const CYL = (rt, rb, h, m, x, y, z, parent, seg = 24) => { const o = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), m); o.position.set(x, y, z); parent.add(o); return o; };
function litBox(w, h, d, seed, x, y, z, parent, cols, rows, tint) {
  const side = new THREE.MeshStandardMaterial({ color: 0xffffff, map: windowsTex(seed, cols, rows, tint), emissive: 0xffffff,
    emissiveMap: windowsTex(seed, cols, rows, tint), emissiveIntensity: .9, roughness: .8 });
  const mats6 = [side, side, M.roof, M.dark, side, side];
  const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mats6); o.position.set(x, y, z); parent.add(o); return o;
}

function litCyl(r, h, seed, cols, rows, x, y, z, parent) {
  const t = windowsTex(seed, cols, rows); t.wrapS = THREE.RepeatWrapping;
  const side = new THREE.MeshStandardMaterial({ color: 0xffffff, map: t, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: .9, roughness: .8 });
  const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 40, 1, true), side); o.position.set(x, y, z); parent.add(o);
  CYL(r - .05, r - .05, h, M.dark, x, y, z, parent, 40); return o;
}
function softTex(inner = "rgba(255,255,255,1)") {
  return tex(128, 128, (g, w) => { const gr = g.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
    gr.addColorStop(0, inner); gr.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = gr; g.fillRect(0, 0, w, w); });
}
// --- the world ---------------------------------------------------------------------------------
function sky() {
  const grad = (top, mid, low) => tex(8, 256, (g, w, h) => { const gr = g.createLinearGradient(0, 0, 0, h);
    gr.addColorStop(0, top); gr.addColorStop(.42, mid); gr.addColorStop(.52, low); gr.addColorStop(1, low); g.fillStyle = gr; g.fillRect(0, 0, w, h); });
  M.skyNight = grad("#0b0d2a", "#3a2f6e", "#4a3a78"); M.skyDay = grad("#3f86de", "#a9cdf3", "#d8e8f8");
  M.sky = new THREE.MeshBasicMaterial({ map: M.skyNight, side: THREE.BackSide, fog: false, depthWrite: false });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), M.sky); dome.renderOrder = -1; scene.add(dome);
  M.puff = new THREE.SpriteMaterial({ map: softTex("rgba(255,255,255,.55)"), color: 0x6a5a9e, transparent: true, depthWrite: false, fog: false });
  const rc = rngOf(31);
  for (let i = 0; i < 22; i++) { const a = rc() * Math.PI * 2, R = 380 + rc() * 120, sp = new THREE.Sprite(M.puff);
    sp.position.set(Math.cos(a) * R, 40 + rc() * 70, Math.sin(a) * R); sp.scale.set(160 + rc() * 160, 30 + rc() * 30, 1); scene.add(sp); }
  const stars = new THREE.BufferGeometry(); const n = 900, pos = new Float32Array(n * 3), r = rngOf(4);
  for (let i = 0; i < n; i++) {
    const th = r() * Math.PI * 2, ph = r() * Math.PI * .45, R = 380;
    pos.set([R * Math.cos(th) * Math.sin(ph + .1), R * Math.cos(ph) * .9 + 20, R * Math.sin(th) * Math.sin(ph + .1)], i * 3);
  }
  stars.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  M.stars = new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: .8 });
  scene.add(new THREE.Points(stars, M.stars));
  const bands = tex(512, 256, (g, w, h) => {
    const r2 = rngOf(12);
    for (let y = 0; y < h; y += 4) { const k = Math.sin(y * .05) * .5 + .5; g.fillStyle = `rgb(${190 + k * 50 | 0},${130 + k * 60 + r2() * 20 | 0},${100 + k * 40 | 0})`; g.fillRect(0, y, w, 4); }
    for (let i = 0; i < 30; i++) { g.fillStyle = `rgba(120,60,40,${r2() * .3})`; g.beginPath(); g.ellipse(r2() * w, r2() * h, 30 + r2() * 60, 4 + r2() * 8, 0, 0, 7); g.fill(); }
  });
  const planet = new THREE.Mesh(new THREE.SphereGeometry(70, 48, 32), new THREE.MeshBasicMaterial({ map: bands }));
  planet.position.set(-60, 150, -300); planet.rotation.z = .35; scene.add(planet);
  M.planet = planet.material;
  // the cloud sea under the island
  const clouds = tex(512, 512, (g, w, h) => {
    g.fillStyle = "#cfc6ee"; g.fillRect(0, 0, w, h); const r3 = rngOf(21);
    for (let i = 0; i < 260; i++) { const x = r3() * w, y = r3() * h, rad = 10 + r3() * 50;
      const gr = g.createRadialGradient(x, y, 0, x, y, rad); gr.addColorStop(0, `rgba(255,255,255,${.25 + r3() * .4})`); gr.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2); }
  });
  clouds.wrapS = clouds.wrapT = THREE.RepeatWrapping; clouds.repeat.set(6, 6);
  M.clouds = new THREE.MeshBasicMaterial({ map: clouds, fog: true });
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(1400, 1400), M.clouds); sea.rotation.x = -Math.PI / 2; sea.position.y = -14; scene.add(sea);
}
function island() {
  const g = new THREE.Group();
  const top = CYL(72, 72, 2, M.ground, 0, -1, 0, g, 64);
  top.receiveShadow = true;
  CYL(72, 40, 22, M.cliff, 0, -13, 0, g, 64);
  CYL(40, 6, 20, M.cliff, 0, -34, 0, g, 32);
  // ring road around the plaza and the avenues
  const ring = new THREE.Mesh(new THREE.RingGeometry(13, 17, 64), M.road); ring.rotation.x = -Math.PI / 2; ring.position.y = .02; g.add(ring);
  const dashes = new THREE.Mesh(new THREE.RingGeometry(14.9, 15.1, 64, 1, 0, Math.PI * 2), M.dash); dashes.rotation.x = -Math.PI / 2; dashes.position.y = .04; g.add(dashes);
  const plaza = new THREE.Mesh(new THREE.CircleGeometry(13, 48), M.paving); plaza.rotation.x = -Math.PI / 2; plaza.position.y = .03; g.add(plaza);
  BOX(5, .04, 130, M.road, 0, .02, -4, g); BOX(120, .04, 5, M.road, 0, .02, 4, g);
  for (let i = -52; i < 60; i += 6) { BOX(.3, .05, 2, M.dash, 0, .05, i, g); BOX(2, .05, .3, M.dash, i, .05, 4, g); }
  scene.add(g);
}
function lamp(x, z, parent) {
  CYL(.12, .16, 4, M.dark, x, 2, z, parent, 8);
  const b = new THREE.Mesh(new THREE.SphereGeometry(.32, 12, 8), M.lamp); b.position.set(x, 4.1, z); parent.add(b);
}
function tree(x, z, parent, s = 1) {
  BOX(1.6 * s, .8, 1.6 * s, M.wall, x, .4, z, parent);
  CYL(.15, .2, 1.4 * s, M.trunk, x, 1.4, z, parent, 6);
  const c = new THREE.Mesh(new THREE.SphereGeometry(1.25 * s, 14, 10), M.green); c.position.set(x, 2.7 * s + .4, z); c.scale.y = 1.15; parent.add(c);
  const c2 = new THREE.Mesh(new THREE.SphereGeometry(.85 * s, 12, 8), M.green); c2.position.set(x + .5 * s, 2.1 * s + .4, z + .3 * s); parent.add(c2);
}
function plaza() {
  // the monument (the job board): stone drum, ribbed gold dome, white spire, a glowing star with a
  // halo; job goals and agents' newest thoughts orbit the star as idea cards (real ones only)
  const g = new THREE.Group(); g.userData.place = "fountain";
  CYL(6.2, 6.6, .5, M.paving, 0, .25, 0, g, 48);
  CYL(4.2, 4.4, 3.2, M.stone, 0, 2.1, 0, g, 16);
  const gold = std(0xf0b53a, { metalness: .55, roughness: .32, emissive: 0x5a3500, emissiveIntensity: .6 });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(4.5, 40, 16, 0, Math.PI * 2, 0, Math.PI / 2), gold); dome.position.y = 3.7; dome.scale.y = .78; g.add(dome);
  const ribM = std(0xa8741a, { metalness: .6, roughness: .4 });
  for (let i = 0; i < 12; i++) { const rib = new THREE.Mesh(new THREE.TorusGeometry(4.53, .08, 6, 40, Math.PI / 2), ribM); rib.rotation.y = i / 12 * Math.PI * 2; rib.position.y = 3.7; rib.scale.y = .78; g.add(rib); }
  const rim = new THREE.Mesh(new THREE.TorusGeometry(4.55, .16, 8, 64), new THREE.MeshBasicMaterial({ color: 0xffe6b0 })); rim.rotation.x = Math.PI / 2; rim.position.y = 3.75; g.add(rim);
  CYL(.38, .95, 15, M.white, 0, 13.6, 0, g, 20);
  CYL(1.5, .45, 1.2, M.white, 0, 21.7, 0, g, 20);
  const globe = new THREE.Group(); globe.position.y = 24.4; g.add(globe); g.userData.globe = globe;
  const core = new THREE.Mesh(new THREE.OctahedronGeometry(1.7, 0), new THREE.MeshStandardMaterial({ color: 0xffd77a, emissive: 0xffb93d, emissiveIntensity: .5, roughness: .3, metalness: .4 }));
  core.scale.set(1, 1.5, .6); globe.add(core); g.userData.core = core;
  const tilt = new THREE.Group(); tilt.rotation.x = Math.PI / 2 - .32; globe.add(tilt);
  const halo = new THREE.Mesh(new THREE.TorusGeometry(4.7, .13, 8, 120), new THREE.MeshBasicMaterial({ color: 0xe8c47a })); tilt.add(halo);
  const halo2 = new THREE.Mesh(new THREE.TorusGeometry(5.3, .04, 6, 120), new THREE.MeshBasicMaterial({ color: 0xffe9b0, transparent: true, opacity: .5 })); tilt.add(halo2);
  const glowSp = new THREE.Sprite(new THREE.SpriteMaterial({ map: softTex("rgba(255,214,140,.35)"), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  glowSp.scale.set(7, 7, 1); globe.add(glowSp);
  fountainJet = CYL(.04, .7, 30, new THREE.MeshBasicMaterial({ color: 0xffe2a8, transparent: true, opacity: .1, depthWrite: false, blending: THREE.AdditiveBlending }), 0, 16, 0, globe, 16);
  const sparks = new THREE.BufferGeometry(); const sp = new Float32Array(200 * 3);
  for (let i = 0; i < 200; i++) { const u = Math.random() * Math.PI * 2, v = Math.acos(2 * Math.random() - 1), r = 3 + Math.random() * 4; sp.set([r * Math.sin(v) * Math.cos(u), r * Math.cos(v), r * Math.sin(v) * Math.sin(u)], i * 3); }
  sparks.setAttribute("position", new THREE.BufferAttribute(sp, 3));
  const dots = new THREE.Points(sparks, new THREE.PointsMaterial({ color: 0xfff1c4, size: .16, transparent: true, opacity: .8 })); globe.add(dots); g.userData.dots = dots;
  g.userData.crown = core; g.userData.halo = halo;
  for (let i = 0; i < 10; i++) { const a = (i + .5) / 10 * Math.PI * 2; CYL(.16, .3, 2.2, M.white, Math.cos(a) * 7.6, 1.1, Math.sin(a) * 7.6, g, 10); }
  const trim = new THREE.Mesh(new THREE.RingGeometry(12.55, 12.85, 96), M.glow); trim.rotation.x = -Math.PI / 2; trim.position.y = .07; g.add(trim);
  for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2 + .3; tree(Math.cos(a) * 10.5, Math.sin(a) * 10.5, g, .9); }

  for (let i = 0; i < 12; i++) { const a = (i + .5) / 12 * Math.PI * 2; lamp(Math.cos(a) * 18, Math.sin(a) * 18, g); }
  g.traverse(o => { if (o.isMesh) { o.userData.place = "fountain"; pick.push(o); } });
  scene.add(g); return g;
}
let fountain;
// idea cards orbiting the globe: the newest job goals and agents' thoughts (real events only)
const ideaCards = [];
function ideaCard(text, color) {
  const c = document.createElement("canvas"); c.width = 512; c.height = 128;
  const x = c.getContext("2d");
  x.fillStyle = "rgba(14,18,40,.88)"; x.beginPath(); x.roundRect(4, 4, 504, 120, 18); x.fill();
  x.strokeStyle = color; x.lineWidth = 4; x.stroke();
  x.fillStyle = color; x.font = "800 17px Segoe UI, sans-serif"; x.fillText("IDEA", 16, 46);
  x.fillStyle = "#eef2ff"; x.font = "500 26px Segoe UI, sans-serif";
  const words = String(text).split(/\s+/); let line = "", y = 46, lines = 0;
  for (const w of words) { if (x.measureText(line + w).width > 420) { x.fillText(line, 64, y); y += 34; line = ""; if (++lines === 2) break; } line += w + " "; }
  if (lines < 2) x.fillText(line.trim(), 64, y); else x.fillText("…", 470, 112);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false })); sp.scale.set(7, 1.75, 1);
  return sp;
}
function setIdeas(list) {
  const key = list.map(i => i.text).join("|");
  if (fountain.userData.ideaKey === key) return;
  fountain.userData.ideaKey = key;
  ideaCards.splice(0).forEach(c => { c.sp.parent?.remove(c.sp); c.sp.material.map.dispose(); });
  list.slice(0, 8).forEach((it, i, arr) => {
    const sp = ideaCard(it.text, it.color); fountain.userData.globe.add(sp);
    ideaCards.push({ sp, a: i / arr.length * Math.PI * 2, r: 8.5 + (i % 2) * 1.6, y: ((i % 3) - 1) * 2.4 });
  });
}
function refreshIdeas() {
  const goals = RUNS.slice(0, 4).map(r => ({ text: (r.state === "running" ? "Working on: " : "") + r.goal, color: r.state === "running" ? "#9dffc4" : "#ffe29a" }));
  const thoughts = feed.filter(e => e.kind === "agent.tool" && e.thought).slice(-4).reverse()
    .map(e => ({ text: `${AG.find(a => a.id === e.agent)?.name || "agent"}: ${e.thought}`, color: "#9fd8ff" }));
  setIdeas([...goals, ...thoughts].length ? [...goals, ...thoughts] : [{ text: "Start a job at the fountain: its goal shows up here", color: "#ffe29a" }]);
}

// real-world detail so buildings don't look like plain boxes: a sidewalk with a curb, a lit
// entrance with an awning, rooftop AC units, a water tank and vents, benches and bins out front
function details(g, key) {
  const box = new THREE.Box3().setFromObject(g), size = box.getSize(new THREE.Vector3());
  const w = Math.min(size.x, 34), d = Math.min(size.z, 20), r = rngOf(key.length * 97);
  BOX(w + 4, .25, d + 4, M.paving, 0, .12, 0, g);                    // sidewalk
  BOX(w + 4.4, .3, .3, M.white, 0, .15, d / 2 + 2.1, g);             // curb
  if (!["builders", "exam", "idea"].includes(key)) {
    const door = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 2.6), new THREE.MeshBasicMaterial({ color: 0xffd9a0 }));
    door.position.set(0, 1.3, d / 2 + .06); g.add(door);
    const awning = BOX(3.6, .18, 1.6, new THREE.MeshStandardMaterial({ color: new THREE.Color(PLACES[key].color).multiplyScalar(.6), roughness: .6 }), 0, 2.9, d / 2 + .8, g);
    awning.rotation.x = .12;
  }
  // roof clutter on flat roofs
  const top = { studio: 8.5, post: 6.5, data: 30.6 }[key];
  if (top) {
    const rw = key === "data" ? 6 : Math.min(w, 11) - 3, rd = key === "data" ? 6 : Math.min(d, 9) - 3;
    for (let i = 0; i < 3; i++) BOX(1.4, .9, 1.1, M.steel, (r() - .5) * rw, top + .45, (r() - .5) * rd, g);
    const tank = CYL(.9, .9, 1.6, std(0x6b5a48, { roughness: .9 }), (r() - .5) * rw, top + 1.8, (r() - .5) * rd, g, 14);
    for (const sx of [-.6, .6]) CYL(.06, .06, 1, M.dark, tank.position.x + sx, top + .5, tank.position.z, g, 6);
    CYL(.25, .25, .6, M.steel, (r() - .5) * rw, top + .3, (r() - .5) * rd, g, 10);
  }
  for (const sx of [-1, 1]) {                                          // bench and bin out front
    BOX(2.2, .12, .6, std(0x6b4a33), sx * (w / 2 - 1), .55, d / 2 + 2.9, g);
    BOX(2.2, .5, .08, std(0x6b4a33), sx * (w / 2 - 1), .85, d / 2 + 3.2, g);
    CYL(.3, .26, .8, M.dark, sx * (w / 2 + .8), .4, d / 2 + 2.9, g, 10);
  }
}
function building(key, make) {
  const p = PLACES[key], g = new THREE.Group(); g.position.set(p.x, 0, p.z);
  const h = make(g, p);
  details(g, key);
  g.traverse(o => { if (o.isMesh) { o.userData.place = key; pick.push(o); } });
  // the sign: "NAME / N here · M busy" from real data
  const c = document.createElement("canvas"); c.width = 512; c.height = 150;
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, transparent: true }));
  sp.scale.set(10, 2.9, 1); sp.position.set(0, h + 3.2, 0); sp.renderOrder = 10; g.add(sp);
  signs[key] = { draw(here, busy) {
    const x = c.getContext("2d"); x.clearRect(0, 0, 512, 150);
    x.fillStyle = "rgba(58,34,22,.92)"; x.beginPath(); x.roundRect(36, 8, 440, 76, 8); x.fill();
    x.strokeStyle = "#e2b77a"; x.lineWidth = 3; x.stroke();
    x.fillStyle = "#f6e6c8"; x.font = "600 40px Georgia, serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(p.name, 256, 48);
    x.fillStyle = "rgba(20,20,26,.85)"; x.beginPath(); x.roundRect(146, 94, 220, 46, 8); x.fill();
    x.fillStyle = busy ? "#9dffc4" : "#e6e6ee"; x.font = "500 26px Segoe UI, sans-serif";
    x.fillText(`${here} here${busy ? ` · ${busy} busy` : ""}`, 256, 118);
    t.needsUpdate = true;
  } };
  signs[key].draw(0, 0);
  p.door = new THREE.Vector3(p.x, 0, p.z + (p.doorZ ?? 6));
  scene.add(g); return g;
}
function buildCity() {
  building("brain", (g, p) => {
    litCyl(9, 4, 31, 18, 2, 0, 2, 0, g);
    CYL(9.4, 9.4, .4, M.roof, 0, 4.2, 0, g, 40);
    litCyl(7.8, 3, 32, 16, 1, 0, 5.9, 0, g);
    CYL(8.1, 8.1, .35, M.roof, 0, 7.5, 0, g, 40);
    const dome = new THREE.Mesh(new THREE.SphereGeometry(7.2, 36, 16, 0, Math.PI * 2, 0, Math.PI / 2), std(0x9aa3c8, { roughness: .35, metalness: .3 })); dome.position.y = 7.6; g.add(dome);
    const ribs = new THREE.Mesh(new THREE.SphereGeometry(7.25, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x3b4260, wireframe: true }));
    ribs.position.y = 7.6; g.add(ribs);
    CYL(.6, .9, 1.6, M.dark, 0, 15.4, 0, g, 12);
    p.doorZ = 11;
    // one glowing orb per agent floats over the dome (coloured by agent; pulses while it thinks)
    for (let i = 0; i < 9; i++) {
      const a = i / 9 * Math.PI * 2, R = 5 + (i % 3) * 2.2;
      const orb = new THREE.Mesh(new THREE.SphereGeometry(1.15, 20, 14), new THREE.MeshBasicMaterial({ color: 0x666677, transparent: true, opacity: .55 }));
      orb.position.set(Math.cos(a) * R, 17 + (i % 3) * 1.6, Math.sin(a) * R * .7); g.add(orb); orbs.push(orb);
      orb.userData.base = orb.position.clone(); orb.userData.ph = i * 1.7;
      const core = new THREE.Mesh(new THREE.SphereGeometry(.35, 10, 8), M.lamp); orb.add(core);
    }
    return 21;
  });
  building("idea", (g, p) => {
    litBox(12, 7, 7, 41, 0, 3.5, -5, g, 6, 3);
    BOX(12.6, .5, 7.6, M.roof, 0, 7.25, -5, g);
    CYL(5, 5.4, .8, M.stone, 0, .4, 3, g, 40);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(4.9, .12, 8, 80), new THREE.MeshBasicMaterial({ color: 0xffe07a })); ring.rotation.x = Math.PI / 2; ring.position.set(0, .85, 3); g.add(ring); p.bulb = ring;
    const n = 1600, pos = new Float32Array(n * 3), col = new Float32Array(n * 3), r = rngOf(9), pal = [0x7fe8ff, 0xff8fd8, 0xffe07a, 0xffffff, 0xb79bff];
    for (let i = 0; i < n; i++) { const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1), R = 3.6 * Math.cbrt(r());
      pos.set([R * Math.sin(v) * Math.cos(u), R * Math.cos(v) * .8, R * Math.sin(v) * Math.sin(u)], i * 3); new THREE.Color(pal[i % 5]).toArray(col, i * 3); }
    const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.BufferAttribute(pos, 3)); geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const holo = new THREE.Points(geo, new THREE.PointsMaterial({ size: .13, vertexColors: true, transparent: true, opacity: .6, depthWrite: false, blending: THREE.AdditiveBlending }));
    holo.position.set(0, 5, 3); g.add(holo); p.holo = holo;
    const beam = CYL(3.8, 4.8, 4, new THREE.MeshBasicMaterial({ color: 0x7fe8ff, transparent: true, opacity: .07, depthWrite: false, blending: THREE.AdditiveBlending }), 0, 2.8, 3, g, 32);
    p.holoBeam = beam;
    p.doorZ = 10;
    return 11;
  });
  building("studio", (g, p) => {
    litBox(20, 8, 9, 51, 0, 4, 0, g, 8, 2, ["#f7a8e6", "#8fe7f0", "#ffe9a8", "#d6b3ff"]);
    BOX(21, .5, 10, M.roof, 0, 8.25, 0, g);
    const bb = new THREE.Mesh(new THREE.PlaneGeometry(10, 3), new THREE.MeshBasicMaterial({ color: 0xf2b3ec })); bb.position.set(0, 10.5, 2); g.add(bb); p.billboard = bb;
    p.screens = [];
    for (let i = 0; i < 6; i++) { const sc = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 2.4), new THREE.MeshBasicMaterial({ color: 0xff8fd8 }));
      sc.position.set(-8.5 + i * 3.4, 4.6, 4.56); g.add(sc); p.screens.push(sc); }
    BOX(10.4, 3.4, .3, M.dark, 0, 10.5, 1.8, g);
    for (let i = -8; i <= 8; i += 4) tree(i, 6.5, g, .8);
    lamp(-11, 6, g); lamp(11, 6, g);
    return 12;
  });
  building("exam", (g, p) => {
    CYL(10, 10.5, 1, M.paving, 0, .5, 0, g, 48);
    litCyl(8.5, 4, 61, 20, 2, 0, 3, 0, g); CYL(8.9, 8.9, .4, M.roof, 0, 5.2, 0, g, 48);
    litCyl(7.3, 3.4, 62, 18, 2, 0, 7.1, 0, g); CYL(7.7, 7.7, .4, M.roof, 0, 9, 0, g, 48);
    litCyl(6.1, 2.8, 63, 16, 1, 0, 10.6, 0, g); CYL(6.4, 6.4, .3, M.roof, 0, 12.1, 0, g, 48);
    const dome = new THREE.Mesh(new THREE.SphereGeometry(6, 32, 12, 0, Math.PI * 2, 0, Math.PI / 2), std(0xc4c7d4, { roughness: .45, metalness: .2 })); dome.position.y = 12.2; dome.scale.y = .6; g.add(dome);
    CYL(.08, .14, 4, M.steel, 0, 17.6, 0, g, 6);
    const tipL = new THREE.Mesh(new THREE.SphereGeometry(.25, 8, 6), new THREE.MeshBasicMaterial({ color: 0xff4040 })); tipL.position.y = 19.7; g.add(tipL); p.blink = tipL;
    const beam = CYL(1.2, 1.2, 40, new THREE.MeshBasicMaterial({ color: 0x7fe3ff, transparent: true, opacity: 0, depthWrite: false }), 0, 40, 0, g, 16); beams.exam = beam;
    p.doorZ = 11;
    return 21;
  });
  building("post", (g, p) => {
    litBox(12, 6, 9, 71, 0, 3, 0, g, 6, 2);
    BOX(13, .5, 10, M.roof, 0, 6.25, 0, g);
    CYL(.6, .8, 3, M.steel, 0, 8, -1, g, 12);
    dish = new THREE.Group(); dish.position.set(0, 10, -1); g.add(dish);
    const bowl = new THREE.Mesh(new THREE.SphereGeometry(5, 32, 14, 0, Math.PI * 2, 0, Math.PI / 3.2), std(0xc9ccd6, { side: THREE.DoubleSide, roughness: .5 }));
    bowl.rotation.x = -Math.PI / 2.4; dish.add(bowl);
    const rod = CYL(.08, .08, 3.4, M.steel, 0, 0, 1.4, dish, 6); rod.rotation.x = Math.PI / 2.4;
    const tipL = new THREE.Mesh(new THREE.SphereGeometry(.25, 8, 6), new THREE.MeshBasicMaterial({ color: 0xff4040 })); tipL.position.set(0, 1.4, 2.9); dish.add(tipL);
    return 14;
  });
  building("data", (g, p) => {
    litBox(8, 30, 8, 81, 0, 15, 0, g, 4, 16, ["#9cc4ff", "#cfe0ff", "#6f8fd8"]);
    BOX(8.6, .6, 8.6, M.roof, 0, 30.3, 0, g);
    CYL(.12, .3, 8, M.steel, 0, 34.6, 0, g, 6);
    const blink = new THREE.Mesh(new THREE.SphereGeometry(.35, 8, 6), new THREE.MeshBasicMaterial({ color: 0xff3333 })); blink.position.y = 38.7; g.add(blink); p.blink = blink;
    return 39;
  });
  building("builders", (g, p) => {
    BOX(30, 10, 16, M.wall, 0, 5, 0, g);
    for (let i = -12; i <= 12; i += 6) {    // saw-tooth roof with skylights
      const r = new THREE.Mesh(new THREE.CylinderGeometry(.01, 4.3, 3, 3, 1), M.roof); r.rotation.set(0, 0, 0); r.rotation.x = Math.PI / 2; r.scale.set(1, 5.2, 1);
      r.position.set(i, 11.2, 0); r.rotation.z = Math.PI; g.add(r);
    }
    const door = new THREE.Mesh(new THREE.PlaneGeometry(10, 7), new THREE.MeshBasicMaterial({ color: 0xffb04a })); door.position.set(0, 3.5, 8.02); g.add(door); p.doorMesh = door;
    for (let i = -11; i <= 11; i += 22) litBox(5, 4, .2, 91 + i, i, 6, 8.1, g, 4, 2);
    BOX(30.6, .6, .6, std(0xffa21f, { emissive: 0x5a3000 }), 0, 9.8, 8.2, g);
    const label = new THREE.Mesh(new THREE.PlaneGeometry(14, 2), new THREE.MeshBasicMaterial({ map: tex(512, 74, (x, w, h) => {
      x.fillStyle = "#14161c"; x.fillRect(0, 0, w, h); x.fillStyle = "#ffb04a"; x.font = "700 46px Segoe UI, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText("PROJECT WAREHOUSE", w / 2, h / 2 + 2); }) }));
    label.position.set(0, 8.4, 8.1); g.add(label);
    p.doorZ = 10;
    return 13;
  });
}
function scenery() {
  const g = new THREE.Group();
  // port with cranes and containers
  const r = rngOf(77), cols = [0x8a2f2f, 0x2f5a8a, 0x2f7a4a, 0xa07a2a, 0x5a2f7a];
  for (let i = 0; i < 26; i++) BOX(4, 2, 1.8, std(cols[i % 5]), -52 + (i % 5) * 4.3, 1 + Math.floor(i / 10) * 2, 30 + (Math.floor(i / 5) % 2) * 2.2 + r() * .2, g);
  for (const x of [-54, -40]) { BOX(.6, 14, .6, M.gold, x, 7, 26, g); BOX(.6, 14, .6, M.gold, x, 7, 38, g); BOX(.8, .8, 14, M.gold, x, 14, 32, g); }
  BOX(15, .8, .8, M.gold, -47, 14, 26, g);
  // radio mast
  for (let i = 0; i < 6; i++) { const s = 1.8 - i * .25; BOX(s, 5, s, new THREE.MeshBasicMaterial({ color: 0x5a5f6b, wireframe: true }), -46, 2.5 + i * 5, -34, g); }
  const tip = new THREE.Mesh(new THREE.SphereGeometry(.4, 8, 6), new THREE.MeshBasicMaterial({ color: 0xff3333 })); tip.position.set(-46, 31, -34); g.add(tip);
  // houses round the edge
  for (let i = 0; i < 16; i++) {
    const a = i / 16 * Math.PI * 2 + .2, R = 58 + r() * 6, x = Math.cos(a) * R, z = Math.sin(a) * R;
    if (Math.hypot(x + 46, z - 32) < 14 || Math.hypot(x - 40, z + 40) < 10 || Math.hypot(x, z + 62) < 22 || (Math.abs(x) < 34 && z > 26)) continue;
    const h = 3 + r() * 6; litBox(5 + r() * 3, h, 5 + r() * 3, 100 + i, x, h / 2, z, g, 3, Math.max(1, Math.round(h / 2.2)));
  }
  for (let i = 0; i < 26; i++) { const a = r() * Math.PI * 2, R = 22 + r() * 40; const x = Math.cos(a) * R, z = Math.sin(a) * R;
    if (Object.values(PLACES).some(p => Math.hypot(p.x - x, p.z - z) < (p.name === "BUILDERS" ? 20 : 13)) || Math.abs(x) < 4 || Math.abs(z - 4) < 4 || (Math.abs(x) < 34 && z > 28)) continue; tree(x, z, g, .8 + r() * .4); }
  for (let z = -48; z <= 60; z += 12) { lamp(3.4, z, g); lamp(-3.4, z, g); }
  for (let x = -60; x <= 60; x += 12) { lamp(x, 7.4, g); lamp(x, .6, g); }
  scene.add(g);
  // the monorail: an elevated loop with a train
  const path = new THREE.CatmullRomCurve3(Array.from({ length: 24 }, (_, i) => { const a = i / 24 * Math.PI * 2; return new THREE.Vector3(Math.cos(a) * 50, 9, Math.sin(a) * 40 + 2); }), true);
  const rail = new THREE.Mesh(new THREE.TubeGeometry(path, 200, .7, 6, true), std(0x8b8f9c, { metalness: .5, roughness: .4 })); scene.add(rail);
  for (let i = 0; i < 24; i += 2) { const p = path.getPointAt(i / 24); CYL(.5, .7, 9, M.steel, p.x, 4.5, p.z, scene, 8); }
  for (let i = 0; i < 4; i++) {
    const car = new THREE.Mesh(new THREE.BoxGeometry(5, 2.2, 2.4), std(0xe8eaf0, { roughness: .3 }));
    const win = new THREE.Mesh(new THREE.BoxGeometry(5.05, .7, 2.45), new THREE.MeshBasicMaterial({ color: 0x8fe7ff })); win.position.y = .3; car.add(win);
    scene.add(car); train.push({ car, off: i * .014 });
  }
  train.path = path;
  makeLife();
}
// --- things that move all the time (scenery only; the agents' real work shows on the links) ----
function makeLife() {
  const r = rngOf(55), carCols = [0xe8eaf0, 0x2f5a8a, 0x8a2f2f, 0xf0b53a, 0x3a3c48, 0x2f7a4a];
  const head = new THREE.MeshBasicMaterial({ color: 0xfff2d0 }), tail = new THREE.MeshBasicMaterial({ color: 0xff3a3a });
  const car = col => { const c = new THREE.Group();
    BOX(1.1, .5, 2.2, std(col, { roughness: .35, metalness: .3 }), 0, .45, 0, c); BOX(.9, .4, 1.1, M.visor, 0, .85, -.1, c);
    BOX(.9, .12, .06, head, 0, .5, 1.12, c); BOX(.9, .12, .06, tail, 0, .5, -1.12, c); scene.add(c); return c; };
  for (let i = 0; i < 10; i++) life.cars.push({ m: car(carCols[i % 6]), kind: "ring", R: i % 2 ? 14 : 16, dir: i % 2 ? 1 : -1, a0: r() * 6.28, sp: .12 + r() * .06 });
  for (let i = 0; i < 8; i++) life.cars.push({ m: car(carCols[(i + 2) % 6]), kind: i % 2 ? "ns" : "ew", lane: i % 4 < 2 ? 1 : -1, u0: r(), sp: .025 + r() * .015 });
  // delivery drones circling between the buildings, blinking
  const body = std(0xdfe2ea, { roughness: .3 }), rot = new THREE.MeshBasicMaterial({ color: 0x9aa3c8, transparent: true, opacity: .5 });
  for (let i = 0; i < 9; i++) {
    const d = new THREE.Group(); BOX(.9, .25, .9, body, 0, 0, 0, d);
    for (const [x, z] of [[-.7, -.7], [.7, -.7], [-.7, .7], [.7, .7]]) { const rr = new THREE.Mesh(new THREE.CircleGeometry(.4, 12), rot); rr.rotation.x = -Math.PI / 2; rr.position.set(x, .15, z); d.add(rr); }
    const lt = new THREE.Mesh(new THREE.SphereGeometry(.12, 6, 4), new THREE.MeshBasicMaterial({ color: i % 2 ? 0x44ff88 : 0xff4466 })); lt.position.y = -.2; d.add(lt);
    const box = BOX(.5, .4, .5, std(0xb08850), 0, -.45, 0, d); box.visible = i % 3 === 0;
    scene.add(d); life.drones.push({ m: d, lt, cx: (r() - .5) * 70, cz: (r() - .5) * 70, R: 14 + r() * 22, h: 16 + r() * 14, sp: (.15 + r() * .15) * (i % 2 ? 1 : -1), ph: r() * 6.28 });
  }
  // chimney smoke at the edge of town
  M.smoke = new THREE.SpriteMaterial({ map: softTex("rgba(255,255,255,.7)"), color: 0x8a80a8, transparent: true, depthWrite: false });
  for (const [x, z, h] of [[-62, -14, 9], [-58, 18, 7], [56, 30, 8]]) {
    CYL(.8, 1, h, M.stone, x, h / 2, z, scene, 12);
    for (let i = 0; i < 7; i++) { const sp = new THREE.Sprite(M.smoke.clone()); scene.add(sp); life.smoke.push({ sp, x, z, y0: h + .5, ph: i / 7 }); }
  }
  // the port crane's trolley carrying a container
  const tr = new THREE.Group(); tr.position.set(-47, 14, 26);
  BOX(2, .8, 1.6, std(0xffc23a, { emissive: 0x3a2400 }), 0, -.6, 0, tr);
  const cable = CYL(.04, .04, 6, M.dark, 0, -4, 0, tr, 4);
  const cont = BOX(4, 2, 1.8, std(0x2f5a8a), 0, -8, 0, tr); scene.add(tr); life.crane = { tr, cable, cont };
  // data links: an arc from every building to the monument; it lights up and carries packets
  // only while an agent there is really busy (from the live agent status)
  for (const [key, p] of Object.entries(PLACES)) {
    const a = new THREE.Vector3(p.x, 14, p.z), b = new THREE.Vector3(0, 24, 0), mid = a.clone().lerp(b, .5); mid.y += 16;
    const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
    const col = new THREE.Color(p.color);
    const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 48, .09, 5), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: .05, depthWrite: false, blending: THREE.AdditiveBlending }));
    scene.add(tube);
    const packets = [0, 1, 2].map(() => { const m = new THREE.Mesh(new THREE.SphereGeometry(.35, 8, 6), new THREE.MeshBasicMaterial({ color: col })); m.visible = false; scene.add(m); return m; });
    life.links[key] = { curve, tube, packets };
  }
}
function moveLife(t, dt, busyAt, anyBusy) {
  for (const c of life.cars) {
    if (c.kind === "ring") { const a = c.a0 + t * c.sp * c.dir; c.m.position.set(Math.cos(a) * c.R, 0, Math.sin(a) * c.R); c.m.rotation.y = Math.atan2(-Math.sin(a) * c.dir, Math.cos(a) * c.dir); }
    else { const u = (c.u0 + t * c.sp) % 1, dir = c.lane, v = dir > 0 ? u : 1 - u;
      if (c.kind === "ns") { c.m.position.set(c.lane * 1.2, 0, -56 + v * 124); c.m.rotation.y = dir > 0 ? 0 : Math.PI; }
      else { c.m.position.set(-62 + v * 124, 0, 4 + c.lane * 1.2); c.m.rotation.y = dir > 0 ? Math.PI / 2 : -Math.PI / 2; }
      c.m.visible = Math.hypot(c.m.position.x, c.m.position.z) > 18; }
  }
  const boost = anyBusy ? 1.8 : 1;
  for (const d of life.drones) { const a = d.ph + t * d.sp * boost;
    d.m.position.set(d.cx + Math.cos(a) * d.R, d.h + Math.sin(t * 1.3 + d.ph) * .8, d.cz + Math.sin(a) * d.R); d.m.rotation.y = -a; d.lt.visible = Math.sin(t * 6 + d.ph) > 0; }
  for (const s of life.smoke) { const k = (t * .08 + s.ph) % 1;
    s.sp.position.set(s.x + k * 4, s.y0 + k * 14, s.z + k * 1.5); s.sp.scale.setScalar(1.5 + k * 6); s.sp.material.opacity = (1 - k) * .5 * Math.min(1, k * 6); }
  if (life.crane) { const { tr, cable, cont } = life.crane; tr.position.x = -47 + Math.sin(t * .22) * 6;
    const drop = 3 + (Math.sin(t * .44) * .5 + .5) * 6; cont.position.y = -2 - drop; cable.scale.y = drop / 6; cable.position.y = -1 - drop / 2; }
  for (const [key, L] of Object.entries(life.links)) {
    const on = busyAt(key);
    L.tube.material.opacity += ((on ? .45 + Math.sin(t * 4) * .15 : .05) - L.tube.material.opacity) * Math.min(1, dt * 3);
    L.packets.forEach((m, i) => { m.visible = on; if (on) m.position.copy(L.curve.getPointAt((t * .35 + i / 3 + (key.length * .13)) % 1)); });
  }
}

// --- robots: one per real agent -------------------------------------------------------------------
function placeOf(a) {
  const row = FACTORY_ROWS.find(r => a.name.startsWith(r.name + " "));
  return row ? "builders" : DEP_PLACE[a.department] || "builders";
}
function colorOf(id) { let h = 0; for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return new THREE.Color().setHSL((h % 360) / 360, .7, .6); }
function makeRobot(a) {
  const col = colorOf(a.id);
  let g, head = null;
  if (robotReady()) g = makeXtech(2.4);           // the rigged XTECH robot
  else {
    g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CapsuleGeometry(.45, .7, 4, 10), M.white); body.position.y = 1; g.add(body);
    head = new THREE.Mesh(new THREE.SphereGeometry(.42, 16, 12), M.white); head.position.y = 2; g.add(head);
    const eyes = new THREE.Mesh(new THREE.BoxGeometry(.4, .07, .05), new THREE.MeshBasicMaterial({ color: col })); eyes.position.set(0, 2.02, .44); g.add(eyes);
  }
  const ring = new THREE.Mesh(new THREE.RingGeometry(.7, .95, 24), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0, side: THREE.DoubleSide }));
  ring.rotation.x = -Math.PI / 2; ring.position.y = .05; g.add(ring);
  g.traverse(o => { if (o.isMesh) { o.userData.agent = a.id; pick.push(o); } });
  const r = rngOf(parseInt(a.id.slice(0, 6), 16) || 7);
  const tip = document.createElement("div"); tip.className = "ftip ptip"; tips.appendChild(tip);
  const bot = { g, ring, head, col, r, tip, target: new THREE.Vector3(), wait: 0, phase: r() * 6 };
  g.position.set((r() - .5) * 20, 0, (r() - .5) * 20 + 4);
  scene.add(g); return bot;
}
function syncRobots() {
  const ids = new Set(AG.map(a => a.id));
  for (const [id, b] of robots) if (!ids.has(id)) { scene.remove(b.g); if (b.house) scene.remove(b.house); b.tip.remove(); robots.delete(id); }
  const perPlace = {};
  AG.forEach(a => {
    if (!robots.has(a.id)) robots.set(a.id, makeRobot(a));
    const b = robots.get(a.id); b.agent = a; b.place = placeOf(a); b.homeIdx = AG.indexOf(a);
    const k = b.place; perPlace[k] = (perPlace[k] || 0) + 1; b.slot = perPlace[k] - 1;
    b.busy = BUSY.has(a.live?.status);
  });
  for (const k of Object.keys(PLACES)) {
    const here = AG.filter(a => placeOf(a) === k);
    signs[k].draw(here.length, here.filter(a => BUSY.has(a.live?.status)).length);
  }
  orbs.forEach((o, i) => { const a = AG[i]; o.userData.agent = a?.id; o.material.color.set(a ? colorOf(a.id) : 0x444455); o.material.opacity = a ? .75 : .3; });
}
// every agent has a house on Agents' Street (the south avenue). Off duty it goes home: porch,
// garden or its armchair; at bedtime it sleeps in its own bed. Robots walk in and out by the door.
const BED_TOP = .5, RH = 2.4;
// asleep by the user's bedtime setting (automatic = at night); a robot at work never sleeps
const wantsBed = b => !b.busy && !b.meet && bedAsleep("agents", b.agent.id, night);
const HOUSE_LOCAL = { bed: [-1.15, -.6], chair: [1.2, -1.3], doorIn: [1.1, 1.4], doorOut: [1.1, 3.6], porch: [-.9, 3.4], garden: [-1.8, 5.2] };
function houseSpot(b, key) { return b.house.localToWorld(new THREE.Vector3(HOUSE_LOCAL[key][0], 0, HOUSE_LOCAL[key][1])); }
function houseOf(b) {
  if (b.house) return b.house;
  const k = b.homeIdx >= 0 ? b.homeIdx : 0, side = k % 2 ? 1 : -1, row = Math.floor(k / 2), far = Math.floor(row / 5);
  const g = new THREE.Group();
  g.position.set(side * (9.5 + far * 11), 0, 32 + (row % 5) * 7);
  g.rotation.y = side < 0 ? Math.PI / 2 : -Math.PI / 2;            // front door faces the street
  const col = colorOf(b.agent.id), wallM = std(0xd9d2c4, { roughness: .85 }), trim = std(0x3a3340);
  const roofM = std(col.clone().multiplyScalar(.55).getHex(), { roughness: .6 });
  BOX(5.4, .25, 5.4, M.paving, 0, .12, 0, g);                                       // floor slab
  BOX(5, 3, .2, wallM, 0, 1.6, -2.4, g); for (const x of [-2.4, 2.4]) BOX(.2, 3, 5, wallM, x, 1.6, 0, g);
  BOX(2.6, .9, .2, wallM, -1.1, .7, 2.4, g); BOX(2.6, .5, .2, wallM, -1.1, 2.85, 2.4, g);   // under / over the window
  BOX(.5, 3, .2, wallM, .45, 1.6, 2.4, g); BOX(.5, 3, .2, wallM, 2.15, 1.6, 2.4, g); BOX(1.3, .7, .2, wallM, 1.3, 2.75, 2.4, g);
  const win = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 1.45), new THREE.MeshBasicMaterial({ color: 0x3a3550, transparent: true, opacity: .8 }));
  win.position.set(-1.1, 1.88, 2.42); g.add(win); BOX(.06, 1.45, .08, trim, -1.1, 1.88, 2.46, g);
  for (const sx of [-1, 1]) { const r = BOX(3.1, .16, 5.8, roofM, sx * 1.35, 3.85, 0, g); r.rotation.z = -sx * .55; }   // gable roof
  BOX(5.6, .15, 1.8, std(0x6b4a33), 0, .2, 3.4, g);                                   // porch
  BOX(1.5, .12, .5, std(0x6b4a33), -.9, .55, 3.7, g); BOX(1.5, .45, .08, std(0x6b4a33), -.9, .8, 3.95, g);  // bench
  BOX(1.2, .08, 1.6, std(0x4a3a30), 1.1, .05, 4.9, g);                                // path to the street
  tree(-2.2, 5.6, g, .6);
  // inside: the bed, an armchair and a lamp
  const wood = std(0x5a4030, { roughness: .8 }), bed = new THREE.Group(); bed.position.set(HOUSE_LOCAL.bed[0], 0, HOUSE_LOCAL.bed[1]); g.add(bed);
  BOX(1.3, .3, 3.2, wood, 0, .2, 0, bed); BOX(1.2, .18, 3.0, std(0xf2efe8, { roughness: .9 }), 0, .41, 0, bed);
  const blanket = std(col.getHex(), { roughness: .85 });
  const flat = BOX(1.32, .2, 1.9, blanket, 0, .44, .5, bed);
  const cover = new THREE.Group(); bed.add(cover); cover.visible = false;
  BOX(1.36, .08, 2.0, blanket, 0, .86, .55, cover); for (const x of [-.66, .66]) BOX(.06, .42, 2.0, blanket, x, .65, .55, cover);
  BOX(.9, .16, .45, std(0xffffff, { roughness: .9 }), 0, .55, -1.2, bed); BOX(1.3, .9, .12, wood, 0, .45, -1.6, bed);
  bed.userData = { flat, cover };
  BOX(1.1, .45, 1, std(0x7a5a8a), 1.2, .35, -1.3, g); BOX(1.1, .8, .25, std(0x7a5a8a), 1.2, .8, -1.75, g);
  const lampB = new THREE.Mesh(new THREE.SphereGeometry(.22, 10, 8), M.lamp); lampB.position.set(2, 1.5, -1.9); g.add(lampB);
  // name sign by the path
  const c = document.createElement("canvas"); c.width = 256; c.height = 64; const x = c.getContext("2d");
  x.fillStyle = "#1b1b22"; x.fillRect(0, 0, 256, 64); x.fillStyle = "#" + col.getHexString(); x.fillRect(0, 0, 8, 64);
  x.fillStyle = "#f2eee6"; x.font = "600 30px Segoe UI, sans-serif"; x.textBaseline = "middle"; x.fillText(String(b.agent.name).slice(0, 14), 20, 33);
  const st = new THREE.CanvasTexture(c); st.colorSpace = THREE.SRGBColorSpace;
  CYL(.05, .05, 1.4, M.dark, 2.3, .7, 5.6, g, 6);
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(1.6, .4), new THREE.MeshBasicMaterial({ map: st })); sign.position.set(2.3, 1.45, 5.62); g.add(sign);
  g.userData = { win, bed };
  g.traverse(o => { if (o.isMesh) { o.userData.agentHome = b.agent.id; } });
  scene.add(g); b.house = g; b.bed = bed;
  return g;
}
const bedOf = b => (houseOf(b), b.bed);
// walk via the door: out of the house first if inside, into it last if the goal is inside
function insideHouse(b, v) { if (!b.house) return false; const l = b.house.worldToLocal(v.clone()); return Math.abs(l.x) < 2.3 && l.z > -2.3 && l.z < 2.3; }
function planTo(b, goal) {
  houseOf(b);
  const path = [];
  if (insideHouse(b, b.g.position)) path.push(houseSpot(b, "doorIn"), houseSpot(b, "doorOut"));
  if (insideHouse(b, goal)) path.push(houseSpot(b, "doorOut"), houseSpot(b, "doorIn"));
  path.push(goal.clone());
  b.target.copy(path.shift()); b.path = path;
}
function pickTarget(b) {
  const p = PLACES[b.place];
  b.toBed = wantsBed(b);
  houseOf(b);
  if (b.meet) { planTo(b, b.meet.clone()); return; }       // walking over to talk with someone
  if (b.toBed) { planTo(b, b.bed.getWorldPosition(new THREE.Vector3())); return; }
  if (b.busy) {   // at work: at its building's door, side by side
    const s = b.slot, off = (s % 6 - 2.5) * 1.6;
    planTo(b, new THREE.Vector3(p.door.x + off, 0, p.door.z + 1.2 + Math.floor(s / 6) * 1.6)); return;
  }
  const r = b.r(), spot = r < .25 ? "porch" : r < .45 ? "garden" : r < .7 ? "chair" : null;   // off duty: mostly home
  if (spot) { planTo(b, houseSpot(b, spot)); return; }
  const a = b.r() * Math.PI * 2, R = 7 + b.r() * 4;                                          // or a walk to the plaza
  planTo(b, b.r() < .5 ? new THREE.Vector3(Math.cos(a) * R, 0, Math.sin(a) * R) : new THREE.Vector3(0, 0, 20 + b.r() * 8));
}

// --- scene setup and loop -----------------------------------------------------------------------
function init() {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5)); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.15;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(45, 2, .5, 1200); camera.position.copy(HOME.pos);
  controls = new OrbitControls(camera, canvas); controls.target.copy(HOME.look); controls.enableDamping = true;
  controls.maxPolarAngle = 1.42; controls.minDistance = 8; controls.maxDistance = 220;
  hemi = new THREE.HemisphereLight(0xb9a8ff, 0x2a2233, 1.1); scene.add(hemi);
  sun = new THREE.DirectionalLight(0xc8c0ff, .7); sun.position.set(-40, 80, 40); scene.add(sun);
  mats(); sky(); island(); fountain = plaza(); buildCity(); scenery();
  composer = new EffectComposer(renderer); composer.addPass(new RenderPass(scene, camera));
  bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), .75, .55, .8); composer.addPass(bloom); composer.addPass(new OutputPass());
  if (robotReady()) setRobotEnv(new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .04).texture, 1.1);
  setNight(isNightNow());
  new ResizeObserver(resize).observe(wrap); resize();
  canvas.addEventListener("pointerdown", e => { downAt = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", onClick);
  addEventListener("keydown", e => { if (e.key === "Escape" && $("viewPlanet").classList.contains("on")) goHome(); });
  renderer.setAnimationLoop(tick);
}
// real-time day and night on Pacific time (PST/PDT): day from 6 AM to 7 PM
const PT = "America/Los_Angeles";
function ptNow() {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: PT, hour: "numeric", hour12: false }).formatToParts(new Date()).map(x => [x.type, x.value]));
  return { hour: Number(parts.hour) % 24,
    label: new Date().toLocaleTimeString("en-US", { timeZone: PT, hour: "numeric", minute: "2-digit", hour12: true, timeZoneName: "short" }) };
}
function isNightNow() { const h = ptNow().hour; return h >= 19 || h < 6; }
let manualUntil = 0;             // the button switches day/night by hand for an hour, then real time again
function clockTick() {
  if (Date.now() > manualUntil && night !== isNightNow()) setNight(isNightNow());
  else $("pNight").textContent = `${night ? "Night" : "Day"} · ${ptNow().label}`;
}
function setNight(on) {
  night = on;
  const bg = on ? 0x2a2350 : 0xb9d4f0;
  scene.background = new THREE.Color(bg); scene.fog = new THREE.Fog(bg, 150, 520);
  M.sky.map = on ? M.skyNight : M.skyDay; M.sky.needsUpdate = true; M.puff.color.set(on ? 0x6a5a9e : 0xffffff);
  if (bloom) bloom.strength = on ? .75 : .25;
  hemi.intensity = on ? 1.1 : 1.9; hemi.color.set(on ? 0xb9a8ff : 0xffffff); sun.intensity = on ? .7 : 2.2; sun.color.set(on ? 0xc8c0ff : 0xfff2dc);
  M.stars.opacity = on ? .8 : 0; M.clouds.color.set(on ? 0x3c3360 : 0xffffff);
  M.lamp.color.set(on ? 0xffe2a8 : 0xbfb9ad);
  $("pNight").textContent = `${on ? "Night" : "Day"} · ${ptNow().label}`;
  $("pNight").title = "Day and night follow Pacific time. Click to switch by hand for an hour.";
}
function resize() {
  const w = wrap.clientWidth, h = wrap.clientHeight || 560;
  if (!w) return;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  if (composer) { composer.setSize(w, h); bloom.setSize(Math.round(w / 2), Math.round(h / 2)); }
}
let downAt = [0, 0];
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
function onClick(e) {
  if (Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 6) return;   // that was a drag
  const r = canvas.getBoundingClientRect();
  ndc.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hit = ray.intersectObjects([...pick, ...orbs], false)[0];
  if (!hit) return;
  const u = hit.object.userData;
  if (u.agent) { showAgent(u.agent); const b = robots.get(u.agent); if (b) goTo(b.g.position, 9); return; }
  if (u.place === "fountain") { showJobs(); goTo(new THREE.Vector3(0, 0, 0), 26); return; }
  if (u.place) { showPlace(u.place); goTo(new THREE.Vector3(PLACES[u.place].x, 0, PLACES[u.place].z), u.place === "data" ? 46 : 32); }
}
function goTo(at, dist) {
  const toL = new THREE.Vector3(at.x, Math.min(8, dist * .2), at.z);
  const toP = new THREE.Vector3(at.x + dist * .25, dist * .55, at.z + dist);
  fly = { t: 0, fromP: camera.position.clone(), fromL: controls.target.clone(), toP, toL }; $("planetHome").hidden = false;
}
function goHome() { fly = { t: 0, fromP: camera.position.clone(), fromL: controls.target.clone(), toP: HOME.pos.clone(), toL: HOME.look.clone() }; $("planetHome").hidden = true; }
const v3 = new THREE.Vector3();
function tick() {
  if (!$("viewPlanet").classList.contains("on")) return;
  const dt = Math.min(clock3.getDelta(), .1), t = clock3.elapsedTime;
  if (fly) {
    fly.t = Math.min(1, fly.t + dt * .9); const e = fly.t < .5 ? 2 * fly.t * fly.t : 1 - (-2 * fly.t + 2) ** 2 / 2;
    camera.position.lerpVectors(fly.fromP, fly.toP, e); controls.target.lerpVectors(fly.fromL, fly.toL, e);
    if (fly.t >= 1) fly = null;
  }
  M.clouds.map.offset.x = t * .004; M.clouds.map.offset.y = t * .002;
  const anyBusy = AG.some(a => BUSY.has(a.live?.status));
  fountain.userData.crown.rotation.y = t * (anyBusy ? 1.6 : .5);
  fountain.userData.halo.rotation.z = t * (anyBusy ? .9 : .25); fountain.userData.dots.rotation.y = -t * .05;
  fountain.userData.core.material.emissiveIntensity = .4 + (anyBusy ? .3 + Math.sin(t * 4) * .15 : Math.sin(t) * .06);
  fountain.userData.globe.position.y = 24.4 + Math.sin(t * .8) * .3;
  const busyAt = key => AG.some(a => placeOf(a) === key && BUSY.has(a.live?.status));
  moveLife(t, dt, busyAt, anyBusy);
  const ip = PLACES.idea; ip.holo.rotation.y = t * (busyAt("idea") ? 1.4 : .25); ip.holo.scale.setScalar(1 + Math.sin(t * (busyAt("idea") ? 5 : 1.2)) * .06);
  ip.holoBeam.material.opacity = busyAt("idea") ? .14 + Math.sin(t * 6) * .04 : .06;
  PLACES.studio.screens.forEach((sc, i) => sc.material.color.setHSL(((t * (busyAt("studio") ? .25 : .04)) + i * .17) % 1, .7, busyAt("studio") && Math.sin(t * 7 + i) > .6 ? .62 : .5));
  if (PLACES.exam.blink) PLACES.exam.blink.visible = Math.sin(t * 2.5) > 0;
  ideaCards.forEach(c => { const a = c.a + t * .12; c.sp.position.set(Math.cos(a) * c.r, c.y + Math.sin(t + c.a) * .3, Math.sin(a) * c.r); });
  fountainJet.scale.y = .8 + Math.sin(t * 6) * .08 + (anyBusy ? .3 : 0);
  if (dish) dish.rotation.y = Math.sin(t * .4) * 1.2;
  if (PLACES.data.blink) PLACES.data.blink.visible = Math.sin(t * 3) > 0;
  const ideaBusy = AG.some(a => placeOf(a) === "idea" && BUSY.has(a.live?.status));
  PLACES.idea.bulb.material.color.setHSL(.13, 1, ideaBusy ? .6 + Math.sin(t * 8) * .15 : .55);
  PLACES.studio.billboard.material.color.setHSL((t * .05) % 1, .6, .78);
  PLACES.builders.doorMesh.material.color.setHSL(.09, 1, AG.some(a => placeOf(a) === "builders" && BUSY.has(a.live?.status)) ? .55 + Math.sin(t * 4) * .1 : .45);
  const examBusy = AG.some(a => placeOf(a) === "exam" && BUSY.has(a.live?.status));
  beams.exam.material.opacity += ((examBusy ? .22 : 0) - beams.exam.material.opacity) * dt * 3;
  orbs.forEach(o => { const b = robots.get(o.userData.agent); const s = b?.busy ? 1 + Math.sin(t * 6) * .18 : 1; o.scale.setScalar(s);
    o.position.y = o.userData.base.y + Math.sin(t * .9 + o.userData.ph) * .6; });
  if (train.path) train.forEach(({ car, off }) => { const u = ((t * .018) + off) % 1; const p = train.path.getPointAt(u), q = train.path.getPointAt((u + .002) % 1);
    car.position.set(p.x, p.y + 1.6, p.z); car.lookAt(q.x, q.y + 1.6, q.z); car.rotateY(Math.PI / 2); });
  letters = letters.filter(l => { l.t += dt; l.m.position.addScaledVector(l.v, dt); l.m.rotation.y += dt * 3; l.m.material.opacity = Math.max(0, 1 - l.t / 4); if (l.t > 4) { scene.remove(l.m); return false; } return true; });
  const rect = canvas.getBoundingClientRect();
  for (const b of robots.values()) {
    if (b.toBed !== wantsBed(b)) { b.hasTarget = false; b.wait = 0; }   // bedtime, or up for work
    if (b.house) { const home = insideHouse(b, b.g.position);
      b.house.userData.win.material.color.set(home && !b.asleep ? 0xffd9a0 : night ? 0x3a3550 : 0x8a9ab0); }
    if (b.wait > 0) b.wait -= dt;
    else {
      if (b.hasTarget && b.path?.length && b.g.position.distanceTo(b.target) < .3) b.target.copy(b.path.shift());
      else if (b.meet && b.hasTarget && b.g.position.distanceTo(b.target) < .3) b.wait = .5;
      else if (!b.hasTarget || b.g.position.distanceTo(b.target) < .3) { if (b.hasTarget && !b.busy) b.wait = 4 + b.r() * 10; pickTarget(b); b.hasTarget = true; }
      v3.subVectors(b.target, b.g.position); v3.y = 0; const d = v3.length();
      if (d > .05) { const sp = b.busy ? 6 : 2.2; b.g.position.addScaledVector(v3.normalize(), Math.min(d, sp * dt)); b.g.rotation.y = Math.atan2(v3.x, v3.z); b.moving = true; }
      else b.moving = false;
    }
    if (b.wait > 0) b.moving = false;
    if (b.busy && b.g.position.distanceTo(b.target) < .4) b.g.rotation.y = Math.PI;   // face the building
    if (b.meet && b.partner && !b.moving) { const o = robots.get(b.partner); if (o) b.g.rotation.y = Math.atan2(o.g.position.x - b.g.position.x, o.g.position.z - b.g.position.z); }
    b.asleep = b.toBed && !b.moving && !b.path?.length && Math.hypot(b.g.position.x - b.target.x, b.g.position.z - b.target.z) < .3;
    if (b.g.userData.robot) b.g.position.y = b.asleep ? BED_TOP - LIE * RH : 0;
    if (b.asleep) b.g.rotation.y = b.house ? b.house.rotation.y : 0;
    else if (!b.moving && b.house && !b.busy && b.g.position.distanceTo(houseSpot(b, "chair")) < .4) { b.g.rotation.y = b.house.rotation.y; }
    if (b.bed) { b.bed.userData.cover.visible = !!b.asleep; b.bed.userData.flat.visible = !b.asleep; }
    if (b.g.userData.robot) {
      const st = b.agent.live?.status;
      const mode = b.asleep ? "sleep" : b.moving ? "walk" : saying ? (Math.sin(t * 2 + b.phase) > .6 ? "wave" : "think") : b.busy ? (st === "thinking" || st === "planning" ? "think" : "work")
        : st === "completed" ? "cheer" : st === "failed" ? "sad" : (Math.sin(t * .3 + b.phase * 3) > .97 ? "wave" : "idle");
      animateRobot(b.g, t, mode, b.busy && b.moving ? 1.6 : 1);
    } else b.g.position.y = Math.abs(Math.sin(t * (b.busy ? 9 : 5) + b.phase)) * .12;
    b.ring.material.opacity = b.busy ? .55 + Math.sin(t * 5) * .3 : (sel.kind === "agent" && sel.id === b.agent.id ? .8 : 0);
    // a bubble over busy or selected robots: their real status
    const saying = b.say && b.say.until > performance.now() ? b.say : null;
    const show = saying || b.busy || (sel.kind === "agent" && sel.id === b.agent.id);
    if (show) {
      v3.copy(b.g.position); v3.y += 3; v3.project(camera);
      const vis = v3.z < 1 && Math.abs(v3.x) < 1.1 && Math.abs(v3.y) < 1.1;
      b.tip.hidden = !vis;
      if (vis) {
        b.tip.style.transform = `translate(${(v3.x * .5 + .5) * rect.width}px, ${(-v3.y * .5 + .5) * rect.height}px) translate(-50%, -100%)`;
        b.tip.classList.toggle("say", !!saying);
        if (saying) { if (b.tip.dataset.k !== saying.text) { b.tip.dataset.k = saying.text; b.tip.innerHTML = `<b>${esc(b.agent.name)}</b><span>${esc(saying.text)}</span>`; } }
        else { const st = b.asleep ? "asleep" : b.agent.live?.status || "idle", tool = b.agent.live?.tool, k = st + tool;
          if (b.tip.dataset.k !== k) { b.tip.dataset.k = k; b.tip.innerHTML = `<b>${esc(b.agent.name)}</b><small>${esc(st)}${tool ? " · " + esc(tool) : ""}</small>`; } }
      }
    } else b.tip.hidden = true;
  }
  controls.update(); composer.render();
}
function sendLetter() {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 1), new THREE.MeshBasicMaterial({ color: 0xfff6dc, transparent: true, side: THREE.DoubleSide }));
  m.position.set(PLACES.post.x, 12, PLACES.post.z - 1); scene.add(m);
  letters.push({ m, t: 0, v: new THREE.Vector3((Math.random() - .5) * 6, 7, -6) });
}

// --- panels ---------------------------------------------------------------------------------------
function agentRow(a) {
  const st = robots.get(a.id)?.asleep ? "asleep" : a.live?.status || "idle";
  return `<div class="pagent ${BUSY.has(st) ? "busy" : ""}" data-agent="${a.id}"><i style="background:#${colorOf(a.id).getHexString()}"></i>
    <b>${esc(a.name)}</b><small>${esc(a.role)} · ${esc(st)}</small></div>`;
}
function showPlace(key) {
  sel = { kind: "place", id: key };
  const p = PLACES[key], here = AG.filter(a => placeOf(a) === key);
  const tpl = Object.entries(TEMPLATES).map(([k, t]) => `<option value="${k}">${esc(t.name)} (${esc(t.role)})</option>`).join("");
  $("pPanel").innerHTML = `<h3 style="color:${p.color}">${p.name}</h3><p class="small">${esc(p.about)}</p>
    ${key === "builders" ? `<button class="primary" id="pEnter">Go inside the warehouse</button>` : ""}
    <h4>${here.length} here</h4>${here.map(agentRow).join("") || `<p class="small">Nobody works here yet.</p>`}
    <form id="pHire" class="phire"><h4>Hire an agent here</h4>
      <select id="pTpl">${tpl}</select><input id="pName" maxlength="40" placeholder="Name (optional)">
      <button>Hire</button><p class="small" id="pHireMsg"></p></form>`;
  $("pEnter")?.addEventListener("click", () => window.AgentHQ.view("warehouse"));
  $("pHire").addEventListener("submit", async e => {
    e.preventDefault();
    const body = { template: $("pTpl").value, department: p.deps[0] };
    if ($("pName").value.trim()) body.name = $("pName").value.trim();
    try { const a = await api("/api/agents", body); $("pHireMsg").textContent = `${a.name} moved in.`; await load(); showPlace(key); }
    catch (err) { $("pHireMsg").textContent = err.message; }
  });
}
async function showAgent(id) {
  sel = { kind: "agent", id };
  const a = AG.find(x => x.id === id); if (!a) return;
  let mind = null;
  try { mind = await api(`/api/agents/${id}/mind`); } catch { mind = null; }
  if (sel.kind !== "agent" || sel.id !== id) return;          // clicked something else meanwhile
  const others = AG.filter(x => x.id !== id);
  $("pPanel").innerHTML = `<h3>${esc(a.name)}</h3>
    <p class="small">${esc(a.role)} · lives in ${PLACES[placeOf(a)].name} · model: ${esc(a.model || "World default")}</p>
    <p class="small">Tools: ${a.tools.map(esc).join(", ") || "none"} · up to ${a.max_iterations} steps, ${a.timeout_s} s per task</p>
    ${a.personality ? `<p class="small"><i>${esc(a.personality)}</i></p>` : ""}
    <p><span class="pill">${esc(a.live?.status || "idle")}</span> ${a.live?.run ? `<button id="pRun">See the job</button>` : ""}</p>
    ${mind ? mindHtml(mind) : `<p class="small">Couldn't load its mind.</p>`}
    ${others.length ? `<form id="pTalk" class="ptalk"><select id="pTalkTo">${others.map(o => `<option value="${esc(o.id)}">${esc(o.name)}</option>`).join("")}</select>
      <input id="pTalkTopic" maxlength="300" placeholder="Topic (optional)"><button>Talk</button></form>` : ""}
    <p><button id="pSleep">${robots.get(id) && wantsBed(robots.get(id)) ? "Wake up" : "Send to bed"}</button> <button id="pEdit">Change how it works</button> <button class="danger" id="pFire">Remove this agent</button></p><p class="small" id="pAgentMsg"></p>`;
  $("pEdit").addEventListener("click", () => editAgent(a));
  $("pTalk")?.addEventListener("submit", async ev => { ev.preventDefault();
    try { await api("/api/agents/chat", { a: id, b: $("pTalkTo").value, topic: $("pTalkTopic").value.trim(), lines: 6 }); $("pAgentMsg").textContent = "They're walking over to talk."; }
    catch (err) { $("pAgentMsg").textContent = err.message; } });
  $("pSleep").addEventListener("click", () => { bedOverride("agents", id, !!robots.get(id) && wantsBed(robots.get(id))); setTimeout(() => showAgent(id), 50); });
  $("pRun")?.addEventListener("click", () => showRun(a.live.run));
  $("pFire").addEventListener("click", async () => {
    if (!confirm(`Remove ${a.name}? Its settings are deleted; past jobs stay in the log.`)) return;
    try { await api(`/api/agents/${id}`, undefined, "DELETE"); await load(); showPlace(placeOf(a)); }
    catch (err) { $("pAgentMsg").textContent = err.message; }
  });
}
const TOOL_INFO = { note: "write notes", read_file: "read files in its folder", write_file: "save files in its folder",
  list_files: "list its folder", calc: "do maths", web_search: "search the web", web_read: "read a web page" };
const ROLE_INFO = { manager: "splits the job into tasks and hands them out", planner: "makes the plan", researcher: "finds facts",
  specialist: "does one kind of work well", writer: "writes the result", reviewer: "checks the work and can send it back" };
// edit an agent: name, role, personality, instructions, model, tools and limits (PUT /api/agents/{id})
async function editAgent(a) {
  const models = await api("/api/agents/models").catch(() => ({}));
  const names = (models.models || models.available || []).map(m => typeof m === "string" ? m : m.name).filter(Boolean);
  $("pPanel").innerHTML = `<h3>Change ${esc(a.name)}</h3>
    <form id="pEditF" class="pform">
      <label>Name <input name="name" maxlength="40" value="${esc(a.name)}" required></label>
      <label>Job (role) <select name="role">${Object.entries(ROLE_INFO).map(([r, d]) => `<option value="${r}"${r === a.role ? " selected" : ""}>${r}: ${d}</option>`).join("")}</select></label>
      <label>Personality <small>how it talks</small><input name="personality" maxlength="200" value="${esc(a.personality || "")}"></label>
      <label>Instructions <small>what it should always do or never do</small><textarea name="instructions" rows="5" maxlength="2000">${esc(a.instructions || "")}</textarea></label>
      <label>Brain (local model) <select name="model"><option value="">World default</option>${names.map(m => `<option${m === a.model ? " selected" : ""}>${esc(m)}</option>`).join("")}</select></label>
      <fieldset><legend>Tools it may use</legend>${Object.entries(TOOL_INFO).map(([t, d]) => `<label class="pcheck"><input type="checkbox" name="tools" value="${t}"${a.tools.includes(t) ? " checked" : ""}> ${t} <small>${d}</small></label>`).join("")}</fieldset>
      <label>Steps per task <small>1 to 30</small><input name="max_iterations" type="number" min="1" max="30" value="${a.max_iterations}"></label>
      <label>Seconds per task <small>30 to 3600</small><input name="timeout_s" type="number" min="30" max="3600" value="${a.timeout_s}"></label>
      <p><button class="primary" type="submit">Save</button> <button type="button" id="pEditX">Cancel</button></p>
      <p class="small" id="pEditMsg">You can't change an agent while it is working.</p>
    </form>`;
  $("pEditX").addEventListener("click", () => showAgent(a.id));
  $("pEditF").addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    const body = { name: f.get("name").trim(), role: f.get("role"), personality: f.get("personality"), instructions: f.get("instructions"),
      model: f.get("model"), tools: f.getAll("tools"), max_iterations: Number(f.get("max_iterations")), timeout_s: Number(f.get("timeout_s")) };
    try { await api(`/api/agents/${a.id}`, body, "PUT"); await load(); showAgent(a.id); }
    catch (err) { $("pEditMsg").textContent = err.message; }
  });
}
// bedtime: automatic (asleep at night), the user's own times, or never; wake or bed anyone
function showBedtime() {
  sel = { kind: "bedtime", id: "" };
  const rows = AG.map(a => { const b = robots.get(a.id); return { id: a.id, name: a.name, asleep: !!b && wantsBed(b) }; });
  $("pPanel").innerHTML = `<h3>Bedtime</h3><p class="small">Agents go to bed in front of their building and get up when a job needs them.
    Waking one up keeps it awake for a while, ready to work.</p>${bedtimeHtml("agents", rows, "asleep at night, 7 PM to 6 AM")}`;
  bindBedtime("agents", $("pPanel"), () => setTimeout(showBedtime, 50));
}
// the guide: what agents are, how to use them, and the templates
function showGuide() {
  sel = { kind: "guide", id: "" };
  const tpl = Object.entries(TEMPLATES).map(([k, t]) => `<div class="ptpl"><b>${esc(t.name)}</b> <span class="pill">${esc(t.role)}</span>
      <small>${esc(t.personality || t.instructions || "").slice(0, 140)}</small>
      <small>Tools: ${(t.tools || []).map(esc).join(", ") || "none"}</small>
      <button data-hire="${esc(k)}">Hire one</button></div>`).join("") || `<p class="small">No templates from the server.</p>`;
  $("pPanel").innerHTML = `<h3>How agents work</h3>
    <p><b>What is an agent?</b> A little worker that runs on your PC's own AI (Ollama). It reads a task, thinks, uses its tools
      (notes, files in its own folder, maths, web search if you allow it), and writes a result. Nothing leaves your PC unless you give it web tools.</p>
    <p><b>Teams.</b> A job needs a <i>manager</i> (splits the job up), a <i>reviewer</i> (checks the work and can send it back)
      and at least one worker (planner, researcher, writer or specialist).</p>
    <h4>How to use it</h4>
    <ol class="small">
      <li>Click a building and press <b>Hire</b>, or hire a template below. <b>Add the premade team</b> on the job board hires Atlas, Nova, Scout, Ticker, Byte, Echo, Ledger and Judge, ready to work.</li>
      <li>Click the <b>fountain</b> (the idea globe) to open the job board. Type what you want, tick a team, press <b>Start the job</b>.</li>
      <li>Watch the robots walk to work. Their thoughts show in the <b>Brain feed</b> and orbit the globe.</li>
      <li>When it's done a letter flies from the Post Office. Open the job to read the report and the review.</li>
      <li>Click a robot, then <b>Change how it works</b> to edit its name, job, personality, instructions, brain, tools and limits.</li>
    </ol>
    <p class="small">Agents can only use the tools you tick. They can't touch your files outside their own folder, spend money or install anything.</p>
    <h4>Templates</h4><div class="ptpls">${tpl}</div><p class="small" id="pGuideMsg"></p>`;
  $("pPanel").querySelectorAll("[data-hire]").forEach(b => b.addEventListener("click", async () => {
    const t = TEMPLATES[b.dataset.hire], dep = { manager: "brain", planner: "brain", reviewer: "exam", writer: "studio", researcher: "data" }[t.role];
    try { await api("/api/agents", { template: b.dataset.hire, department: PLACES[dep || "idea"].deps[0] }); await load(); $("pGuideMsg").textContent = `Hired a ${t.name}.`; }
    catch (err) { $("pGuideMsg").textContent = err.message; }
  }));
}
function feedRow(e) {
  const who = AG.find(a => a.id === e.agent)?.name || e.name || "";
  let what = "";
  if (e.kind === "agent.status") what = `${esc(e.status)}${e.error ? ": " + esc(e.error) : ""}`;
  else if (e.kind === "agent.tool") what = `${e.thought ? `<i>“${esc(e.thought)}”</i> → ` : ""}used <b>${esc(e.tool)}</b>${e.ok ? "" : " (failed)"}`;
  else if (e.kind === "task.state") what = `task “${esc(e.title || e.task)}” is ${esc(e.state)}`;
  else if (e.kind === "team.started") what = `job started: ${esc(e.goal)}`;
  else if (e.kind === "run.finished") what = `job finished: ${esc(e.state)}${e.ok ? " (passed review)" : ""}`;
  else what = esc(e.kind);
  return `<div class="fe"><small>${e.ts ? clock(e.ts) : ""} ${esc(who)}</small> ${what}</div>`;
}
function showBrain() {
  sel = { kind: "brain", id: "" };
  $("pPanel").innerHTML = `<h3 style="color:${PLACES.brain.color}">Brain feed</h3><p class="small">Everything every agent thinks and does, live. Real events only.</p>
    <div class="pfeed">${feed.slice(-80).reverse().map(feedRow).join("") || `<p class="small">Quiet. Start a job at the fountain.</p>`}</div>`;
}
async function showJobs() {
  sel = { kind: "jobs", id: "" };
  RUNS = await api("/api/runs").catch(() => []);
  const pickList = AG.map(a => `<label class="pcheck"><input type="checkbox" value="${a.id}" ${a.live?.run ? "disabled" : ""}> ${esc(a.name)} <small>${esc(a.role)}</small></label>`).join("");
  $("pPanel").innerHTML = `<h3 style="color:#ffd36b">Job board <small>the fountain</small></h3>
    <form id="pJob"><textarea id="pGoal" rows="3" maxlength="2000" placeholder="What should the team do? e.g. Write a 1-page plan for my Roblox obby's first 5 levels"></textarea>
      <p class="small">Pick a team: one manager, one reviewer and at least one worker.</p><div class="pchecks">${pickList || `<p class="small">Hire agents first (click a building).</p>`}</div>
      <button class="primary">Start the job</button> <button type="button" id="pStarter">Add the premade team</button><p class="small" id="pJobMsg"></p></form>
    <h4>Jobs</h4>${RUNS.slice(0, 15).map(r => `<div class="prun s-${esc(r.state)}" data-run="${r.id}"><b>${esc(r.goal.slice(0, 80))}</b><small>${esc(r.state)}${r.ok ? " · passed" : ""} · ${clock(r.created)}</small></div>`).join("") || `<p class="small">No jobs yet.</p>`}`;
  $("pJob").addEventListener("submit", async e => {
    e.preventDefault();
    const ids = [...document.querySelectorAll("#pPanel .pchecks input:checked")].map(i => i.value);
    try { const r = await api("/api/runs", { goal: $("pGoal").value, agents: ids }); await load(); showRun(r.id); }
    catch (err) { $("pJobMsg").textContent = err.message; }
  });
  $("pStarter").addEventListener("click", async () => {
    try { const r = await api("/api/agents/team", {}); await load(); showJobs();
      $("pJobMsg").textContent = r.hired.length ? `Hired ${r.hired.map(a => a.name).join(", ")}. They're walking to work.` : "The whole premade team is already here."; }
    catch (err) { $("pJobMsg").textContent = err.message; }
  });
}
async function showRun(id) {
  sel = { kind: "run", id };
  let r, ev;
  try { [r, ev] = await Promise.all([api(`/api/runs/${id}`), api(`/api/runs/${id}/events`)]); } catch (err) { $("pPanel").innerHTML = `<p class="small">${esc(err.message)}</p>`; return; }
  $("pPanel").innerHTML = `<h3>Job</h3><p>${esc(r.goal)}</p><p><span class="pill">${esc(r.state)}</span>${r.ok ? ` <span class="pill paper">passed review</span>` : ""}
    ${r.state === "running" ? ` <button id="pCancel" class="danger">Stop</button>` : ""} <button id="pBack">Back to the job board</button></p>
    <h4>Tasks</h4>${(r.tasks || []).map(t => `<div class="fe"><b>${esc(t.title)}</b> <small>${esc(t.state)}</small></div>`).join("") || `<p class="small">Planning…</p>`}
    ${r.review ? `<h4>Review</h4><pre class="pre">${esc(r.review)}</pre>` : ""}${r.report ? `<details><summary>Report</summary><pre class="pre">${esc(r.report)}</pre></details>` : ""}
    <h4>Log</h4><div class="pfeed">${ev.slice(-60).reverse().map(feedRow).join("")}</div>`;
  $("pCancel")?.addEventListener("click", async () => { await api(`/api/runs/${id}/cancel`, {}).catch(() => {}); showRun(id); });
  $("pBack").addEventListener("click", showJobs);
}
$("pPanel").addEventListener("click", e => {
  const ag = e.target.closest("[data-agent]");
  if (ag && !e.target.closest("button")) { showAgent(ag.dataset.agent); const b = robots.get(ag.dataset.agent); if (b) goTo(b.g.position, 7); return; }
  const run = e.target.closest("[data-run]"); if (run) showRun(run.dataset.run);
});

// --- data ------------------------------------------------------------------------------------------
async function load() {
  try { AG = await api("/api/agents"); $("pMsg").textContent = ""; }
  catch (e) { $("pMsg").textContent = "Can't reach the World: " + e.message; return; }
  syncRobots();
  RUNS = await api("/api/runs").catch(() => RUNS); refreshIdeas();
  $("pStats").textContent = `${AG.length} agents · ${AG.filter(a => BUSY.has(a.live?.status)).length} busy`;
}
let es = null, refresh = null;
// two agents meet on the plaza to talk: they walk over, face each other, lines show as bubbles
function onChat(e) {
  const A = robots.get(e.a), B = robots.get(e.b); if (!A || !B) return;
  if (e.state === "start") {
    let h = 0; for (const ch of e.convo) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const ang = (h % 360) / 180 * Math.PI, c = new THREE.Vector3(Math.cos(ang) * 9.5, 0, Math.sin(ang) * 9.5);
    const side = new THREE.Vector3(-Math.sin(ang), 0, Math.cos(ang)).multiplyScalar(.85);
    A.meet = c.clone().add(side); B.meet = c.clone().sub(side); A.partner = B.agent.id; B.partner = A.agent.id;
  } else { for (const x of [A, B]) { x.meet = null; x.partner = null; } }
  for (const x of [A, B]) { x.hasTarget = false; x.wait = 0; x.path = []; }
}
function live() {
  if (es) return;
  es = new EventSource("/api/agents/stream");
  es.onmessage = m => {
    const e = JSON.parse(m.data); if (!e.ts) e.ts = Date.now() / 1000;
    if (["agent.status", "agent.tool", "task.state", "team.started", "run.finished"].includes(e.kind)) {
      feed.push(e); if (feed.length > 400) feed.shift();
    }
    if (e.kind === "agent.status") { const a = AG.find(x => x.id === e.agent); if (a) { a.live = { ...a.live, status: e.status, tool: e.tool }; const b = robots.get(a.id); if (b) { b.busy = BUSY.has(e.status); b.hasTarget = false; } } }
    if (e.kind === "agent.tool") { const a = AG.find(x => x.id === e.agent); if (a) a.live = { ...a.live, tool: e.tool }; }
    if (e.kind === "run.finished") { sendLetter(); }
    if (e.kind === "agent.chat") onChat(e);
    if (e.kind === "agent.say") { const b = robots.get(e.agent); if (b) b.say = { text: e.text, until: performance.now() + 9000 };
      if (sel.kind === "agent" && (sel.id === e.agent || sel.id === e.to)) showAgent(sel.id); }
    clearTimeout(refresh); refresh = setTimeout(async () => {
      await load();
      if (sel.kind === "brain") showBrain(); else if (sel.kind === "agent") showAgent(sel.id); else if (sel.kind === "run") showRun(sel.id);
    }, 400);
  };
}
window.Planet = {
  look: (x, z, d = 20) => goTo(new THREE.Vector3(x, 0, z), d),   // for checks from the console
  showAgent(id) { const b = robots.get(id); if (b) goTo(b.g.position.clone(), 14); showAgent(id); },
  async open() {
    await loadRobot().catch(() => null);   // the XTECH robot model (falls back to simple robots)
    init();
    [TEMPLATES, FACTORY_ROWS] = await Promise.all([api("/api/agents/templates").catch(() => ({})), api("/api/factory/rows").catch(() => [])]);
    await load(); live();
    // the brain remembers: the last few jobs' real events, oldest first
    const runs = await api("/api/runs").catch(() => []);
    const old = (await Promise.all(runs.slice(0, 4).map(r => api(`/api/runs/${r.id}/events`).catch(() => [])))).flat();
    old.sort((a, b) => a.ts - b.ts).forEach(e => { if (!feed.some(f => f.id === e.id && f.run === e.run)) feed.unshift(e); });
    feed.sort((a, b) => (a.ts || 0) - (b.ts || 0));
    showJobs();
    $("planetHome").addEventListener("click", goHome);
    $("pNight").addEventListener("click", () => { manualUntil = Date.now() + 3600e3; setNight(!night); });
    setInterval(clockTick, 15000);
    $("pGuide").addEventListener("click", showGuide);
$("pBed").addEventListener("click", showBedtime);
$("pBrain").addEventListener("click", () => { showBrain(); goTo(new THREE.Vector3(PLACES.brain.x, 0, PLACES.brain.z), 34); });
    $("pJobs").addEventListener("click", () => { showJobs(); goTo(new THREE.Vector3(0, 0, 0), 26); });
    setInterval(load, 15000);
  },
  resize,
};
