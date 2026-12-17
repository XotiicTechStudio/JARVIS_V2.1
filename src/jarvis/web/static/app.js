// J.A.R.V.I.S. command center. Talks to the local engine over one WebSocket using the same
// JSON messages as the Windows app. All text from the engine is shown with textContent (never
// as HTML), so nothing it says can inject markup.
"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// ---------------------------------------------------------------- engine connection
const pending = new Map();
const listeners = new Map();
let ws = null, seq = 0, online = false;

function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, []);
  listeners.get(event).push(fn);
}

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    if (!ws || ws.readyState !== 1) { reject(new Error("JARVIS isn't connected")); return; }
    const id = "w" + (++seq) + "-" + Math.random().toString(36).slice(2, 8);
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
    setTimeout(() => { if (pending.delete(id)) reject(new Error("no answer from JARVIS")); }, 120000);
  });
}

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onopen = () => { setOnline(true); refreshAll(); };
  ws.onclose = () => { setOnline(false); setTimeout(connect, 2000); };
  ws.onmessage = (m) => {
    let d;
    try { d = JSON.parse(m.data); } catch { return; }
    if (d.id && pending.has(d.id)) {
      const p = pending.get(d.id); pending.delete(d.id);
      if (d.error) p.reject(new Error(d.error.message || "error")); else p.resolve(d.result);
    } else if (d.event) {
      (listeners.get(d.event) || []).forEach((fn) => { try { fn(d.data || {}); } catch (e) { console.error(e); } });
    }
  };
}

function setOnline(v) {
  online = v;
  $("conn").className = "dot " + (v ? "on" : "off");
  $("conn-text").textContent = v ? "Online" : "Offline: reconnecting…";
}

function toast(text) {
  const t = $("toast");
  t.textContent = text; t.classList.remove("hidden");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 4500);
}

// ---------------------------------------------------------------- navigation
let page = "home";
// Mac app: the same page runs a second time as the small floating dock (?dock=1)
const DOCK = new URLSearchParams(location.search).get("dock") === "1";
if (DOCK) { document.documentElement.classList.add("dock-mode"); document.body.classList.add("dock-mode"); }
const nativeApi = () => (window.pywebview && window.pywebview.api) || null;
document.querySelectorAll("#nav button[data-page]").forEach((b) => b.addEventListener("click", () => show(b.dataset.page)));

function show(name) {
  page = name;
  document.querySelectorAll("#nav button[data-page]").forEach((b) => b.classList.toggle("active", b.dataset.page === name));
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("active", p.id === "page-" + name));
  ({ projects: loadProjects, chat: loadConversations, approvals: loadApprovals, memory: loadMemory, discord: loadDiscord,
     assistant: loadPersona, system: loadSystem, setup: loadSetup, nexora: loadNexora, whatsnew: loadWhatsNew })[name]?.();
}

// --- the assistant's name: J.A.R.V.I.S. unless the user chose another (Settings or first setup).
// With another name, every "JARVIS" / "J.A.R.V.I.S." shown on the page uses it instead.
const brand = { display: "J.A.R.V.I.S.", name: "JARVIS", observer: null };
const BRAND_WORD = /(^|[^\w\\/.-])JARVIS(?![\w\\/]| Files| Build| Code|\.exe)/g;
function brandSay(text) {
  if (brand.display === "J.A.R.V.I.S." || !text || text.indexOf("J") < 0) return text;
  if (text.indexOf("J.A.R.V.I.S. (") >= 0 || text.startsWith("Keep J.A.R.V.I.S.")) return text; // a choice label
  return text.split("J.A.R.V.I.S.").join(brand.display).replace(BRAND_WORD, (_m, pre) => pre + brand.name);
}
function brandWalk(root) {
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const t = brandSay(n.nodeValue);
    if (t !== n.nodeValue) n.nodeValue = t;
  }
  if (root.querySelectorAll) {
    root.querySelectorAll("[placeholder],[title]").forEach((el) => {
      for (const a of ["placeholder", "title"]) {
        const v = el.getAttribute(a);
        if (v && brandSay(v) !== v) el.setAttribute(a, brandSay(v));
      }
    });
  }
}
function loadBrand() {
  call("persona.get").then((r) => {
    const d = String((r.persona && r.persona.name) || "J.A.R.V.I.S.");
    brand.display = d;
    brand.name = /^([A-Za-z]\.)+[A-Za-z]?\.?$/.test(d) ? d.replace(/\./g, "").toUpperCase() : d;
    if (d === "J.A.R.V.I.S.") return;
    document.title = brandSay(document.title);
    brandWalk(document.body);
    if (!brand.observer) {
      brand.observer = new MutationObserver((list) => {
        for (const m of list) {
          if (m.type === "characterData") { const t = brandSay(m.target.nodeValue); if (t !== m.target.nodeValue) m.target.nodeValue = t; }
          m.addedNodes.forEach((n) => { if (n.nodeType === 3) { const t = brandSay(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; } else if (n.nodeType === 1) brandWalk(n); });
        }
      });
      brand.observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
  }).catch(() => {});
}
on("changed", (d) => { if (d && d.method === "persona.set") location.reload(); });

function refreshAll() {
  loadBrand();
  call("hello").then((h) => { $("version").textContent = "v" + h.version; document.title = brandSay(h.name); }).catch(() => {});
  call("metrics").then(showMetrics).catch(() => {});
  call("avatar.info").then(loadPhotoFace).catch(() => {});
  call("voice.status").then((v) => { showVoiceState(v.state, v.error); showMute(!!v.muted, false); showSound(!!v.speaker_muted); }).catch(() => {});
  call("approvals.pending").then((a) => setApprovalBadge(a.length)).catch(() => {});
  show(page);
  firstRunCheck();
}

// ---------------------------------------------------------------- reactor (canvas)
const R = {
  t: 0, level: 0, think: 0, wave: -1, flash: 0, state: "idle",
  env: [], envStep: 0.05, envStart: 0,
};
const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function drawReactor(cv, size, small) {
  const g = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== size * dpr) { cv.width = cv.height = size * dpr; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, size, size);
  const c = size / 2, s = size / 2 / 170, spin = R.t * (R.state === "thinking" ? 3.2 : R.state === "speaking" ? 1.7 : 0.8);
  const power = Math.min(1.2, (online ? 0.8 : 0.45) + 0.2 * R.level + 0.35 * R.flash + (R.state === "thinking" ? 0.12 : 0));
  const col = (a) => `rgba(232,16,44,${Math.max(0, Math.min(1, a * power))})`;
  const arc = (r, a0, sweep, w, a) => { g.beginPath(); g.strokeStyle = col(a); g.lineWidth = w; g.arc(c, c, r, a0 * Math.PI / 180, (a0 + sweep) * Math.PI / 180); g.stroke(); };

  // halo
  const halo = g.createRadialGradient(c, c, 0, c, c, 170 * s);
  halo.addColorStop(0, col(0.42)); halo.addColorStop(0.55, col(0.12)); halo.addColorStop(1, "rgba(232,16,44,0)");
  g.fillStyle = halo; g.beginPath(); g.arc(c, c, 170 * s, 0, 7); g.fill();
  if (small) { // tiny brand mark: core + one ring
    arc(124 * s, -spin * 14, 300, 18 * s, 0.9);
  } else {
    // tick ring that grows inward with his real voice
    for (let i = 0; i < 90; i++) {
      const a = (i * 4 + spin * 6) * Math.PI / 180, major = i % 5 === 0;
      const jag = 0.55 + 0.45 * Math.abs(Math.sin(i * 1.7 + R.t * 9) * Math.cos(i * 0.6 - R.t * 5));
      const v = R.level * jag * 22, r1 = ((major ? 148 : 152) - v) * s, r2 = (160 + v * 0.25) * s;
      g.beginPath(); g.strokeStyle = col((major ? 0.7 : 0.3) + R.level * 0.5 * jag); g.lineWidth = Math.max(1, 1.4 * s);
      g.moveTo(c + r1 * Math.cos(a), c + r1 * Math.sin(a)); g.lineTo(c + r2 * Math.cos(a), c + r2 * Math.sin(a)); g.stroke();
    }
    arc(140 * s, 0, 360, Math.max(0.8, s), 0.35);
    if (R.think > 0.01) { // scanning sweep while thinking
      const head = (R.t * 260) % 360;
      for (let k = 0; k < 8; k++) arc(144 * s, head - k * 7 - 7, 7, Math.max(1.5, (4 - k * 0.35) * s), R.think * (1 - k / 8));
      arc(102 * s, -(R.t * 170) % 360, 50, Math.max(1, 2 * s), R.think * 0.6);
    }
    if (R.wave >= 0 && R.wave < 1) { // wake-up shockwave
      g.beginPath(); g.strokeStyle = col((1 - R.wave) * 0.9); g.lineWidth = Math.max(1.5, (6 - 4 * R.wave) * s);
      g.arc(c, c, (54 + R.wave * 116) * s, 0, 7); g.stroke();
    }
    for (let k = 0; k < 3; k++) arc(124 * s, k * 120 - spin * 14, 70, Math.max(2, 7 * s), 0.95);
    for (let k = 0; k < 6; k++) arc(110 * s, k * 60 + spin * 22, 34, Math.max(1, 3 * s), 0.5);
    g.setLineDash([3, 4]); arc(96 * s, 0, 360, Math.max(0.8, 1.3 * s), 0.55); g.setLineDash([]);
    for (let i = 0; i < 10; i++) { // coils
      const a = (i * 36 + spin * 9) * Math.PI / 180;
      g.save(); g.translate(c, c); g.rotate(a);
      g.fillStyle = col(0.18); g.strokeStyle = col(0.95); g.lineWidth = Math.max(1, 1.8 * s);
      g.beginPath(); g.roundRect(64 * s, -8 * s, 18 * s, 16 * s, 2.5 * s); g.fill(); g.stroke(); g.restore();
    }
    for (let i = 0; i < 48; i++) { // iris spokes
      const a = (i * 7.5 - spin * 4) * Math.PI / 180, r1 = 40 * s, r2 = (i % 2 ? 51 : 56) * s;
      g.beginPath(); g.strokeStyle = col(0.85); g.lineWidth = Math.max(1, 2.2 * s);
      g.moveTo(c + r1 * Math.cos(a), c + r1 * Math.sin(a)); g.lineTo(c + r2 * Math.cos(a), c + r2 * Math.sin(a)); g.stroke();
    }
    for (let i = 0; i < 14; i++) { // orbiting sparks
      const sp = (i % 2 ? -1 : 1) * (12 + i * 2.3), rr = [116, 132, 150][i % 3] * s;
      const a = (i * 51.4 + spin * sp) * Math.PI / 180, tw = 0.35 + 0.65 * Math.abs(Math.sin(R.t * (1.3 + i * 0.21) + i));
      g.fillStyle = col(Math.min(1, tw * (0.6 + R.level + R.think)));
      g.beginPath(); g.arc(c + rr * Math.cos(a), c + rr * Math.sin(a), (2.2 + tw * 2 + R.level * 2.5) * s, 0, 7); g.fill();
    }
    arc(132 * s, 0, 360, Math.max(1.5, 4 * s), 0.9);
  }
  // core
  const pulse = calm ? 1 : 0.86 + 0.14 * Math.sin(R.t * 2.4);
  const cr = (54 + R.level * 10) * s;
  const core = g.createRadialGradient(c, c, 0, c, c, cr);
  core.addColorStop(0, "rgba(255,255,255,1)"); core.addColorStop(0.3, `rgba(255,190,200,${0.9 * pulse})`);
  core.addColorStop(0.6, col(0.75 * pulse)); core.addColorStop(1, "rgba(232,16,44,0)");
  g.fillStyle = core; g.beginPath(); g.arc(c, c, cr, 0, 7); g.fill();
}

// Reactor or talking face on Home (remembered in this browser)
const VIEW_KEY = DOCK ? "jarvis.dockview" : "jarvis.view";
// the dock shows his hologram by default, like the Windows dock
let view = (localStorage.getItem(VIEW_KEY) || (DOCK ? "face" : "reactor")) === "face" ? "face" : "reactor";
function setView(v) {
  view = v === "face" ? "face" : "reactor";
  localStorage.setItem(VIEW_KEY, view);
  document.querySelectorAll(".view-switch button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
}
document.querySelectorAll(".view-switch button").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
setView(view);

let last = 0;
function frame(now) {
  const dt = last ? Math.min(0.1, (now - last) / 1000) : 0; last = now;
  if (!calm) R.t += dt;
  const idx = Math.floor((R.t - R.envStart) / R.envStep);
  const target = idx >= 0 && idx < R.env.length ? R.env[idx] : 0;
  R.level += (target - R.level) * Math.min(1, dt * (target > R.level ? 25 : 8));
  R.think += ((R.state === "thinking" ? 1 : 0) - R.think) * Math.min(1, dt * 4);
  R.flash = Math.max(0, R.flash - dt * 1.4);
  if (R.wave >= 0) { R.wave += dt * 1.1; if (R.wave >= 1) R.wave = -1; }
  if (page === "home") {
    const cv = $("reactor"), size = cv.clientWidth || 520;
    if (view === "face" && PF.img) drawPhotoAvatar(cv, size, R, online, dt);
    else if (view === "face") drawAvatar(cv, size, R, online, dt);
    else drawReactor(cv, size, false);
  } else if (page === "live") {  // his face as the stream's facecam, talking with his real voice
    const cam = $("lv-cam");
    if (PF.img) drawPhotoAvatar(cam, 150, R, online, dt); else drawAvatar(cam, 150, R, online, dt);
  }
  drawReactor($("brand-reactor"), 28, true);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

on("voice.level", (d) => { R.env = d.env || []; R.envStep = d.step || 0.05; R.envStart = R.t; });
on("voice.state", (d) => showVoiceState(d.state, d.error));
on("presence", (d) => { if (["thinking", "working", "delegating"].includes(d.state) && R.state === "idle") R.state = "thinking"; });

const STATE_TEXT = { listening: "Listening for his name", awake: "Yes?", hearing: "Hearing you…", follow: "Still listening…",
  thinking: "Thinking…", speaking: "Speaking", off: "Voice off", error: "Microphone problem" };
function showVoiceState(state, error) {
  if (!state) return;
  if (state === "awake" && R.state !== "awake") { R.flash = 1; R.wave = 0; }
  R.state = state;
  $("voice-state").textContent = "voice: " + (STATE_TEXT[state] || state);
  const line = state === "error" && error ? "Microphone problem: " + error : STATE_TEXT[state] || "";
  $("status-line").textContent = line;
}

$("reactor").addEventListener("click", () => call("voice.listen").catch((e) => toast(e.message)));
// dock ring: opens a page in the main window (through the Mac app); the dock itself stays small
document.querySelectorAll("#dock-ring button[data-open]").forEach((b) => b.addEventListener("click", () => {
  const api = nativeApi();
  if (api) api.open_page(b.dataset.open); else show(b.dataset.open);
}));
$("dock-hide").addEventListener("click", () => { const api = nativeApi(); if (api) api.hide_dock(); });
$("btn-dock").addEventListener("click", () => { const api = nativeApi(); if (api) api.show_dock(); });
window.addEventListener("pywebviewready", () => { if (!DOCK) $("btn-dock").classList.remove("hidden"); });
$("btn-listen").addEventListener("click", () => call("voice.listen").catch((e) => toast(e.message)));
$("btn-mute").addEventListener("click", () => call("voice.mute").catch((e) => toast(e.message)));
function showMute(muted, say = true) {
  $("btn-mute").classList.toggle("lit", muted);
  $("btn-mute").textContent = muted ? "Unmute" : "Mute";
  if (say) $("status-line").textContent = muted ? "Mic muted: I only hear Discord" : "Mic on";
}
on("voice.mute", (d) => showMute(!!d.muted));
function showSound(off) {
  $("btn-sound").classList.toggle("lit", off);
  $("btn-sound").textContent = off ? "Sound off" : "Sound on";
}
$("btn-sound").addEventListener("click", () => call("voice.speaker_mute")
  .then((v) => { showSound(!!v.speaker_muted); toast(v.speaker_muted ? "His voice is muted on this computer" : "His voice is on"); })
  .catch((e) => toast(e.message)));
on("voice.heard", (d) => { $("status-line").textContent = "“" + (d.text || "") + "”"; });
// his face shows a feeling from what he is saying (chat or voice), read as it streams
let feelText = "";
function feel(text, done) {
  feelText = (feelText + (text || "")).slice(-400);
  if (typeof pmFeel === "function" && (done || /[.!?]\s*$/.test(feelText))) { pmFeel(feelText); feelText = ""; }
}
on("voice.chunk", (d) => feel(d.text));
on("voice.done", () => feel("", true));

// ---------------------------------------------------------------- home
function pct(v) { return typeof v === "number" ? Math.round(v) + "%" : "–"; }
function showMetrics(m) {
  for (const k of ["cpu", "ram", "gpu", "vram"]) {
    $("g-" + k).textContent = pct(m[k]);
    $("b-" + k).style.width = (typeof m[k] === "number" ? Math.min(100, m[k]) : 0) + "%";
  }
}
on("metrics", showMetrics);
on("boot", (d) => {
  const li = el("li", d.ok === false ? "bad" : "", d.text || d.step);
  $("boot").appendChild(li);
});

$("quick").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("quick-text").value.trim();
  if (!text) return;
  $("quick-text").value = "";
  $("quick-answer").textContent = "…";
  try {
    if (!currentChat) currentChat = chatId(await call("chat.new"));
    await sendChat(currentChat, text, $("quick-answer"));
  } catch (err) { $("quick-answer").textContent = err.message; }
});

// ---------------------------------------------------------------- chat
let currentChat = null;
const streams = new Map(); // request id -> {node, text}

async function loadConversations() {
  try {
    const list = await call("chat.conversations");
    const ul = $("conversations"); ul.textContent = "";
    for (const c of list) {
      const li = el("li", c.id === currentChat ? "active" : "", c.title || "Conversation");
      li.addEventListener("click", () => openChat(c.id));
      ul.appendChild(li);
    }
    if (!currentChat && list.length) openChat(list[0].id);
  } catch (e) { toast(e.message); }
}

async function openChat(id) {
  currentChat = id;
  document.querySelectorAll("#conversations li").forEach((li) => li.classList.remove("active"));
  const box = $("messages"); box.textContent = "";
  try {
    const msgs = await call("chat.messages", { conversation_id: id });
    for (const m of msgs) if (m.role === "user" || m.role === "assistant") box.appendChild(el("div", "msg " + m.role, m.content || ""));
    box.scrollTop = box.scrollHeight;
    loadConversationsQuiet();
  } catch (e) { toast(e.message); }
}

async function loadConversationsQuiet() {
  const list = await call("chat.conversations").catch(() => []);
  const ul = $("conversations"); ul.textContent = "";
  for (const c of list) {
    const li = el("li", c.id === currentChat ? "active" : "", c.title || "Conversation");
    li.addEventListener("click", () => openChat(c.id));
    ul.appendChild(li);
  }
}

function sendChat(cid, text, node) {
  return new Promise((resolve, reject) => {
    const id = "w" + (++seq) + "-" + Math.random().toString(36).slice(2, 8);
    streams.set(id, { node, text: "", resolve });
    pending.set(id, { resolve: () => {}, reject: (e) => { streams.delete(id); reject(e); } });
    ws.send(JSON.stringify({ id, method: "chat.send", params: { conversation_id: cid, text } }));
  });
}
on("chat.chunk", (d) => {
  const s = streams.get(d.request); if (!s) return;
  s.text += d.text || ""; s.node.textContent = s.text; feel(d.text);
  const box = $("messages"); box.scrollTop = box.scrollHeight;
});
on("chat.tool", (d) => {
  const s = streams.get(d.request); if (!s || !s.node.parentElement || s.node.parentElement.id !== "messages") return;
  s.node.parentElement.insertBefore(el("div", "msg tool", "⚙ " + (d.name || d.tool || "working")), s.node);
});
for (const ev of ["chat.done", "chat.error"]) on(ev, (d) => {
  feel("", true);
  const s = streams.get(d.request); if (!s) return;
  if (ev === "chat.error") s.node.textContent = (s.text ? s.text + "\n\n" : "") + "Error: " + (d.message || "");
  streams.delete(d.request); s.resolve();
});

$("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("chat-text").value.trim();
  if (!text) return;
  $("chat-text").value = "";
  try {
    if (!currentChat) currentChat = chatId(await call("chat.new"));
    const box = $("messages");
    box.appendChild(el("div", "msg user", text));
    const answer = el("div", "msg assistant", "…"); box.appendChild(answer);
    box.scrollTop = box.scrollHeight;
    await sendChat(currentChat, text, answer);
    loadConversationsQuiet();
  } catch (err) { toast(err.message); }
});
$("chat-text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chat-form").requestSubmit(); }
});
$("new-chat").addEventListener("click", async () => {
  try { currentChat = chatId(await call("chat.new")); await loadConversations(); openChat(currentChat); } catch (e) { toast(e.message); }
});

// ---------------------------------------------------------------- approvals
function setApprovalBadge(n) { const b = $("badge-approvals"); b.textContent = n; b.classList.toggle("hidden", !n); }
on("approvals", (d) => { setApprovalBadge(d.pending || 0); if (page === "approvals") loadApprovals(); });
on("approval.needed", (d) => { toast("Needs your OK: " + (d.summary || "")); });

async function loadApprovals() {
  const box = $("approvals"); box.textContent = "";
  try {
    const list = await call("approvals.pending");
    setApprovalBadge(list.length);
    if (!list.length) { box.appendChild(el("p", "muted", "Nothing waiting.")); return; }
    for (const a of list) {
      const card = el("div", "approval");
      card.appendChild(el("div", "risk", (a.risk || "") + " risk · " + (a.requester || "")));
      card.appendChild(el("div", "", a.summary || a.action));
      const pre = el("pre", "muted", JSON.stringify(a.details || {}, null, 2)); pre.style.whiteSpace = "pre-wrap"; card.appendChild(pre);
      const row = el("div", "row");
      const yes = el("button", "", "Approve"), no = el("button", "deny", "Deny");
      yes.onclick = () => decide(a.id, true); no.onclick = () => decide(a.id, false);
      row.append(yes, no); card.appendChild(row); box.appendChild(card);
    }
  } catch (e) { box.appendChild(el("p", "muted", e.message)); }
}
async function decide(id, approve) {
  try { await call("approvals.decide", { approval_id: id, approve }); } catch (e) { toast(e.message); }
  loadApprovals();
}

// ---------------------------------------------------------------- memory
let memTimer = 0;
$("mem-search").addEventListener("input", () => { clearTimeout(memTimer); memTimer = setTimeout(loadMemory, 250); });
async function loadMemory() {
  const ul = $("memories"); ul.textContent = "";
  try {
    const list = await call("memory.search", { query: $("mem-search").value.trim() });
    if (!list.length) ul.appendChild(el("li", "muted", "Nothing found."));
    for (const m of list) {
      const li = el("li");
      li.appendChild(el("span", "", (m.pinned ? "📌 " : "") + m.text));
      li.appendChild(el("small", "muted", m.kind || ""));
      const del = el("button", "small deny", "Delete");
      del.onclick = async () => { try { await call("memory.delete", { id: m.id }); loadMemory(); } catch (e) { toast(e.message); } };
      li.appendChild(del); ul.appendChild(li);
    }
  } catch (e) { ul.appendChild(el("li", "muted", e.message)); }
}
$("mem-add").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("mem-text").value.trim(); if (!text) return;
  try { await call("memory.add", { text }); $("mem-text").value = ""; loadMemory(); } catch (err) { toast(err.message); }
});

// ---------------------------------------------------------------- discord (the bot's control panel)
const feed = [];
let feedKind = "all";
on("discord.activity", (d) => { feed.push(d); if (feed.length > 300) feed.shift(); if (page === "discord") drawFeed(); });
on("discord.bot", (s) => { if (page === "discord") showBot(s); });
on("changed", (d) => { if (page === "discord" && d && d.method === "chat.set_style") loadMode(); });

async function loadDiscordServer() {
  try { showServer(await call("discord.server")); } catch { /* engine offline */ }
}
function showServer(r) {
  if (!r || typeof r !== "object") return;
  const calls = $("d-calls"); calls.textContent = "";
  if (!r.running) calls.appendChild(el("li", "muted", "The bot isn't running."));
  else if (!(r.calls || []).length) calls.appendChild(el("li", "muted", "Nobody is in a voice channel."));
  for (const c of r.calls || []) {
    const li = el("li", "", `${c.guild} · ${c.name}: ${(c.people || []).join(", ")} `);
    if (c.here) li.appendChild(el("b", "", "(he's here)"));
    else {
      const b = el("button", "mini", "Join");
      b.addEventListener("click", () => botDo("discord.join", { channel_id: String(c.id) }, "Joining " + c.name + "…").then(loadDiscordServer));
      li.appendChild(b);
    }
    calls.appendChild(li);
  }
  const sv = $("d-servers"); sv.textContent = "";
  if (!(r.servers || []).length) sv.appendChild(el("li", "muted", r.running ? "The bot isn't in any server yet." : "Start the bot to see its servers."));
  for (const g of r.servers || []) {
    const li = el("li"), lab = el("label", "check"), box = el("input");
    box.type = "checkbox"; box.checked = (r.settings.servers || []).map(String).includes(String(g.id));
    box.addEventListener("change", () => {
      const ids = new Set((r.settings.servers || []).map(String));
      box.checked ? ids.add(String(g.id)) : ids.delete(String(g.id));
      setServer({ servers: [...ids] });
    });
    lab.append(box, ` ${g.name} (${g.members} members${g.owner_here ? ", you're there" : ""})`);
    li.appendChild(lab); sv.appendChild(li);
  }
  const inv = $("d-invite"); inv.hidden = !r.invite; if (r.invite) inv.href = r.invite;
  const fl = $("d-flags"); fl.textContent = "";
  for (const f of r.flags || []) {
    const li = el("li"), lab = el("label", "check"), box = el("input");
    box.type = "checkbox"; box.checked = r.settings[f.key] !== false;
    box.addEventListener("change", () => setServer({ [f.key]: box.checked }));
    lab.append(box, " " + f.label); li.appendChild(lab); fl.appendChild(li);
  }
  const ch = $("d-channels"); ch.textContent = "";
  const text = (r.channels || []).filter((c) => !c.voice);
  if (!text.length) ch.appendChild(el("p", "muted", r.running ? "No text channels he can see." : "Start the bot to pick channels."));
  let group = "";
  for (const c of text.sort((x, y) => (x.guild + x.category).localeCompare(y.guild + y.category) || x.position - y.position)) {
    const g = `${c.guild}${c.category ? " · " + c.category : ""}`;
    if (g !== group) { group = g; ch.appendChild(el("h4", "sub", g)); }
    const row = el("div", "row"), seg = el("div", "seg small");
    for (const [m, label] of [["talk", "Talk"], ["asked", "When asked"], ["never", "Never"]]) {
      const b = el("button", c.mode === m ? "active" : "", label); b.type = "button";
      b.addEventListener("click", () => setServer({ channels: { [String(c.id)]: m } }));
      seg.appendChild(b);
    }
    row.append(el("span", "", "#" + c.name), seg); ch.appendChild(row);
  }
}
async function setServer(change) {
  try { showServer(await call("discord.server_set", { settings: change })); } catch (e) { toast(e.message); }
}
$("d-auto").addEventListener("click", async () => {
  try { showServer(await call("discord.auto_setup")); toast("Set up: he talks in chat channels and stays out of rules/announcements."); } catch (e) { toast(e.message); }
});
$("d-name").addEventListener("change", (e) => botDo("discord.name_trigger", { on: e.target.checked }, e.target.checked ? "He reconnects and answers messages that say jarvis." : "Off."));

async function loadDiscord() {
  loadDiscordServer();
  try {
    const r = await call("discord.activity");
    feed.length = 0; feed.push(...(r.items || []));
    drawFeed(r.counts || {});
  } catch (e) { toast(e.message); }
  loadDiscordStatus();
  loadMode();
}
const counts = {};
function drawFeed(c) {
  if (c) Object.assign(counts, c);
  const ul = $("discord-feed"); ul.textContent = "";
  const lastThinking = {};
  feed.forEach((i) => { lastThinking[i.kind] = i; });
  const shown = [...feed].reverse().filter((i) => feedKind === "all" || i.kind === feedKind).slice(0, 150);
  if (!shown.length) ul.appendChild(el("li", "empty muted", "Nothing yet. When someone talks to the bot, it shows up here."));
  for (const i of shown) {
    if (i.step === "thinking" && lastThinking[i.kind] !== i) continue;
    const li = el("li", (i.step || "") + " k-" + (i.kind || ""));
    const when = new Date((i.ts || 0) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const head = el("div", "feed-head");
    head.append(el("span", "tag", { text: "TEXT", friend: "AI FRIEND", call: "CALL" }[i.kind] || i.kind),
      el("b", "", i.who || ""), el("span", "muted", i.where || ""), el("time", "muted", when));
    li.appendChild(head);
    if (i.step === "thinking") li.appendChild(el("div", "thinking", "thinking…"));
    else if (i.text) li.appendChild(el("div", "text", i.text));
    ul.appendChild(li);
  }
  drawCounts();
}
document.querySelectorAll("#feed-filter button").forEach((b) => b.addEventListener("click", () => {
  feedKind = b.dataset.kind;
  document.querySelectorAll("#feed-filter button").forEach((x) => x.classList.toggle("active", x === b));
  drawFeed();
}));

let botState = {};
function drawCounts() {
  const n = (k) => counts[k] || 0;
  const tiles = [["Text chats", `${n("text_in")} in · ${n("text_out")} out`],
    ["Voice call", `${n("call_in")} in · ${n("call_out")} out`],
    ["AI friend", `${n("friend_in")} in · ${n("friend_out")} out`],
    ["People in call", String((botState.people || []).length)]];
  const box = $("discord-stats"); box.textContent = "";
  for (const [k, v] of tiles) { const t = el("div", "stat"); t.append(el("span", "", k), el("b", "", v)); box.appendChild(t); }
}

async function loadDiscordStatus() {
  try { showBot(await call("discord.status")); } catch (e) { toast(e.message); }
}
async function ignoreUser(m, on) {
  if (on && !confirm(`Ignore ${m.name}? He won't hear or answer them until you unignore them.`)) return;
  try { showBot(await call("discord.ignore", { id: m.id, name: m.name, on })); } catch (e) { toast(e.message); }
}
function showBot(s) {
  if (!s || typeof s !== "object") return;
  botState = { ...botState, ...s };
  s = botState;
  const names = { "in-call": "In a call", online: "Online", connecting: "Connecting…", error: "Problem" };
  $("bot-state").textContent = names[s.state] || (s.configured ? "Off" : "Not set up");
  $("bot-orb").className = "bot-orb " + ({ "in-call": "call", online: "on", connecting: "wait", error: "bad" }[s.state] || "off");
  $("bot-line").textContent = s.state === "error" ? (s.error || "Something went wrong") :
    s.state === "in-call" ? `${s.bot} · ${s.channel}` :
    s.state === "online" ? `${s.bot} · press Join my call to bring him in` :
    s.configured ? "Starting, or stopped. Save the setup again to restart it." : "Add the bot token below to switch it on.";
  const live = s.state === "online" || s.state === "in-call";
  $("d-join").disabled = !live || s.state === "in-call";
  $("d-leave").disabled = s.state !== "in-call";
  $("d-stop").disabled = s.state !== "in-call";
  $("d-mute").textContent = s.muted ? "Unmute in Discord" : "Mute in Discord";
  $("d-mute").classList.toggle("lit", !!s.muted);
  $("d-test").checked = !!s.test_mode;
  $("d-name").checked = !!s.name_trigger;
  if (document.activeElement !== $("d-owner")) $("d-owner").value = s.owner_id || "";
  if (s.friend && document.activeElement !== $("d-friend-id")) { $("d-friend-id").value = s.friend.id || ""; $("d-friend-name").value = s.friend.name || ""; }
  $("d-friend-note").textContent = s.friend_chat ? "Chatting with your AI friend right now." :
    s.friend ? `Saved: ${s.friend.name}. Use /jarvis-friend in Discord to start them talking.` : "Then use /jarvis-friend in Discord to start them talking.";
  const ppl = $("d-people"); ppl.textContent = "";
  if (s.state !== "in-call") ppl.appendChild(el("li", "muted", "Not in a call."));
  else if (!(s.people || []).length) ppl.appendChild(el("li", "muted", "Nobody else here yet."));
  for (const p of s.people || []) ppl.appendChild(el("li", "chip", p));
  // everyone but you gets an Ignore button (ids stay text: Discord ids are too big for numbers)
  for (const m of s.members || []) {
    const li = el("li", "chip"), b = el("button", "mini", "Ignore " + m.name);
    b.addEventListener("click", () => ignoreUser(m, true));
    li.appendChild(b); ppl.appendChild(li);
  }
  const ign = $("d-ignored"); ign.textContent = "";
  if (!(s.ignored || []).length) ign.appendChild(el("li", "muted", "Nobody."));
  for (const m of s.ignored || []) {
    const li = el("li", "chip", m.name + " "), b = el("button", "mini", "Unignore");
    b.addEventListener("click", () => ignoreUser(m, false));
    li.appendChild(b); ign.appendChild(li);
  }
  const heard = $("d-heard"); heard.textContent = "";
  const h = (s.heard || []).slice(-6).reverse();
  if (!h.length) heard.appendChild(el("li", "muted", "Nothing heard in this call."));
  for (const line of h) heard.appendChild(el("li", "", line));
  drawCounts();
}
async function botDo(method, params = {}, ok = "") {
  try { showBot(await call(method, params)); if (ok) toast(ok); } catch (e) { toast(e.message); }
}
$("d-join").addEventListener("click", () => botDo("discord.join", {}, "Joining your call…"));
$("d-leave").addEventListener("click", () => botDo("discord.leave", {}, "Left the call. Nothing from it is kept."));
$("d-stop").addEventListener("click", () => botDo("discord.stop"));
$("d-mute").addEventListener("click", () => botDo("discord.mute"));
$("d-test").addEventListener("change", (e) => botDo("discord.test_mode", { on: e.target.checked }));

async function loadMode() {
  try { showMode((await call("discord.mode")).mode); } catch { /* engine offline */ }
}
function showMode(mode) {
  document.querySelectorAll("#d-mode button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
}
document.querySelectorAll("#d-mode button").forEach((b) => b.addEventListener("click", async () => {
  try { const r = await call("discord.mode", { mode: b.dataset.mode }); showMode(r.mode); toast(r.message); } catch (e) { toast(e.message); }
}));

$("d-setup").addEventListener("submit", async (e) => {
  e.preventDefault();
  const token = $("d-token").value.trim(), owner = $("d-owner").value.trim();
  if (!token && !owner) { toast("Type the bot token or your user ID first."); return; }
  if (owner && !/^\d{15,21}$/.test(owner)) { toast("Your Discord user ID is a 15-21 digit number."); return; }
  $("d-setup-note").textContent = "Saving…";
  try {
    showBot(await call("discord.configure", { token, owner_id: owner }));
    $("d-token").value = "";
    $("d-setup-note").textContent = "Saved. The bot is restarting.";
  } catch (err) { $("d-setup-note").textContent = "Not saved: " + err.message; }
});
$("d-remove").addEventListener("click", async () => {
  if (!confirm("Remove the bot token and your user ID from JARVIS? The bot goes offline.")) return;
  try { showBot(await call("discord.configure", { clear: true })); toast("Bot removed."); } catch (e) { toast(e.message); }
});
$("d-friend").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("d-friend-id").value.trim();
  if (!/^\d{15,21}$/.test(id)) { toast("The bot's ID is a 15-21 digit number (right-click it → Copy User ID)."); return; }
  try { const r = await call("discord.friend", { id, name: $("d-friend-name").value.trim() }); showBot({ friend: r.friend }); toast("AI friend saved."); }
  catch (err) { toast(err.message); }
});
$("d-friend-clear").addEventListener("click", async () => {
  try { await call("discord.friend", { id: "" }); $("d-friend-id").value = ""; $("d-friend-name").value = ""; botState.friend = null; showBot({}); toast("AI friend cleared."); }
  catch (e) { toast(e.message); }
});
$("d-forget").addEventListener("click", async () => {
  if (!confirm("Delete everything from Discord now: calls, what the bot heard and all text chats? This can't be undone.")) return;
  try { const r = await call("discord.forget"); feed.length = 0; Object.keys(counts).forEach((k) => delete counts[k]); drawFeed(); toast(r.message); }
  catch (e) { toast(e.message); }
});

// ---------------------------------------------------------------- setup guide (first run)
// Ollama, an AI brain and the voice files. Nothing downloads without the user's click (and a
// confirm with the size); Ollama itself is installed by the user from its official page.
let setupInfo = null, setupAutoShown = false;
async function setupState() {
  const [scan, voice] = await Promise.all([call("setup.scan"), call("voice.status").catch(() => ({}))]);
  const files = voice.files || {};
  const voiceOk = ["tts", "wake", "stt"].every((g) => files[g]);
  const brainOk = (scan.installed || []).length > 0;
  return { scan, voiceOk, brainOk, ollamaOk: !!(scan.ollama && scan.ollama.online) };
}
async function firstRunCheck() {
  if (DOCK) return;
  try {
    const st = await setupState();
    const needed = !(st.ollamaOk && st.brainOk && st.voiceOk);
    $("badge-setup").classList.toggle("hidden", !needed);
    if (needed && !setupAutoShown && page === "home") { setupAutoShown = true; show("setup"); }
  } catch { /* engine still starting */ }
}
function mark(id, ok) { $(id).textContent = ok ? "✓ Ready" : ""; $(id).classList.toggle("on", ok); }
async function loadSetup() {
  let st;
  try { st = await setupState(); } catch (e) { toast(e.message); return; }
  setupInfo = st;
  const o = st.scan.ollama || {};
  mark("ok-ollama", st.ollamaOk);
  $("ollama-text").textContent = st.ollamaOk ? `Running (version ${o.version || "?"}).` :
    o.installed ? "Installed but not running. Press Start Ollama." :
    "Not installed yet. Press Get Ollama: its official download page opens. Install it, open it once, then press Check again.";
  $("s-get-ollama").classList.toggle("hidden", !!o.installed);
  $("s-start-ollama").classList.toggle("hidden", !o.installed || st.ollamaOk);
  const best = st.scan.best;
  mark("ok-brain", st.brainOk);
  $("s-pull").disabled = !st.ollamaOk || pulling;
  if (st.brainOk) {
    $("brain-text").textContent = "Installed: " + st.scan.installed.join(", ");
    $("s-pull").classList.add("hidden");
  } else if (!st.ollamaOk) {
    $("brain-text").textContent = "Do step 1 first.";
  } else if (best) {
    $("brain-text").textContent = `Recommended for this computer: ${best.name} (about ${best.size_gb} GB). ${best.note || ""}`;
    $("s-pull").textContent = `Download ${best.name}`; $("s-pull").classList.remove("hidden");
  } else {
    $("brain-text").textContent = "No model fits this computer well. qwen2.5:3b is the smallest good one.";
  }
  mark("ok-voice", st.voiceOk);
  $("voice-text").textContent = st.voiceOk ? "All voice files are here." : "Not downloaded yet.";
  $("s-voice").classList.toggle("hidden", st.voiceOk);
  $("s-voice").disabled = voiceLoading;
  const all = st.ollamaOk && st.brainOk && st.voiceOk;
  $("setup-done").classList.toggle("hidden", !all);
  $("badge-setup").classList.toggle("hidden", all);
}
$("s-recheck").addEventListener("click", loadSetup);
$("s-home").addEventListener("click", () => show("home"));
$("s-get-ollama").addEventListener("click", async () => {
  try {
    const r = await call("setup.get_ollama");
    const linux = String(r.platform || "").startsWith("linux");
    $("ollama-linux").classList.toggle("hidden", !linux);
    $("ollama-cmd").textContent = r.linux_command || "";
    toast("Ollama's download page is open in your browser.");
  } catch (e) { toast(e.message); }
});
$("s-start-ollama").addEventListener("click", async () => {
  try { await call("ollama.start"); toast("Starting Ollama…"); setTimeout(loadSetup, 4000); } catch (e) { toast(e.message); }
});
let pulling = false, voiceLoading = false;
const progress = (bar, pct, box, f, label) => {
  $(box).classList.remove("hidden");
  $(bar).style.width = Math.round((f || 0) * 100) + "%";
  $(pct).textContent = label;
};
$("s-pull").addEventListener("click", async () => {
  const best = setupInfo && setupInfo.scan.best; if (!best) return;
  if (!confirm(`Download ${best.name}? It is about ${best.size_gb} GB and goes in Ollama's models folder.`)) return;
  try { pulling = true; $("s-pull").disabled = true; await call("models.pull", { name: best.name }); progress("brain-bar", "brain-pct", "brain-prog", 0, "Starting…"); }
  catch (e) { pulling = false; $("s-pull").disabled = false; toast(e.message); }
});
on("pull.progress", (d) => { if (pulling) progress("brain-bar", "brain-pct", "brain-prog", d.fraction, (d.status || "") + (d.fraction ? ` ${Math.round(d.fraction * 100)}%` : "")); });
on("pull.done", async (d) => {
  if (!pulling) return;
  pulling = false; progress("brain-bar", "brain-pct", "brain-prog", 1, "Done");
  try { await call("models.set", { name: d.name }); } catch { /* it may already be chosen */ }
  loadSetup(); firstRunCheck();
});
on("pull.error", (d) => { if (pulling) { pulling = false; $("brain-pct").textContent = "Failed: " + (d.message || ""); loadSetup(); } });
$("s-voice").addEventListener("click", async () => {
  if (!confirm("Download the voice files (about 200 MB)?")) return;
  try {
    voiceLoading = true; $("s-voice").disabled = true;
    const r = await call("voice.download");
    if (r && r.started === false) { voiceLoading = false; loadSetup(); return; }
    progress("voice-bar", "voice-pct", "voice-prog", 0, "Starting…");
  } catch (e) { voiceLoading = false; $("s-voice").disabled = false; toast(e.message); }
});
on("voice.download", (d) => {
  if (!voiceLoading) return;
  if (d.error) { voiceLoading = false; $("voice-pct").textContent = "Failed: " + d.error; loadSetup(); return; }
  if (d.finished) { voiceLoading = false; progress("voice-bar", "voice-pct", "voice-prog", 1, "Done"); loadSetup(); firstRunCheck(); return; }
  const f = d.total ? d.done / d.total : 0;
  progress("voice-bar", "voice-pct", "voice-prog", f, `${d.file || ""} ${Math.round(f * 100)}%`);
});

// ---------------------------------------------------------------- assistant (persona)
let personaData = null;
async function loadPersona() {
  try {
    personaData = await call("persona.get");
    const p = personaData.persona;
    const tpl = $("p-template"); tpl.textContent = "";
    tpl.appendChild(el("option", "", "Custom")).value = "custom";
    for (const [k, t] of Object.entries(personaData.templates || {})) {
      const o = el("option", "", t.label || t.name || k); o.value = k; tpl.appendChild(o);
    }
    tpl.value = p.template in (personaData.templates || {}) ? p.template : "custom";
    $("p-name").value = p.name || ""; $("p-call").value = p.call_name || ""; $("p-address").value = p.address || "";
    $("p-manner").value = p.manner || "";
    const vs = $("p-voice"); vs.textContent = "";
    for (const v of personaData.voices || []) { const o = el("option", "", v.label + (v.installed ? "" : " (not downloaded)")); o.value = v.id; vs.appendChild(o); }
    vs.value = p.voice;
  } catch (e) { toast(e.message); }
}
$("p-template").addEventListener("change", () => {
  const t = personaData?.templates?.[$("p-template").value]; if (!t) return;
  $("p-name").value = t.name || ""; $("p-call").value = t.call_name || ""; $("p-address").value = t.address || "";
  $("p-manner").value = t.manner || ""; if (t.voice) $("p-voice").value = t.voice;
});
$("persona-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await call("persona.set", { custom: true, name: $("p-name").value, call_name: $("p-call").value,
      address: $("p-address").value, manner: $("p-manner").value, voice: $("p-voice").value });
    $("p-note").textContent = "Saved."; loadPersona();
  } catch (err) { $("p-note").textContent = err.message; }
});

// ---------------------------------------------------------------- system
function kv(box, pairs) {
  box.textContent = "";
  for (const [k, v] of pairs) { const d = el("div"); d.append(el("span", "", k), el("span", "", String(v))); box.appendChild(d); }
}
async function loadSystem() {
  try {
    const m = await call("models.list");
    kv($("models"), [["Status", m.online ? "Online (Ollama " + (m.version || "") + ")" : "Offline: " + (m.error || "start Ollama")],
      ["Main brain", m.main], ["Fun brain", m.fun], ["Coder", m.coder], ["Vision", m.vision],
      ["Installed models", (m.installed || []).length]]);
  } catch (e) { kv($("models"), [["Error", e.message]]); }
  try {
    const v = await call("voice.status");
    kv($("voice-info"), [["State", STATE_TEXT[v.state] || v.state], ["Voice files", Object.values(v.files || {}).every(Boolean) ? "Ready" : "Missing some (download in Setup)"],
      ["Wake word", v.wake_enabled ? "On" : "Off"], ["Spoken replies", v.voice_enabled ? "On" : "Off"],
      ["Hear PC audio (calls)", v.hear_pc_audio ? "On" : "Off"], ["Volume", v.voice_volume + "%"]]);
  } catch (e) { kv($("voice-info"), [["Error", e.message]]); }
  try { $("full-control").checked = !!(await call("pc.full_control")).on; } catch (e) { toast(e.message); }
  await loadCamera();
  try {
    const a = await call("activity.recent");
    const ul = $("activity"); ul.textContent = "";
    for (const r of a) ul.appendChild(el("li", "", `${(r.ts || "").replace("T", " ").slice(0, 19)}  ${r.actor}  ${r.action}  ${r.outcome}`));
  } catch (e) { toast(e.message); }
}
function showCamera(v) {
  if (!v) return;
  const st = v.settings || {};
  document.querySelectorAll("input.cam").forEach((b) => { b.checked = !!st[b.dataset.k]; });
  $("cam-light").textContent = v.on ? "\u25CF CAMERA ON" : "";
  const mood = v.mood && v.mood !== "neutral" ? ` and look ${v.mood}.` : ".";
  $("cam-state").textContent = v.error ? v.error : !v.on ? (st.camera_on ? "Starting the camera..." : "Off.")
    : v.owner_here ? "You're in view" + mood : v.faces ? "Someone is in view (not you)." : "Nobody in view.";
  if (!$("cam-face").dataset.busy) $("cam-face").textContent = v.enrolled ? "Knows your face." : "Not learned yet.";
}
async function loadCamera() { try { showCamera(await call("camera.status")); } catch (e) { toast(e.message); } }
document.querySelectorAll("input.cam").forEach((b) => b.addEventListener("change", async () => {
  try { showCamera(await call("camera.set", { [b.dataset.k]: b.checked })); }
  catch (e) { b.checked = !b.checked; toast(e.message); }
}));
$("cam-learn").addEventListener("click", async () => {
  const f = $("cam-face"); f.dataset.busy = "1"; f.textContent = "Look at the camera... (about 6 seconds)";
  try { const r = await call("camera.learn_face"); f.textContent = `Got it: learned ${r.looks} looks of your face.`; }
  catch (e) { f.textContent = e.message; }
});
$("cam-forget").addEventListener("click", async () => {
  try { showCamera(await call("camera.forget_face")); $("cam-face").textContent = "Your face numbers are deleted."; }
  catch (e) { toast(e.message); }
});
on("camera.status", (v) => showCamera(v));
$("full-control").addEventListener("change", async (ev) => {
  const box = ev.target;
  try { box.checked = !!(await call("pc.full_control", { on: box.checked })).on; }
  catch (e) { box.checked = !box.checked; toast(e.message); }
});
on("changed", (d) => {
  if (d.area === "persona" && page === "assistant") loadPersona();
  if (d.area === "memory" && page === "memory") loadMemory();
  if (d.area === "chat" && page === "chat") loadConversationsQuiet();
});

connect();

function chatId(r) { return typeof r === "object" && r !== null ? r.id : r; }

// ---------------------------------------------------------------- live view
// Every tool step JARVIS takes (from chat, voice or Discord) arrives as chat.tool / voice.tool
// events with the tool, what it works on, and its result. Shown as it happens; nothing staged.
const LIVE = { search: 0, read: 0, tools: 0, cid: null, busy: false };
const TOOL_WORDS = {
  web_search: "Searching the web", read_webpage: "Reading a page", browser_search: "Opening a search",
  open_website: "Opening a website", recall: "Searching his memory", remember: "Saving to memory",
  write_code: "Writing code", design_part: "Designing a 3D part", look_at_screen: "Looking at the screen",
  system_status: "Reading system status", get_time: "Checking the time",
};
const liveWord = (t) => TOOL_WORDS[t] || ("Using " + String(t || "a tool").replace(/_/g, " "));

function liveStep(d) {
  const ul = $("live-steps");
  const li = el("li", "step " + (d.state === "running" ? "run" : "ok"));
  const arg = d.args && (d.args.query || d.args.url || d.args.fact || d.args.name || d.args.task || "");
  li.appendChild(el("b", "", liveWord(d.tool)));
  if (arg) li.appendChild(el("span", "arg", String(arg)));
  li.appendChild(el("time", "", new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })));
  ul.prepend(li);
  while (ul.children.length > 60) ul.lastChild.remove();
}

// ---- the player: every step is a scene; new scenes play live, the filmstrip replays any of them
const SCENES = [];
let follow = true, recStart = 0, recTimer = 0;
function tickClock() {
  const s = Math.floor((Date.now() - recStart) / 1000);
  $("lv-clock").textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}
function startRec() {
  if (recTimer) return;
  recStart = Date.now(); recTimer = setInterval(tickClock, 500);
  document.querySelector(".browser").classList.add("recording");
}
function stopRec() {
  clearInterval(recTimer); recTimer = 0;
  document.querySelector(".browser").classList.remove("recording");
}
function play(scene) {
  const scr = $("lv-screen");
  cancelAnimationFrame(play._raf); clearInterval(showReading._t);
  scr.replaceChildren(scene.make());
  $("lv-url").textContent = scene.url;
  $("lv-caption").textContent = scene.label;
  $("lv-spin").classList.toggle("hidden", !scene.busy);
  scr.classList.remove("flash"); void scr.offsetWidth; scr.classList.add("flash");
  document.querySelectorAll("#lv-film .frame").forEach((f) => f.classList.toggle("on", f._scene === scene));
}
function liveScreen(node, url, busy, label, thumb) {
  // a scene keeps a way to rebuild itself, so it can be replayed from the filmstrip
  const html = node;
  const scene = { url, busy, label: label || $("ls-now").textContent || "Working", make: () => html.cloneNode(true) };
  if (node.dataset && node.dataset.video) scene.make = () => videoNode(node.dataset.video, url);
  SCENES.push(scene);
  const f = el("button", "frame");
  f._scene = scene;
  if (thumb) { const im = el("img"); im.src = thumb; f.appendChild(im); }
  f.appendChild(el("span", "", (SCENES.length) + ". " + scene.label));
  f.addEventListener("click", () => { follow = false; $("lv-follow").classList.remove("on"); play(scene); });
  const film = $("lv-film"); film.appendChild(f); film.scrollLeft = film.scrollWidth;
  while (SCENES.length > 80) { SCENES.shift(); film.firstChild.remove(); }
  startRec();
  if (follow) play(scene);
}
$("lv-follow").addEventListener("click", () => {
  follow = true; $("lv-follow").classList.add("on");
  if (SCENES.length) play(SCENES[SCENES.length - 1]);
});

// a real page as "video": the tall screenshot scrolls at reading speed, a cursor follows the lines
function videoNode(src, url) {
  const box = el("div", "shot video");
  const img = el("img"); img.src = src; img.alt = "JARVIS on " + url;
  const cur = el("div", "cursor");
  box.append(img, el("div", "reader-line"), cur, el("div", "shot-tag", "LIVE · " + url));
  const t0 = performance.now();
  const step = (now) => {
    if (!box.isConnected) return;
    const t = (now - t0) / 1000;
    const max = Math.max(0, img.offsetHeight - box.offsetHeight);
    const y = Math.min(max, Math.max(0, (t - 0.8) * 55));  // a short look, then read down
    img.style.transform = `translateY(${-y}px)`;
    cur.style.left = (18 + 60 * (0.5 + 0.5 * Math.sin(t * 1.7))) + "%";
    cur.style.top = (35 + 12 * Math.sin(t * 0.9)) + "%";
    play._raf = requestAnimationFrame(step);
  };
  play._raf = requestAnimationFrame(step);
  return box;
}

const SEARCH_AT = "https://html.duckduckgo.com/html/?q=";  // where his searches really go
function showSearching(q) {
  const box = el("div", "searching");
  box.appendChild(el("div", "webmark", "Search"));
  const bar = el("div", "searchbox"); const typed = el("span", "typed", ""); bar.append(el("i", "", "⌕"), typed, el("b", "caret"));
  box.appendChild(bar);
  const scan = el("div", "scanbar"); scan.appendChild(el("i")); box.appendChild(scan);
  box.appendChild(el("p", "muted", "Asking the web…"));
  liveScreen(box, SEARCH_AT + encodeURIComponent(q), true, "Searching: " + q);
  // type the query in, letter by letter (on the live copy)
  const live = $("lv-screen").querySelector(".typed");
  if (live) { let i = 0; const t = setInterval(() => { live.textContent = q.slice(0, ++i); if (i >= q.length) clearInterval(t); }, 35); }
}

function showResults(q, text) {
  const box = el("div", "results");
  box.appendChild(el("div", "q", "⌕  " + q));
  box.appendChild(el("div", "tabs", "All News Images Videos"));
  const items = [];
  const re = /^\s*(\d+)\.\s+(.+)\n\s+(\S+)\n\s+(.*)$/gm;
  let m;
  while ((m = re.exec(text)) && items.length < 8) items.push({ title: m[2], url: m[3], snip: m[4] });
  if (!items.length) box.appendChild(el("p", "muted", text.slice(0, 300)));
  items.forEach((it, i) => {
    const c = el("div", "card"); c.style.animationDelay = (i * 90) + "ms";
    c.appendChild(el("div", "t", it.title));
    c.appendChild(el("div", "u", it.url));
    if (it.snip) c.appendChild(el("div", "s", it.snip));
    box.appendChild(c);
  });
  liveScreen(box, SEARCH_AT + encodeURIComponent(q), false, "Results: " + q);
}

function showReading(url, text, busy) {
  const box = el("div", "page-read");
  if (busy) {
    box.appendChild(el("p", "muted", "Opening the page…"));
    const bar = el("div", "scanbar"); bar.appendChild(el("i")); box.appendChild(bar);
  } else {
    const lines = text.split("\n").filter((l) => l.trim() && !l.startsWith("[Untrusted") && !l.startsWith("("));
    box.appendChild(el("h4", "", lines[0] || url));
    const body = el("div", "body", lines.slice(2).join("\n").slice(0, 6000));
    box.appendChild(body);
    box.appendChild(el("div", "reader-line"));
    // scroll through what he read, like eyes going down the page
    let y = 0; clearInterval(showReading._t);
    showReading._t = setInterval(() => { y += 1.2; body.scrollTop = y; if (y > body.scrollHeight) clearInterval(showReading._t); }, 30);
  }
  liveScreen(box, url, busy, (busy ? "Opening " : "Reading ") + url);
}

function showOther(d) {
  const box = el("div", "tool-use");
  const ring = el("div", "tool-ring"); ring.appendChild(el("span")); box.appendChild(ring);
  box.appendChild(el("div", "q", liveWord(d.tool)));
  const arg = d.args && Object.values(d.args).join(" · ");
  if (arg) box.appendChild(el("p", "muted", arg));
  if (d.state === "done" && d.result) box.appendChild(el("pre", "res", String(d.result).slice(0, 1200)));
  liveScreen(box, "tool: " + d.tool, d.state === "running", liveWord(d.tool));
}

// The Live page opens by itself when he starts working (unless switched off; never in the dock)
const AUTOJUMP_KEY = "jarvis.liveAutojump";
$("lv-autojump").checked = localStorage.getItem(AUTOJUMP_KEY) !== "0";
$("lv-autojump").addEventListener("change", (e) => localStorage.setItem(AUTOJUMP_KEY, e.target.checked ? "1" : "0"));
function liveOnAir(on) { $("lv-onair").classList.toggle("hidden", !on); }

// live captions: what he says, as he says it
let subsText = "", subsTimer = 0;
function liveSubs(chunk) {
  subsText = (subsText + chunk).replace(/\s+/g, " ");
  const s = subsText.trim();
  $("lv-subs").textContent = s.length > 140 ? "…" + s.slice(-140) : s;
  $("lv-subs").classList.toggle("hidden", !s);
  clearTimeout(subsTimer);
}
for (const ev of ["chat.chunk", "voice.chunk"]) on(ev, (d) => { if (d && d.text) liveSubs(String(d.text)); });

function onLiveTool(d) {
  if (!d || !d.tool) return;
  const a = d.args || {};
  if (d.state === "running" && !DOCK && page !== "live" && $("lv-autojump").checked) show("live");
  if (d.state === "running") {
    liveOnAir(true);
    if (!recTimer) { subsText = ""; $("lv-subs").classList.add("hidden"); }
    LIVE.tools++; $("ls-tools").textContent = LIVE.tools;
    $("ls-now").textContent = liveWord(d.tool);
    $("badge-live").classList.remove("hidden");
    liveStep(d);
    LIVE.last = a;
    if (d.tool === "web_search") { LIVE.search++; $("ls-search").textContent = LIVE.search; showSearching(a.query || ""); }
    else if (d.tool === "read_webpage") { LIVE.read++; $("ls-read").textContent = LIVE.read; showReading(a.url || "", "", true); }
    else showOther(d);
  } else if (d.state === "done") {
    const last = LIVE.last || {};
    if (d.tool === "web_search") showResults(last.query || "", String(d.result || ""));
    else if (d.tool === "read_webpage") showReading(last.url || "", String(d.result || ""), false);
    else showOther({ ...d, args: last });
    $("ls-now").textContent = "Thinking";
  }
}
on("chat.tool", onLiveTool);
on("voice.tool", onLiveTool);
for (const ev of ["chat.done", "chat.error", "voice.done"]) on(ev, () => {
  $("ls-now").textContent = "Idle"; $("badge-live").classList.add("hidden");
  liveOnAir(false);
  subsTimer = setTimeout(() => { subsText = ""; $("lv-subs").classList.add("hidden"); }, 6000);
  setTimeout(stopRec, 4000); $("lv-caption").textContent = "Done";
});

const WEB_ACTS = {
  research: (x) => `Research this properly: ${x}. Search the web, read the 2-3 best sources, then give me a short report with the key points and the links you used.`,
  search: (x) => `Search the web for: ${x}. Show me the best results.`,
  read: (x) => `Read this page and summarise it in a few bullet points: ${x}`,
  compare: (x) => `Compare these using the web, with a short table of pros and cons and which you'd pick: ${x}`,
  news: (x) => `What's the latest news about ${x || "the world today"}? Search the web and give me the headlines with links.`,
  explain: (x) => `Explain this simply, like I'm new to it (search the web if you need to): ${x}`,
};
let liveAct = "research";
document.querySelectorAll(".web-actions button").forEach((b) => b.addEventListener("click", () => {
  liveAct = b.dataset.act;
  document.querySelectorAll(".web-actions button").forEach((x) => x.classList.toggle("on", x === b));
  $("live-text").placeholder = { read: "Paste a web address…", compare: "e.g. RTX 4070 vs RX 7800 XT" }[liveAct] || "What should he look up?";
  $("live-text").focus();
}));
document.querySelector('.web-actions button[data-act="research"]').classList.add("on");
$("live-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const x = $("live-text").value.trim();
  if ((!x && liveAct !== "news") || LIVE.busy) return;
  $("live-text").value = "";
  LIVE.busy = true;
  const out = $("live-answer"); out.textContent = "…";
  try {
    if (!LIVE.cid) { const r = await call("chat.new"); LIVE.cid = (r && r.id) || r; }
    await sendChat(LIVE.cid, WEB_ACTS[liveAct](x), out);
  } catch (err) { out.textContent = "Couldn't do it: " + err.message; }
  LIVE.busy = false;
});

// a real screenshot of the page he's on (headless Edge/Chrome on this PC): the live picture
on("live.shot", (d) => {
  if (!d || typeof d.image !== "string" || !d.image.startsWith("data:image/png;base64,")) return;
  const holder = el("div"); holder.dataset.video = d.image;
  const label = d.kind === "search" ? "Looking at the search results" : "On " + (d.url || "the page");
  liveScreen(holder, d.url || "", false, label, d.image);
});

// cards he draws beside his reply (the draw tool): a picture the engine rendered, his line under
// it; they stack top-right and fade once read (not while the mouse is on them), a kept one stays
on("visual.card", (d) => {
  if (!d || typeof d.image !== "string" || !d.image.startsWith("data:image/png;base64,")) return;
  let box = $("cards");
  if (!box) { box = el("div", "cards"); box.id = "cards"; box.setAttribute("aria-live", "polite"); document.body.appendChild(box); }
  const card = el("figure", "vcard");
  const img = liveCard(d, d.w > 0 ? Math.min(Number(d.w), 680) : 0);   // drawn out live
  const x = el("button", "vcard-x", "×"); x.title = "Close"; x.setAttribute("aria-label", "Close card");
  const gone = () => { card.classList.add("out"); setTimeout(() => card.remove(), 230); };
  x.addEventListener("click", gone);
  card.append(img, x);
  if (d.say && String(d.say).trim()) card.appendChild(el("figcaption", "", String(d.say).trim()));
  box.prepend(card);
  while (box.children.length > 4) box.lastChild.remove();
  if (d.keep) return;
  const t = setInterval(() => { if (!card.matches(":hover")) { clearInterval(t); gone(); } },
                        (Math.max(3, Number(d.secs) || 8) + 6) * 1000);
});

// ---------------------------------------------------------------- project planner
let projOpen = null;
const hoursOf = (p) => p.steps.reduce((a, s) => a + (s.hours || 0), 0);
const doneOf = (p) => p.steps.filter((s) => s.done).length;

function ring(frac) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"); svg.setAttribute("viewBox", "0 0 36 36"); svg.classList.add("pring");
  const bg = document.createElementNS(ns, "circle"); bg.setAttribute("cx", "18"); bg.setAttribute("cy", "18"); bg.setAttribute("r", "15");
  const fg = bg.cloneNode(); fg.classList.add("fg");
  fg.setAttribute("stroke-dasharray", `${(frac * 94.2).toFixed(1)} 94.2`);
  svg.append(bg, fg);
  return svg;
}

async function loadProjects() {
  let list = [];
  try { list = await call("projects.list"); } catch (e) { toast(e.message); return; }
  const ul = $("proj-list"); ul.replaceChildren();
  if (!list.length) ul.appendChild(el("li", "muted", "No projects yet."));
  list.forEach((p, i) => {
    const li = el("li", "proj" + (projOpen === p.id ? " on" : "")); li.style.animationDelay = (i * 60) + "ms";
    li.appendChild(ring(p.steps.length ? doneOf(p) / p.steps.length : 0));
    const t = el("div"); t.append(el("b", "", p.title), el("span", "muted", `${doneOf(p)}/${p.steps.length} steps · ~${hoursOf(p)} h`));
    li.appendChild(t);
    li.addEventListener("click", () => { projOpen = p.id; showProject(p); loadProjects(); });
    ul.appendChild(li);
  });
  const cur = list.find((p) => p.id === projOpen);
  if (cur) showProject(cur);
}

function showProject(p) {
  const v = $("proj-view"); v.replaceChildren();
  const head = el("div", "proj-head");
  head.appendChild(ring(p.steps.length ? doneOf(p) / p.steps.length : 0));
  const ht = el("div"); ht.append(el("h3", "", p.title), el("p", "muted", p.summary));
  head.appendChild(ht);
  const del = el("button", "deny small", "Delete");
  del.addEventListener("click", async () => {
    if (!confirm("Delete the project “" + p.title + "”?")) return;
    try { await call("projects.delete", { id: p.id }); projOpen = null; v.replaceChildren(el("div", "muted", "Deleted.")); loadProjects(); } catch (e) { toast(e.message); }
  });
  head.appendChild(del);
  v.appendChild(head);
  const bar = el("div", "pbar"); const fill = el("i"); fill.style.width = (p.steps.length ? 100 * doneOf(p) / p.steps.length : 0) + "%"; bar.appendChild(fill); v.appendChild(bar);
  if (p.goals.length) { v.appendChild(el("h4", "", "Goals")); const ul = el("ul", "chips"); p.goals.forEach((g) => ul.appendChild(el("li", "", g))); v.appendChild(ul); }
  v.appendChild(el("h4", "", `Steps · about ${hoursOf(p)} hours`));
  const steps = el("ol", "checklist");
  p.steps.forEach((s, i) => {
    const li = el("li", s.done ? "done" : ""); li.style.animationDelay = (i * 50) + "ms";
    const box = el("input"); box.type = "checkbox"; box.checked = !!s.done;
    box.addEventListener("change", async () => {
      try { const np = await call("projects.tick", { id: p.id, step: i, done: box.checked }); showProject(np); loadProjects(); }
      catch (e) { box.checked = !box.checked; toast(e.message); }
    });
    const t = el("div"); t.append(el("b", "", s.name), el("span", "muted", (s.hours ? ` · ~${s.hours} h` : "")));
    if (s.details) t.appendChild(el("p", "", s.details));
    li.append(box, t); steps.appendChild(li);
  });
  v.appendChild(steps);
  if (p.parts.length) {
    v.appendChild(el("h4", "", "Parts & materials"));
    const tb = el("table", "parts"); const hr = el("tr"); ["Part", "Qty", "Note"].forEach((h) => hr.appendChild(el("th", "", h))); tb.appendChild(hr);
    p.parts.forEach((x) => { const r = el("tr"); r.append(el("td", "", x.name), el("td", "", x.qty), el("td", "muted", x.note)); tb.appendChild(r); });
    v.appendChild(tb);
  }
  const two = el("div", "two");
  const tl = el("div"); tl.appendChild(el("h4", "", "Tools")); const tu = el("ul"); p.tools.forEach((x) => tu.appendChild(el("li", "", x))); tl.appendChild(tu);
  const rl = el("div"); rl.appendChild(el("h4", "", "Risks")); const ru = el("ul"); p.risks.forEach((x) => ru.appendChild(el("li", "", x))); rl.appendChild(ru);
  two.append(tl, rl); v.appendChild(two);
  if (p.first_step) v.appendChild(el("p", "first", "Start here: " + p.first_step));
}

$("plan-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const idea = $("plan-idea").value.trim();
  if (idea.length < 3) return;
  $("plan-go").disabled = true; $("plan-working").classList.remove("hidden");
  try {
    const p = await call("projects.plan", { idea });
    $("plan-idea").value = ""; projOpen = p.id; await loadProjects();
  } catch (err) { toast("Couldn't plan it: " + err.message); }
  $("plan-go").disabled = false; $("plan-working").classList.add("hidden");
});
on("changed", (d) => { if (page === "projects" && d && String(d.method || "").startsWith("projects.")) loadProjects(); });

// ---------------------------------------------------------------- NEXORA (read-only)
const money = (v) => (v >= 0 ? "+$" : "-$") + Math.abs(Number(v) || 0).toFixed(2);
async function loadNexora() {
  let r;
  try { r = await call("nexora.status"); } catch (e) { toast(e.message); return; }
  $("nx-hours").textContent = r.hours;
  $("nx-state").textContent = r.running ? "NEXORA is running. Its bots paper trade by themselves at the open." :
    r.installed ? "NEXORA isn't running. Open JARVIS's Windows app (it starts NEXORA) or open NEXORA from the Start menu." : "NEXORA isn't installed on this PC.";
  const c = $("nx-charts"); c.hidden = !r.charts; if (r.charts) c.href = r.charts;
  const t = $("nx-today"); t.textContent = "";
  const rows = (r.today && r.today.symbols) || [];
  if (!rows.length) t.appendChild(el("p", "muted", r.running ? "No watchlist bots running." : "Nothing to show while NEXORA is off."));
  else {
    t.appendChild(el("p", "", "Total today: " + money(r.today.net)));
    const ul = el("ul", "list");
    for (const x of rows) ul.appendChild(el("li", "", `${x.symbol}: ${x.trades} trades, ${money(x.net)}${x.holding ? ", holding" : ""} · ${x.note || ""}`));
    t.appendChild(ul);
  }
  const d = $("nx-days"); d.textContent = "";
  if (!(r.days || []).length) d.appendChild(el("li", "muted", "No finished paper days yet."));
  for (const x of r.days || []) d.appendChild(el("li", "", `${x.day}: ${money(x.net)}, ${x.trades} sells${x.open ? " (positions still open)" : ""}`));
}

// ---------------------------------------------------------------- what's new (every version)
async function loadWhatsNew() {
  let r;
  try { r = await call("app.whats_new"); } catch (e) { toast(e.message); return; }
  const box = $("wn-list"); box.textContent = "";
  for (const rel of r.releases || []) {
    const p = el("div", "panel");
    p.appendChild(el("h3", "", "Version " + rel.version + (rel.version === r.version ? " (this one)" : "")));
    const ul = el("ul", "list");
    for (const i of rel.items) ul.appendChild(el("li", /discord/i.test(i) ? "lit" : "", i));
    p.appendChild(ul); box.appendChild(p);
  }
}
