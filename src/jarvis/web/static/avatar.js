// J.A.R.V.I.S. talking avatar: an original holographic wireframe head drawn on a canvas.
// Its jaw and mouth move with his real voice loudness (the same envelope the reactor uses),
// it blinks, sways, glances aside while thinking, and lights up when woken.
// Pure drawing code: no network, no text from the engine is used here.
"use strict";

const AV = { blinkAt: 2.5, blink: 0, gazeX: 0, gazeY: 0, gazeTX: 0, gazeTY: 0, nextGaze: 1, jaw: 0,
  sparks: [] };

// head surface: y from -1 (crown) to 1 (chin); half-width and depth at each height
function avWidth(y) {
  const round = Math.sqrt(Math.max(0, 1 - y * y));
  const jaw = y > 0 ? 1 - 0.26 * Math.pow(y, 2.2) : 1 - 0.06 * y * y;
  return 0.72 * Math.pow(round, 0.8) * jaw;
}
function avSurfaceZ(x, y) {
  const w = avWidth(y) || 1e-6, d = w * 0.92, k = Math.min(1, Math.abs(x) / w);
  let z = d * Math.sqrt(1 - k * k);
  // brow ridge, nose and chin give the face a profile
  z += 0.05 * Math.exp(-((y + 0.18) ** 2) / 0.004) * Math.exp(-(x * x) / 0.12);
  z += 0.13 * Math.exp(-((y - 0.12) ** 2) / 0.02) * Math.exp(-(x * x) / 0.006);
  z += 0.05 * Math.exp(-((y - 0.78) ** 2) / 0.01) * Math.exp(-(x * x) / 0.05);
  return z;
}

function drawAvatar(cv, size, R, online, dt) {
  const g = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== size * dpr) { cv.width = cv.height = size * dpr; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, size, size);
  const t = R.t, lv = R.level, think = R.think;
  const power = Math.min(1.25, (online ? 0.85 : 0.45) + 0.25 * lv + 0.4 * R.flash);
  const col = (a, light = 0) => {
    const r = 232 + 23 * light, gg = 16 + 170 * light, b = 44 + 160 * light;
    return `rgba(${r | 0},${gg | 0},${b | 0},${Math.max(0, Math.min(1, a * power))})`;
  };

  // --- life: blinking, gaze, jaw ------------------------------------------------------------
  AV.blinkAt -= dt;
  if (AV.blinkAt <= 0) { AV.blink = 1; AV.blinkAt = 2.2 + Math.random() * 4; }
  AV.blink = Math.max(0, AV.blink - dt * 7);
  const lid = AV.blink > 0.5 ? (1 - AV.blink) * 2 : AV.blink * 2; // 1 open .. 0 shut .. 1
  const open = 1 - (1 - lid) * (AV.blink > 0 ? 1 : 0);
  AV.nextGaze -= dt;
  if (AV.nextGaze <= 0) {
    AV.nextGaze = think > 0.5 ? 0.7 + Math.random() : 1.5 + Math.random() * 3;
    AV.gazeTX = think > 0.5 ? (Math.random() < 0.5 ? -1 : 1) * (0.5 + Math.random() * 0.4) : (Math.random() - 0.5) * 0.6;
    AV.gazeTY = think > 0.5 ? -0.4 - Math.random() * 0.3 : (Math.random() - 0.5) * 0.3;
  }
  if (R.state === "awake" || R.state === "hearing" || R.state === "speaking") { AV.gazeTX *= 0.9; AV.gazeTY *= 0.9; }
  AV.gazeX += (AV.gazeTX - AV.gazeX) * Math.min(1, dt * 10);
  AV.gazeY += (AV.gazeTY - AV.gazeY) * Math.min(1, dt * 10);
  AV.jaw += (lv - AV.jaw) * Math.min(1, dt * 18);

  const yaw = 0.22 * Math.sin(t * 0.37) + 0.12 * AV.gazeX + 0.05 * Math.sin(t * 1.3) * think;
  const pitch = 0.06 * Math.sin(t * 0.29) - 0.05 * AV.jaw + 0.08 * AV.gazeY * 0.5;
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const S = size * 0.3, cx0 = size / 2, cy0 = size * 0.38;
  // a tiny hologram flicker now and then
  const glitch = Math.random() < 0.012 ? (Math.random() - 0.5) * 6 : 0;

  const jawOpen = Math.min(1, AV.jaw * 1.4);
  const HINGE = 0.345;
  let rigid = false;
  function deform(x, y, z) {
    if (y > HINGE && !rigid) { // everything below the mouth line drops with the jaw
      const k = Math.min(1, (y - HINGE) / 0.035);
      const e = k * k * (3 - 2 * k);
      y += jawOpen * 0.15 * e;
      z -= jawOpen * 0.03 * e;
    }
    return [x, y, z];
  }
  function project(x, y, z) {
    [x, y, z] = deform(x, y, z);
    const x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
    const y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
    const f = 3.2 / (3.2 - z2);
    return [cx0 + x1 * f * S + glitch, cy0 + y2 * f * S, z2];
  }

  // --- projector base, beam and halo --------------------------------------------------------
  const baseY = size * 0.93;
  const halo = g.createRadialGradient(cx0, cy0, 0, cx0, cy0, S * 1.6);
  halo.addColorStop(0, col(0.22)); halo.addColorStop(1, "rgba(232,16,44,0)");
  g.fillStyle = halo; g.fillRect(0, 0, size, size);
  const beam = g.createLinearGradient(0, baseY, 0, cy0 - S);
  beam.addColorStop(0, col(0.28)); beam.addColorStop(1, "rgba(232,16,44,0)");
  g.fillStyle = beam;
  g.beginPath(); g.moveTo(cx0 - S * 0.25, baseY); g.lineTo(cx0 - S * 1.05, cy0 - S * 0.8);
  g.lineTo(cx0 + S * 1.05, cy0 - S * 0.8); g.lineTo(cx0 + S * 0.25, baseY); g.closePath(); g.fill();
  for (let i = 0; i < 3; i++) {
    g.beginPath(); g.strokeStyle = col(0.75 - i * 0.2); g.lineWidth = 2 - i * 0.5;
    g.ellipse(cx0, baseY, S * (0.3 + i * 0.14), S * (0.06 + i * 0.025), 0, 0, Math.PI * 2); g.stroke();
  }
  // rising particles
  if (AV.sparks.length < 40 && Math.random() < 0.5 + lv) {
    AV.sparks.push({ x: (Math.random() - 0.5) * S * 0.6, y: 0, v: 20 + Math.random() * 50, life: 1 });
  }
  for (const p of AV.sparks) {
    p.y -= p.v * dt; p.x *= 1 + dt * 0.8; p.life -= dt * 0.45;
    g.fillStyle = col(p.life * 0.8, 0.3);
    g.fillRect(cx0 + p.x, baseY + p.y, 2, 2);
  }
  AV.sparks = AV.sparks.filter((p) => p.life > 0);

  // --- wireframe head -----------------------------------------------------------------------
  g.save();
  g.globalCompositeOperation = "lighter";
  g.lineJoin = "round";
  const scan = ((t * 0.55) % 1.6) * 2 - 1.3;       // a bright band sweeping down the face
  const LAT = 26, LON = 28;
  for (let i = 1; i < LAT; i++) {                   // horizontal contour rings
    const y = -1 + (2 * i) / LAT;
    const w = avWidth(y);
    if (w < 0.02) continue;
    const pts = [];
    for (let j = 0; j <= 64; j++) {
      const u = (j / 64) * Math.PI * 2, x = w * Math.cos(u);
      const z = Math.sin(u) >= 0 ? avSurfaceZ(x, y) : -avSurfaceZ(x, y) * 0.95;
      pts.push(project(x, y, z));
    }
    const band = Math.exp(-((y - scan) ** 2) / 0.012);
    for (let j = 0; j < 64; j++) {
      const a = pts[j], b = pts[j + 1], front = (a[2] + b[2]) / 2;
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]);
      g.strokeStyle = col(front > 0 ? 0.42 + band * 0.6 : 0.08, band * 0.5);
      g.lineWidth = front > 0 ? 1.2 : 0.7; g.stroke();
    }
  }
  for (let j = 0; j < LON; j++) {                   // vertical lines (front half only, sparse)
    const u = (j / LON) * Math.PI * 2;
    if (Math.sin(u) < 0.05) continue;
    let prev = null;
    for (let i = 1; i < 40; i++) {
      const y = -0.98 + (1.96 * i) / 40, w = avWidth(y), x = w * Math.cos(u);
      const p = project(x, y, avSurfaceZ(x, y));
      if (prev) { g.beginPath(); g.moveTo(prev[0], prev[1]); g.lineTo(p[0], p[1]);
        g.strokeStyle = col(0.16); g.lineWidth = 0.8; g.stroke(); }
      prev = p;
    }
  }

  // --- nose (bridge and nostrils) ---------------------------------------------------------
  const line = (pts, a, w) => {
    g.beginPath(); pts.forEach((q, k) => { const p = project(q[0], q[1], avSurfaceZ(q[0], q[1]) + 0.012);
      k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); });
    g.strokeStyle = col(a); g.lineWidth = w; g.stroke();
  };
  line([[0, -0.08], [0.008, 0.02], [0.02, 0.12], [0.03, 0.17]], 0.7, 1.4);
  line([[-0.08, 0.18], [-0.04, 0.2], [0, 0.205], [0.04, 0.2], [0.08, 0.18]], 0.6, 1.3);
  line([[-0.03, 0.27], [0, 0.29], [0.03, 0.27]], 0.35, 1);   // groove above the lip

  // --- neck and shoulders -------------------------------------------------------------------
  rigid = true;
  for (let i = 0; i <= 6; i++) {
    const y = 0.86 + i * 0.09, w = 0.27 + i * 0.012;
    const pts = [];
    for (let j = 0; j <= 32; j++) {
      const u = (j / 32) * Math.PI, x = w * Math.cos(u);
      pts.push(project(x, y, w * 0.9 * Math.sin(u) - 0.08));
    }
    g.beginPath(); pts.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
    g.strokeStyle = col(0.5 - i * 0.05); g.lineWidth = 1.2; g.stroke();
  }
  for (const side of [-1, 1]) {                    // shoulder sweep
    const pts = [];
    for (let k = 0; k <= 20; k++) {
      const f = k / 20, x = side * (0.3 + f * 0.95), y = 1.34 + 0.22 * Math.pow(f, 1.6) - 0.1 * Math.sin(f * Math.PI);
      pts.push(project(x, y, -0.1 - 0.15 * f));
    }
    g.beginPath(); pts.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
    g.strokeStyle = col(0.45); g.lineWidth = 1.5; g.stroke();
  }

  rigid = false;

  // --- eyes ---------------------------------------------------------------------------------
  const lidOpen = Math.max(0.08, open) * (R.state === "awake" ? 1.25 : 1);
  for (const side of [-1, 1]) {
    const ex = side * 0.27, ey = -0.06, ew = 0.13, eh = 0.055 * lidOpen;
    const ring = [];
    for (let k = 0; k <= 24; k++) {
      const a = (k / 24) * Math.PI * 2;
      const x = ex + ew * Math.cos(a), y = ey + eh * Math.sin(a) * (Math.sin(a) < 0 ? 1.1 : 0.8);
      ring.push(project(x, y, avSurfaceZ(x, y) + 0.01));
    }
    g.beginPath(); ring.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
    g.closePath(); g.fillStyle = col(0.25 + 0.3 * R.flash); g.fill();
    g.strokeStyle = col(0.95, 0.2); g.lineWidth = 1.6; g.stroke();
    if (lidOpen > 0.3) {                            // glowing iris that looks around
      const ix = ex + AV.gazeX * 0.05, iy = ey + AV.gazeY * 0.025;
      const p = project(ix, iy, avSurfaceZ(ix, iy) + 0.02), r = S * 0.045;
      const glow = g.createRadialGradient(p[0], p[1], 0, p[0], p[1], r * 2.2);
      glow.addColorStop(0, "rgba(255,240,240,1)"); glow.addColorStop(0.35, col(0.95, 0.4));
      glow.addColorStop(1, "rgba(232,16,44,0)");
      g.fillStyle = glow; g.beginPath(); g.arc(p[0], p[1], r * 2.2, 0, Math.PI * 2); g.fill();
    }
    // brows lift when he wakes or speaks loudly
    const lift = 0.03 * R.flash + 0.025 * lv;
    g.beginPath();
    for (let k = 0; k <= 10; k++) {
      const x = ex - 0.15 + 0.3 * (k / 10), y = ey - 0.11 - lift - 0.03 * Math.sin((k / 10) * Math.PI);
      const p = project(x, y, avSurfaceZ(x, y) + 0.015);
      k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]);
    }
    g.strokeStyle = col(0.8); g.lineWidth = 2; g.stroke();
  }

  // --- mouth (opens with his voice) --------------------------------------------------------
  const mw = 0.19 + 0.03 * lv, my = 0.33, gap = 0.03;
  const upper = [], lower = [];
  for (let k = 0; k <= 16; k++) {
    const f = k / 16, x = -mw + 2 * mw * f, bow = Math.sin(f * Math.PI);
    const yu = my - 0.012 * bow, yl = my + gap * bow * (0.6 + 0.4 * bow);
    upper.push(project(x, yu, avSurfaceZ(x, yu) + 0.01));
    lower.push(project(x, yl, avSurfaceZ(x, Math.min(yl, 0.95)) + 0.01));
  }
  g.beginPath();
  upper.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])));
  for (let k = lower.length - 1; k >= 0; k--) g.lineTo(lower[k][0], lower[k][1]);
  g.closePath();
  g.fillStyle = col(0.18 + jawOpen * 0.5, 0.15); g.fill();
  g.strokeStyle = col(0.95, 0.15); g.lineWidth = 1.8; g.stroke();
  g.restore();

  // thinking: a slow scan ring around the head
  if (think > 0.02) {
    g.beginPath(); g.strokeStyle = col(think * 0.6); g.lineWidth = 2;
    const a0 = t * 2.4;
    g.ellipse(cx0, cy0 - S * 0.1, S * 1.1, S * 0.22, 0, a0, a0 + 1.4); g.stroke();
  }
}

// ---------------------------------------------------------------- picture face
// The user's own picture (made with `python -m jarvis.avatar`, kept in the data folder) brought
// to life: breathing, eye glow that follows his voice, blinks, a mouth that opens with his real
// loudness, a pulsing chest light, hologram scanlines and a little flicker.
// build: 0..1 while the hologram puts itself together (on load, and when he comes back online)
const PF = { img: null, info: null, slice: null, blinkAt: 3, blink: 0, jaw: 0, glitch: 0,
  build: 1, wasOnline: true };
const PF_CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function loadPhotoFace(info) {
  if (!info || !info.available) { PF.img = null; PF.info = null; return; }
  const img = new Image();
  img.onload = () => { PF.img = img; PF.info = info; PF.slice = null; PF.build = PF_CALM ? 1 : 0; };
  img.onerror = () => { PF.img = null; };
  img.src = "/avatar/face.png?v=" + encodeURIComponent(info.version || 0);
}

function pfLife(dt, lv) {
  PF.blinkAt -= dt;
  if (PF.blinkAt <= 0) { PF.blink = 1; PF.blinkAt = 2.5 + Math.random() * 4; }
  PF.blink = Math.max(0, PF.blink - dt * 6);
  PF.jaw += (lv - PF.jaw) * Math.min(1, dt * 18);
  if (Math.random() < 0.006) PF.glitch = 0.12;
  PF.glitch = Math.max(0, PF.glitch - dt);
}

// flat picture (used only when the browser has no WebGL): no head movement
function drawPhotoFlat(cv, size, R, online, dt) {
  const img = PF.img, f = PF.info;
  const g = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== size * dpr) { cv.width = cv.height = size * dpr; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, size, size);
  const t = R.t, lv = R.level;

  pfLife(dt, lv);

  // fit the picture, breathing gently
  const breath = 1 + 0.008 * Math.sin(t * 1.3);
  const h = size * 0.98 * breath, w = h * f.aspect;
  const x0 = (size - w) / 2, y0 = (size - h) / 2 + size * 0.01 + 1.5 * Math.sin(t * 1.3);
  const X = (u) => x0 + u * w, Y = (v) => y0 + v * h;
  const power = (online ? 1 : 0.55) * (0.88 + 0.12 * Math.sin(t * 1.3) + 0.25 * lv + 0.35 * R.flash);

  g.save();
  g.globalAlpha = Math.min(1, 0.92 * power + 0.1) * (PF.glitch > 0 ? 0.75 : 1);
  g.drawImage(img, x0 + (PF.glitch > 0 ? (Math.random() - 0.5) * 8 : 0), y0, w, h);
  g.restore();

  // mouth: the chin below the lips drops with his voice
  const m = f.mouth, mx = X(m.x), my = Y(m.y), mw = m.w * w;
  const drop = PF.jaw * h * 0.022;
  if (drop > 0.4) {
    const sx = (m.x - m.w * 0.75) * img.width, sy = m.y * img.height;
    const sw = m.w * 1.5 * img.width, sh = m.w * 0.9 * img.height * f.aspect;
    if (!PF.slice) PF.slice = document.createElement("canvas");
    const c = PF.slice, cw = Math.ceil(sw), ch = Math.ceil(sh);
    if (c.width !== cw || c.height !== ch) { c.width = cw; c.height = ch; }
    const q = c.getContext("2d");
    q.globalCompositeOperation = "source-over";
    q.clearRect(0, 0, cw, ch);
    q.drawImage(img, sx, sy, sw, sh, 0, 0, cw, ch);
    // feather the slice so its edges don't show
    q.globalCompositeOperation = "destination-in";
    const fx = q.createLinearGradient(0, 0, cw, 0);
    fx.addColorStop(0, "rgba(0,0,0,0)"); fx.addColorStop(0.25, "#000"); fx.addColorStop(0.75, "#000"); fx.addColorStop(1, "rgba(0,0,0,0)");
    q.fillStyle = fx; q.fillRect(0, 0, cw, ch);
    const fy = q.createLinearGradient(0, 0, 0, ch);
    fy.addColorStop(0, "#000"); fy.addColorStop(0.7, "#000"); fy.addColorStop(1, "rgba(0,0,0,0)");
    q.fillStyle = fy; q.fillRect(0, 0, cw, ch);
    // the open mouth (dark, faint inner glow), then the chin moved down over it
    g.save();
    g.fillStyle = "rgba(2,6,14,0.95)";
    g.beginPath(); g.ellipse(mx, my + drop * 0.45, mw * 0.36, drop * 0.75 + 1, 0, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = "lighter";
    const inner = g.createRadialGradient(mx, my + drop * 0.5, 0, mx, my + drop * 0.5, mw * 0.4);
    inner.addColorStop(0, `rgba(90,190,255,${0.35 * PF.jaw})`); inner.addColorStop(1, "rgba(90,190,255,0)");
    g.fillStyle = inner; g.fillRect(mx - mw, my - mw, mw * 2, mw * 2);
    g.restore();
    const dw = (sw / img.width) * w, dh = (sh / img.height) * h;
    g.drawImage(c, X(m.x - m.w * 0.75), my + drop, dw, dh);
  }

  // eyes: glow with his voice, flash when woken, close when blinking
  const lid = PF.blink > 0 ? Math.abs(PF.blink * 2 - 1) : 1;      // 1 open .. 0 shut .. 1
  const eyeW = w * 0.055;
  g.save();
  for (const [ex, ey] of f.eyes) {
    const cx = X(ex), cy = Y(ey);
    if (lid < 0.95) {                                                // the lid
      g.fillStyle = "rgba(8,22,44,0.92)";
      g.beginPath(); g.ellipse(cx, cy, eyeW, eyeW * 0.42 * (1 - lid) + 0.5, 0, 0, Math.PI * 2); g.fill();
    }
    g.globalCompositeOperation = "lighter";
    const a = (0.35 + 0.45 * lv + 0.6 * R.flash + 0.15 * Math.sin(t * 2.1)) * lid * (online ? 1 : 0.4);
    const eg = g.createRadialGradient(cx, cy, 0, cx, cy, eyeW * 1.8);
    eg.addColorStop(0, `rgba(220,245,255,${Math.min(1, a)})`); eg.addColorStop(0.3, `rgba(60,180,255,${Math.min(1, a * 0.7)})`);
    eg.addColorStop(1, "rgba(60,180,255,0)");
    g.fillStyle = eg; g.fillRect(cx - eyeW * 2, cy - eyeW * 2, eyeW * 4, eyeW * 4);
    g.globalCompositeOperation = "source-over";
  }
  g.restore();

  // chest light pulses with his voice
  if (f.chest) {
    const cx = X(f.chest.x), cy = Y(f.chest.y), r = f.chest.r * w;
    g.save(); g.globalCompositeOperation = "lighter";
    const a = (0.45 + 0.55 * lv + 0.4 * R.flash) * (0.85 + 0.15 * Math.sin(t * 2.4)) * (online ? 1 : 0.4);
    const cg = g.createRadialGradient(cx, cy, 0, cx, cy, r * 2.6);
    cg.addColorStop(0, `rgba(235,250,255,${Math.min(1, a)})`); cg.addColorStop(0.35, `rgba(70,190,255,${a * 0.6})`);
    cg.addColorStop(1, "rgba(70,190,255,0)");
    g.fillStyle = cg; g.fillRect(cx - r * 3, cy - r * 3, r * 6, r * 6);
    g.restore();
  }

  // hologram: fine scanlines and a bright band sweeping down
  g.save();
  g.globalCompositeOperation = "destination-out";
  g.fillStyle = "rgba(0,0,0,0.16)";
  for (let y = 0; y < size; y += 3) g.fillRect(0, y, size, 1);
  g.globalCompositeOperation = "lighter";
  const band = ((t * 0.18) % 1.3) * size - size * 0.15;
  const bg = g.createLinearGradient(0, band - 30, 0, band + 30);
  bg.addColorStop(0, "rgba(80,190,255,0)"); bg.addColorStop(0.5, `rgba(80,190,255,${0.10 + 0.1 * lv})`); bg.addColorStop(1, "rgba(80,190,255,0)");
  g.fillStyle = bg; g.fillRect(0, band - 30, size, 60);
  // thinking: a ring of light circling the head
  if (R.think > 0.02) {
    g.strokeStyle = `rgba(90,200,255,${0.7 * R.think})`; g.lineWidth = 3;
    const a0 = t * 2.2;
    g.beginPath(); g.ellipse(size / 2, Y(f.eyes[0][1]) - h * 0.02, w * 0.42, h * 0.07, 0, a0, a0 + 1.5); g.stroke();
  }
  g.restore();
}

// ---------------------------------------------------------------- moving picture face
// The picture is laid over a 3D head shape (a rounded head with a nose and a neck) and drawn as
// a mesh with WebGL, so he really turns his head, nods and tilts. His eyes get there first and
// the head follows; he looks around on his own, looks up while thinking, faces you when woken,
// and follows your mouse pointer while it moves. The mesh is cut along the lips: the jaw drops
// with his real voice and the open mouth shows through. Same design as the Windows dock (Face.cs).

const PM = { yaw: 0, pitch: 0, vy: 0, vp: 0, gx: 0, gy: 0, vgx: 0, vgy: 0, ty: 0, tp: 0, next: 0.5,
  ptrX: 0, ptrY: 0, ptrAt: -1e9, glanceUntil: 0, glanceCool: 0, hold: null,
  mood: "calm", moodUntil: 0, idleSince: performance.now(),
  m: { tilt: 0, pitch: 0, glow: 1, lid: 1, bounce: 0, warm: 0 } };

// He doesn't stare at the mouse: when it starts moving after a rest he sometimes glances at it
// for a moment, then goes back to his own thoughts (and won't glance again for a while).
document.addEventListener("pointermove", (e) => {
  const now = performance.now();
  if (now - PM.ptrAt > 2500 && now > PM.glanceCool && Math.random() < 0.4) {
    PM.glanceUntil = now + 1100 + Math.random() * 1400;
    PM.glanceCool = now + 9000 + Math.random() * 9000;
  }
  PM.ptrX = e.clientX; PM.ptrY = e.clientY; PM.ptrAt = now;
}, { passive: true });

// moods: how he holds his head, how bright his eyes are, lids, little nods
const MOODS = {
  calm:      { tilt: 0,     pitch: 0,     glow: 1,    lid: 1,    bounce: 0,   warm: 0 },
  happy:     { tilt: 0.07,  pitch: -0.03, glow: 1.3,  lid: 0.8,  bounce: 1,   warm: 1 },
  curious:   { tilt: 0.13,  pitch: -0.02, glow: 1.15, lid: 1.05, bounce: 0,   warm: 0.3 },
  focused:   { tilt: 0,     pitch: 0.02,  glow: 1.2,  lid: 0.88, bounce: 0,   warm: 0 },
  concerned: { tilt: -0.06, pitch: 0.07,  glow: 0.75, lid: 0.85, bounce: 0,   warm: -0.6 },
  bored:     { tilt: -0.04, pitch: 0.1,   glow: 0.7,  lid: 0.7,  bounce: 0,   warm: -0.3 },
  surprised: { tilt: 0,     pitch: -0.07, glow: 1.7,  lid: 1.15, bounce: 0,   warm: 0.5 },
};
function pmSetMood(name, secs) {
  if (!MOODS[name]) return;
  PM.mood = name; PM.moodUntil = performance.now() + secs * 1000; PM.idleSince = performance.now();
}
// a feeling from what he says (chat or voice reply text)
function pmFeel(text) {
  const s = (text || "").toLowerCase();
  if (!s.trim()) return;
  if (/\b(sorry|can't|cannot|couldn't|unfortunately|not done|error|failed|problem)\b/.test(s)) pmSetMood("concerned", 6);
  else if (/(!|\b(haha|lol|great|awesome|nice|love|glad|perfect|done|ready)\b)/.test(s)) pmSetMood("happy", 6);
  else if (/\?\s*$/.test(s.trim()) || /\b(hmm|interesting|curious|wonder)\b/.test(s)) pmSetMood("curious", 5);
  else pmSetMood("calm", 4);
}

const pfSmooth = (a, b, x) => { const k = Math.max(0, Math.min(1, (x - a) / (b - a))); return k * k * (3 - 2 * k); };
const pfClamp = (v, a, b) => Math.max(a, Math.min(b, v));

// a critically damped spring (stable at any frame time)
function pmSpring(x, v, target, w, dt) {
  v = (v + w * w * dt * (target - x)) / (1 + 2 * w * dt + w * w * dt * dt);
  return [x + v * dt, v];
}

// where he looks: returns the head pose (radians) and how far the eyes lead (-1..1)
function pmUpdate(dt, R, cv) {
  const t = R.t;
  if (PM.hold) return PM.hold;                     // a fixed pose (for checking the look)
  const now = performance.now(), r = Math.random;

  // his mood: what's happening sets it; with nothing going on he drifts between moods himself
  if (R.flash > 0.6) pmSetMood("surprised", 0.9);
  else if (R.think > 0.5 && PM.mood !== "focused") pmSetMood("focused", 1.5);
  if (["awake", "hearing", "speaking", "thinking"].includes(R.state)) PM.idleSince = now;
  if (now > PM.moodUntil) {
    const idle = (now - PM.idleSince) / 1000;
    if (R.state === "awake" || R.state === "hearing") pmSetMood("focused", 2);
    else if (idle > 45 && r() < 0.6) pmSetMood("bored", 6 + r() * 8);
    else { const pick = r(); pmSetMood(pick < 0.2 ? "curious" : pick < 0.32 ? "happy" : "calm", 4 + r() * 7); PM.idleSince = now - idle * 1000; }
  }
  const goal = MOODS[PM.mood];
  for (const k in PM.m) PM.m[k] += (goal[k] - PM.m[k]) * Math.min(1, dt * 2.5);
  const m = PM.m;

  const rect = cv.getBoundingClientRect();
  if (now < PM.glanceUntil && rect.width > 0) {                         // a glance at the pointer
    const dx = (PM.ptrX - (rect.left + rect.width / 2)) / Math.max(200, window.innerWidth * 0.45);
    const dy = (PM.ptrY - (rect.top + rect.height * 0.38)) / Math.max(200, window.innerHeight * 0.5);
    PM.ty = pfClamp(dx, -1, 1) * 0.4;
    PM.tp = pfClamp(dy, -1, 1) * 0.2;
    PM.next = 0.6 + r() * 0.8;
  } else if ((PM.next -= dt) <= 0) {                                     // his own thoughts
    if (R.think > 0.5) {                           // thinking: up and to one side
      PM.ty = (r() < 0.5 ? -1 : 1) * (0.15 + r() * 0.2); PM.tp = -0.1 - r() * 0.1; PM.next = 0.9 + r() * 1.3;
    } else if (["awake", "hearing", "speaking"].includes(R.state)) {     // facing you
      PM.ty = (r() - 0.5) * 0.14; PM.tp = (r() - 0.5) * 0.08; PM.next = 1 + r() * 1.5;
    } else if (PM.mood === "bored") {              // slow, low looks
      PM.ty = (r() - 0.5) * 0.6; PM.tp = 0.05 + r() * 0.12; PM.next = 3 + r() * 4;
    } else if (PM.mood === "curious") {            // quick looks to the sides
      PM.ty = (r() < 0.5 ? -1 : 1) * (0.2 + r() * 0.3); PM.tp = (r() - 0.5) * 0.2; PM.next = 0.8 + r() * 1.4;
    } else if (r() < 0.35) {
      PM.ty = (r() - 0.5) * 0.06; PM.tp = (r() - 0.5) * 0.04; PM.next = 2 + r() * 3;
    } else {
      PM.ty = (r() - 0.5) * 0.85; PM.tp = (r() - 0.5) * 0.32; PM.next = 1.6 + r() * 3.4;
    }
  }
  [PM.gx, PM.vgx] = pmSpring(PM.gx, PM.vgx, PM.ty, 20, dt);              // eyes first
  [PM.gy, PM.vgy] = pmSpring(PM.gy, PM.vgy, PM.tp, 20, dt);
  [PM.yaw, PM.vy] = pmSpring(PM.yaw, PM.vy, PM.ty * 0.85, 4.2, dt);      // then the head
  [PM.pitch, PM.vp] = pmSpring(PM.pitch, PM.vp, PM.tp * 0.8, 4.2, dt);
  const talk = Math.min(1, PF.jaw * 1.5);
  const yaw = PM.yaw + 0.02 * Math.sin(t * 0.31) + 0.03 * talk * Math.sin(t * 1.7);
  const pitch = PM.pitch + m.pitch + 0.015 * Math.sin(t * 0.23) + 0.035 * talk * Math.sin(t * 5.1)
    - 0.03 * R.flash + 0.025 * m.bounce * Math.max(0, Math.sin(t * 5.5)) * (0.4 + talk);
  return { yaw, pitch, roll: -0.16 * yaw + m.tilt + 0.02 * Math.sin(t * 0.47),
    eyeX: pfClamp((PM.gx - PM.yaw) / 0.3, -1, 1), eyeY: pfClamp((PM.gy - PM.pitch) / 0.2, -1, 1),
    glow: m.glow, lid: m.lid, warm: m.warm };
}

// head shape from the marked eyes and mouth; X is in picture heights (0..aspect), Y 0..1
function pfGeometry(f) {
  const A = f.aspect, [e0, e1] = f.eyes;
  const d = Math.max(0.05, Math.hypot((e1[0] - e0[0]) * A, e1[1] - e0[1]));
  const eyY = (e0[1] + e1[1]) / 2, cx = ((e0[0] + e1[0]) / 2) * A;
  const mx = f.mouth.x * A, my = f.mouth.y, mw = Math.max(0.02, f.mouth.w * A);
  return { A, d, cx, eyY, cy: eyY - 0.07 * d, rx: 1.2 * d, ry: 1.46 * d, mx, my, mw,
    chinY: my + 0.5 * d, shY: my + 1.05 * d };
}
function pfDepth(G, X, Y) {
  const ex = (X - G.cx) / G.rx, ey = (Y - G.cy) / G.ry, e2 = ex * ex + ey * ey;
  let z = e2 < 1 ? 0.9 * G.rx * Math.sqrt(1 - e2) : 0;
  const noseY = G.eyY + (G.my - G.eyY) * 0.6;
  z += 0.1 * G.rx * Math.exp(-((X - G.cx) ** 2) / (2 * (0.13 * G.d) ** 2) - ((Y - noseY) ** 2) / (2 * (0.3 * G.d) ** 2));
  if (Y > G.cy) {                                                          // neck
    const k = Math.abs(X - G.cx) / (0.62 * G.rx);
    if (k < 1) z = Math.max(z, 0.5 * G.rx * Math.sqrt(1 - k * k) * (1 - pfSmooth(G.shY, G.shY + 0.8 * G.d, Y)));
  }
  return z;
}
// how much of the head's turn a point takes: the head all of it, the neck less, the body none
function pfWeight(G, X, Y) {
  const ex = (X - G.cx) / G.rx, ey = (Y - G.cy) / G.ry;
  const head = 1 - pfSmooth(1.0, 1.45, Math.sqrt(ex * ex + ey * ey));
  const neck = Y > G.cy
    ? (1 - pfSmooth(0.7, 1.2, Math.abs(X - G.cx) / (0.75 * G.rx))) * (1 - pfSmooth(G.chinY, G.shY, Y)) : 0;
  return Math.max(head, neck);
}

const PF_STRIDE = 11;          // X Y z weight jaw lift nx ny nz u v
function pfBuild(f) {
  const G = pfGeometry(f), NC = 36, NR = 36, xs = [], ys = [];
  for (let i = 0; i <= NC; i++) xs.push((i / NC) * G.A);
  for (let j = 0; j <= NR; j++) ys.push(j / NR);
  const snap = (arr, v) => {
    let b = 1;
    for (let i = 1; i < arr.length - 1; i++) if (Math.abs(arr[i] - v) < Math.abs(arr[b] - v)) b = i;
    arr[b] = v; return b;
  };
  const cL = snap(xs, G.mx - G.mw / 2), cR = snap(xs, G.mx + G.mw / 2), rM = snap(ys, G.my);
  const base = [];
  const vert = (X, Y, lip) => {
    const e = 0.004, z = pfDepth(G, X, Y);
    const gx = (pfDepth(G, X + e, Y) - pfDepth(G, X - e, Y)) / (2 * e);
    const gy = (pfDepth(G, X, Y + e) - pfDepth(G, X, Y - e)) / (2 * e);
    const n = Math.hypot(gx, gy, 1);
    const lens = Math.max(0, 1 - ((X - G.mx) / (G.mw / 2)) ** 2);
    let jaw = 0, lift = 0;
    if (lip) jaw = lens;
    else if (Y > G.my + 1e-6) {
      jaw = (1 - pfSmooth(0.3 * G.mw, 0.9 * G.mw, Math.abs(X - G.mx))) * (1 - pfSmooth(G.chinY, G.chinY + 0.5 * G.d, Y));
    } else if (Math.abs(Y - G.my) < 1e-6) lift = lens;
    base.push(X, Y, z, pfWeight(G, X, Y), jaw, lift, -gx / n, -gy / n, 1 / n, X / G.A, Y);
    return base.length / PF_STRIDE - 1;
  };
  const id = (i, j) => j * (NC + 1) + i;
  for (let j = 0; j <= NR; j++) for (let i = 0; i <= NC; i++) vert(xs[i], ys[j], false);
  const lower = new Map();
  if (cR - cL >= 2) for (let i = cL + 1; i < cR; i++) lower.set(i, vert(xs[i], ys[rM], true));
  const idx = [];
  for (let j = 0; j < NR; j++) {
    for (let i = 0; i < NC; i++) {
      let a = id(i, j), b = id(i + 1, j);
      const c = id(i, j + 1), d = id(i + 1, j + 1);
      if (j === rM) { a = lower.get(i) ?? a; b = lower.get(i + 1) ?? b; }  // below the lips hangs on the jaw
      idx.push(a, c, b, b, c, d);
    }
  }
  const upperLip = [], lowerLip = [];
  for (let i = cL; i <= cR; i++) { upperLip.push(id(i, rM)); lowerLip.push(lower.get(i) ?? id(i, rM)); }
  const count = base.length / PF_STRIDE;
  // for the build-up: where each point flies in from, and when (top first, a little random)
  const rnd = new Float32Array(count * 3);
  for (let k = 0; k < count; k++) {
    const a = Math.random() * Math.PI * 2, d = 0.25 + Math.random() * 0.55;
    rnd[k * 3] = Math.cos(a) * d; rnd[k * 3 + 1] = Math.sin(a) * d;
    rnd[k * 3 + 2] = 0.6 * base[k * PF_STRIDE + 10] + 0.25 * Math.random();
  }
  return { G, f, base: Float32Array.from(base), count, idx: Uint16Array.from(idx), upperLip, lowerLip,
    out: new Float32Array(count * 4), rnd, NC, NR, alpha: new Float32Array(count).fill(1) };
}

// turn one point with the head: returns [X, Y, depth, shade]
function pfTurn(G, pose, X, Y, z, w, nx, ny, nz) {
  const py0 = G.chinY, pz0 = -0.4 * G.rx, F = 2.6;
  let dx = X - G.cx, dy = Y - py0, dz = z - pz0, ax = nx, ay = ny, az = nz;
  if (w > 0.001) {
    let c = Math.cos(w * pose.roll), s = Math.sin(w * pose.roll), q;
    q = dx * c - dy * s; dy = dx * s + dy * c; dx = q;
    q = ax * c - ay * s; ay = ax * s + ay * c; ax = q;
    c = Math.cos(w * pose.pitch); s = Math.sin(w * pose.pitch);
    q = dy * c + dz * s; dz = -dy * s + dz * c; dy = q;
    q = ay * c + az * s; az = -ay * s + az * c; ay = q;
    c = Math.cos(w * pose.yaw); s = Math.sin(w * pose.yaw);
    q = dx * c + dz * s; dz = -dx * s + dz * c; dx = q;
    q = ax * c + az * s; az = -ax * s + az * c; ax = q;
  }
  const zr = pz0 + dz, k = (F - z) / (F - zr);
  return [G.cx + dx * k, G.cy + (py0 + dy - G.cy) * k, zr, pfClamp(1 + 1.1 * (az - nz), 0.45, 1.1)];
}

function pfDeform(M, pose, drop) {
  const B = M.base, o = M.out;
  for (let k = 0; k < M.count; k++) {
    const b = k * PF_STRIDE;
    const r = pfTurn(M.G, pose, B[b], B[b + 1] + drop * B[b + 4] - 0.2 * drop * B[b + 5], B[b + 2], B[b + 3],
      B[b + 6], B[b + 7], B[b + 8]);
    o[k * 4] = r[0]; o[k * 4 + 1] = r[1]; o[k * 4 + 2] = r[2]; o[k * 4 + 3] = r[3];
  }
}
function pfPoint(M, pose, X, Y, lift = 0.01) {
  const G = M.G;
  return pfTurn(G, pose, X, Y, pfDepth(G, X, Y) + lift, pfWeight(G, X, Y), 0, 0, 1);
}

// --- WebGL -----------------------------------------------------------------------------------
const PG = { gl: null, cv: null, failed: false, img: null, mesh: null, verts: null };

function pgInit() {
  try {
    const cv = document.createElement("canvas");
    const gl = cv.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: true, depth: true,
      preserveDrawingBuffer: true });
    if (!gl) throw new Error("no webgl");
    const sh = (type, src) => {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    const prog = gl.createProgram();
    // a_f: how far this point has built up (fades in, glowing cyan while it arrives)
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, "attribute vec4 a_p;attribute vec2 a_uv;attribute float a_f;" +
      "varying vec2 v_uv;varying float v_s;varying float v_f;" +
      "void main(){v_uv=a_uv;v_s=a_p.w;v_f=a_f;gl_Position=vec4(a_p.xyz,1.0);}"));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, "precision mediump float;uniform sampler2D u_t;uniform float u_a;" +
      "varying vec2 v_uv;varying float v_s;varying float v_f;void main(){vec4 c=texture2D(u_t,v_uv);if(c.a<0.02)discard;" +
      "vec3 rgb=mix(vec3(0.35,0.85,1.0)*c.a,c.rgb,v_f)*v_s;" +
      "gl_FragColor=vec4(rgb,c.a)*u_a*v_f;}"));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error("link");
    gl.useProgram(prog);
    PG.loc = { p: gl.getAttribLocation(prog, "a_p"), uv: gl.getAttribLocation(prog, "a_uv"),
      f: gl.getAttribLocation(prog, "a_f"), a: gl.getUniformLocation(prog, "u_a") };
    PG.pbuf = gl.createBuffer(); PG.uvbuf = gl.createBuffer(); PG.ibuf = gl.createBuffer();
    PG.fbuf = gl.createBuffer();
    PG.tex = gl.createTexture();
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    PG.gl = gl; PG.cv = cv;
    return true;
  } catch (e) {
    console.warn("moving face needs WebGL, using the still picture:", e);
    PG.failed = true;
    return false;
  }
}

function pgPrepare(img, info) {
  const gl = PG.gl;
  if (PG.img !== img) {
    gl.bindTexture(gl.TEXTURE_2D, PG.tex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    PG.img = img;
  }
  if (!PG.mesh || PG.mesh.f !== info) {
    const M = pfBuild(info);
    const uv = new Float32Array(M.count * 2);
    for (let k = 0; k < M.count; k++) { uv[k * 2] = M.base[k * PF_STRIDE + 9]; uv[k * 2 + 1] = M.base[k * PF_STRIDE + 10]; }
    gl.bindBuffer(gl.ARRAY_BUFFER, PG.uvbuf); gl.bufferData(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, PG.ibuf); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, M.idx, gl.STATIC_DRAW);
    PG.verts = new Float32Array(M.count * 4);
    PG.fade = new Float32Array(M.count).fill(1);
    PG.fadeFull = true;
    gl.bindBuffer(gl.ARRAY_BUFFER, PG.fbuf); gl.bufferData(gl.ARRAY_BUFFER, PG.fade, gl.DYNAMIC_DRAW);
    try {                                   // how solid the picture is at each point
      const S = 96, c = document.createElement("canvas"); c.width = c.height = S;
      const q = c.getContext("2d", { willReadFrequently: true }); q.drawImage(img, 0, 0, S, S);
      const px = q.getImageData(0, 0, S, S).data;
      for (let k = 0; k < M.count; k++) {
        const u = pfClamp(Math.floor(M.base[k * PF_STRIDE + 9] * S), 0, S - 1);
        const v = pfClamp(Math.floor(M.base[k * PF_STRIDE + 10] * S), 0, S - 1);
        M.alpha[k] = px[(v * S + u) * 4 + 3] / 255;
      }
    } catch (e) { /* a tainted canvas: keep alpha 1 */ }
    PG.mesh = M;
  }
}

function drawPhotoAvatar(cv, size, R, online, dt) {
  if (PG.failed || (!PG.gl && !pgInit()) || PG.gl.isContextLost()) return drawPhotoFlat(cv, size, R, online, dt);
  const img = PF.img, f = PF.info, gl = PG.gl;
  pgPrepare(img, f);
  const M = PG.mesh, G = M.G;
  const g = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== size * dpr) { cv.width = cv.height = size * dpr; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, size, size);
  const t = R.t, lv = R.level;
  pfLife(dt, lv);
  const pose = pmUpdate(dt, R, cv);
  // build-up: he puts himself together when the picture loads and when he comes back online
  if (online && !PF.wasOnline && !PF_CALM) PF.build = 0;
  PF.wasOnline = online;
  if (PF.build < 1) PF.build = Math.min(1, PF.build + dt / 2.8);
  const B = PF.build, building = B < 1, ov = pfSmooth(0.75, 1, B);

  // fit the picture, breathing gently
  const breath = 1 + 0.008 * Math.sin(t * 1.3);
  const h = size * 0.98 * breath, w = h * G.A;
  const x0 = (size - w) / 2 + (PF.glitch > 0 ? (Math.random() - 0.5) * 8 : 0);
  const y0 = (size - h) / 2 + size * 0.01 + 1.5 * Math.sin(t * 1.3);
  const SX = (X) => x0 + X * h, SY = (Y) => y0 + Y * h;
  const power = (online ? 1 : 0.55) * (0.88 + 0.12 * Math.sin(t * 1.3) + 0.25 * lv + 0.35 * R.flash);
  const drop = PF.jaw * 0.032;

  // the turned head, drawn by the graphics card
  pfDeform(M, pose, drop);
  const o = M.out, V = PG.verts;
  for (let k = 0; k < M.count; k++) {
    V[k * 4] = (SX(o[k * 4]) / size) * 2 - 1;
    V[k * 4 + 1] = 1 - (SY(o[k * 4 + 1]) / size) * 2;
    V[k * 4 + 2] = pfClamp(-o[k * 4 + 2], -0.99, 0.99);
    V[k * 4 + 3] = o[k * 4 + 3];
  }
  const F = PG.fade, rnd = M.rnd;
  if (building) {                       // each point flies in from its own direction, top first
    if (!PG.prog || PG.prog.length !== M.count) PG.prog = new Float32Array(M.count);
    for (let k = 0; k < M.count; k++) {
      const p = pfClamp((B * 1.35 - rnd[k * 3 + 2]) / 0.45, 0, 1), e = 1 - (1 - p) ** 3, off = 1 - e;
      V[k * 4] += off * rnd[k * 3] * 0.5;
      V[k * 4 + 1] += off * (rnd[k * 3 + 1] * 0.5 + 0.15);
      F[k] = e; PG.prog[k] = p;
    }
    PG.fadeFull = false;
  } else if (!PG.fadeFull) { F.fill(1); }
  const W = Math.round(size * dpr);
  if (PG.cv.width !== W) { PG.cv.width = PG.cv.height = W; }
  gl.viewport(0, 0, W, W);
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.bindBuffer(gl.ARRAY_BUFFER, PG.pbuf); gl.bufferData(gl.ARRAY_BUFFER, V, gl.DYNAMIC_DRAW);
  gl.enableVertexAttribArray(PG.loc.p); gl.vertexAttribPointer(PG.loc.p, 4, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, PG.uvbuf);
  gl.enableVertexAttribArray(PG.loc.uv); gl.vertexAttribPointer(PG.loc.uv, 2, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, PG.fbuf);
  if (building || !PG.fadeFull) { gl.bufferData(gl.ARRAY_BUFFER, F, gl.DYNAMIC_DRAW); PG.fadeFull = !building; }
  if (PG.loc.f >= 0) { gl.enableVertexAttribArray(PG.loc.f); gl.vertexAttribPointer(PG.loc.f, 1, gl.FLOAT, false, 0, 0); }
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, PG.ibuf);
  gl.bindTexture(gl.TEXTURE_2D, PG.tex);
  gl.uniform1f(PG.loc.a, Math.min(1, 0.92 * power + 0.1) * (PF.glitch > 0 ? 0.75 : 1));
  gl.drawElements(gl.TRIANGLES, M.idx.length, gl.UNSIGNED_SHORT, 0);

  // the open mouth shows through the cut along the lips
  if (drop > 0.0012) {
    const P = (k) => [SX(o[k * 4]), SY(o[k * 4 + 1])];
    g.save();
    g.beginPath();
    M.upperLip.forEach((k, i) => { const [x, y] = P(k); i ? g.lineTo(x, y) : g.moveTo(x, y); });
    for (let i = M.lowerLip.length - 1; i >= 0; i--) { const [x, y] = P(M.lowerLip[i]); g.lineTo(x, y); }
    g.closePath();
    g.fillStyle = "rgba(2,6,14,0.96)"; g.fill();
    g.clip();
    const [mx, my] = P(M.upperLip[M.upperLip.length >> 1]);
    const inner = g.createRadialGradient(mx, my + drop * h * 0.5, 0, mx, my + drop * h * 0.5, G.mw * h * 0.5);
    inner.addColorStop(0, `rgba(90,190,255,${0.4 * PF.jaw})`); inner.addColorStop(1, "rgba(90,190,255,0)");
    g.fillStyle = inner; g.fillRect(mx - G.mw * h, my - G.mw * h, G.mw * h * 2, G.mw * h * 2);
    g.restore();
  }
  g.drawImage(PG.cv, 0, 0, size, size);

  if (building) {                       // wireframe lines and a scan line while he assembles
    const NC = M.NC, NR = M.NR, P = PG.prog, A = M.alpha;
    const gx = (k) => (V[k * 4] + 1) * 0.5 * size, gy = (k) => (1 - V[k * 4 + 1]) * 0.5 * size;
    const lit = (k) => A[k] * Math.sin(Math.PI * P[k]);
    g.save(); g.globalCompositeOperation = "lighter"; g.lineWidth = 1;
    for (let j = 0; j <= NR; j++) {
      for (let i = 0; i <= NC; i++) {
        const k = j * (NC + 1) + i;
        for (const n of [i < NC ? k + 1 : -1, j < NR ? k + NC + 1 : -1]) {
          if (n < 0) continue;
          const a = Math.min(lit(k), lit(n));
          if (a < 0.05) continue;
          g.strokeStyle = `rgba(110,215,255,${0.55 * a})`;
          g.beginPath(); g.moveTo(gx(k), gy(k)); g.lineTo(gx(n), gy(n)); g.stroke();
        }
      }
    }
    const fy = y0 + pfClamp((B * 1.35 - 0.35) / 0.6, 0, 1) * h;
    const sg = g.createLinearGradient(0, fy - 14, 0, fy + 14);
    sg.addColorStop(0, "rgba(120,220,255,0)"); sg.addColorStop(0.5, `rgba(170,235,255,${0.55 * (1 - ov)})`);
    sg.addColorStop(1, "rgba(120,220,255,0)");
    g.fillStyle = sg; g.fillRect(x0, fy - 14, w, 28);
    g.restore();
  }

  // eyes: lids when blinking or in a mood, glow with his voice and feelings
  const lid = Math.min(PF.blink > 0 ? Math.abs(PF.blink * 2 - 1) : 1, pose.lid);
  const wm = pfClamp(pose.warm, -1, 1);   // warm = happier gold-white, cool = deeper blue
  const ec = (r, gg, b) => wm >= 0
    ? [r + (255 - r) * wm * 0.6, gg + (215 - gg) * wm * 0.5, b + (150 - b) * wm * 0.5]
    : [r * (1 + wm * 0.5), gg * (1 + wm * 0.3), b];
  const [e1r, e1g, e1b] = ec(160, 225, 255).map(Math.round), [e2r, e2g, e2b] = ec(60, 180, 255).map(Math.round);
  const eyeW = h * G.A * 0.055;
  for (const [ex, ey] of f.eyes) {
    const p = pfPoint(M, pose, ex * G.A, ey);
    const cx = SX(p[0]), cy = SY(p[1]);
    if (lid < 0.95) {
      g.fillStyle = "rgba(8,22,44,0.92)";
      g.beginPath(); g.ellipse(cx, cy, eyeW, eyeW * 0.42 * (1 - lid) + 0.5, -pose.roll, 0, Math.PI * 2); g.fill();
    }
    g.save(); g.globalCompositeOperation = "lighter";
    const a = (0.35 + 0.45 * lv + 0.6 * R.flash + 0.15 * Math.sin(t * 2.1)) * Math.min(1, lid) * pose.glow
      * (online ? 1 : 0.4) * ov;
    const eg = g.createRadialGradient(cx, cy, 0, cx, cy, eyeW * 1.8);
    eg.addColorStop(0, `rgba(${e1r},${e1g},${e1b},${Math.min(1, a * 0.7)})`);
    eg.addColorStop(0.3, `rgba(${e2r},${e2g},${e2b},${Math.min(1, a * 0.55)})`);
    eg.addColorStop(1, `rgba(${e2r},${e2g},${e2b},0)`);
    g.fillStyle = eg; g.fillRect(cx - eyeW * 2, cy - eyeW * 2, eyeW * 4, eyeW * 4);
    if (lid > 0.4) {                                  // the pupil light that looks around
      const px = cx + pose.eyeX * eyeW * 0.45, py = cy + pose.eyeY * eyeW * 0.18;
      const pg = g.createRadialGradient(px, py, 0, px, py, eyeW * 0.5);
      pg.addColorStop(0, `rgba(235,250,255,${Math.min(1, a * 1.1)})`); pg.addColorStop(1, "rgba(120,210,255,0)");
      g.fillStyle = pg; g.fillRect(px - eyeW, py - eyeW, eyeW * 2, eyeW * 2);
    }
    g.restore();
  }

  // chest light pulses with his voice
  if (f.chest) {
    const p = pfPoint(M, pose, f.chest.x * G.A, f.chest.y, 0);
    const cx = SX(p[0]), cy = SY(p[1]), r = f.chest.r * w;
    g.save(); g.globalCompositeOperation = "lighter";
    const a = (0.45 + 0.55 * lv + 0.4 * R.flash) * (0.85 + 0.15 * Math.sin(t * 2.4)) * (online ? 1 : 0.4) * ov;
    const cg = g.createRadialGradient(cx, cy, 0, cx, cy, r * 2.6);
    cg.addColorStop(0, `rgba(235,250,255,${Math.min(1, a)})`); cg.addColorStop(0.35, `rgba(70,190,255,${a * 0.6})`);
    cg.addColorStop(1, "rgba(70,190,255,0)");
    g.fillStyle = cg; g.fillRect(cx - r * 3, cy - r * 3, r * 6, r * 6);
    g.restore();
  }

  // hologram: fine scanlines and a bright band sweeping down
  g.save();
  g.globalCompositeOperation = "destination-out";
  g.fillStyle = "rgba(0,0,0,0.16)";
  for (let y = 0; y < size; y += 3) g.fillRect(0, y, size, 1);
  g.globalCompositeOperation = "lighter";
  const band = ((t * 0.18) % 1.3) * size - size * 0.15;
  const bg = g.createLinearGradient(0, band - 30, 0, band + 30);
  bg.addColorStop(0, "rgba(80,190,255,0)"); bg.addColorStop(0.5, `rgba(80,190,255,${0.10 + 0.1 * lv})`); bg.addColorStop(1, "rgba(80,190,255,0)");
  g.fillStyle = bg; g.fillRect(0, band - 30, size, 60);
  // thinking: a ring of light circling the head (it turns with him)
  if (R.think > 0.02) {
    const top = pfPoint(M, pose, G.cx, G.cy - G.ry * 0.55, 0.0);
    g.strokeStyle = `rgba(90,200,255,${0.7 * R.think * ov})`; g.lineWidth = 3;
    const a0 = t * 2.2;
    g.beginPath(); g.ellipse(SX(top[0]), SY(top[1]), G.rx * h * 1.5, G.rx * h * 0.25, -pose.roll, a0, a0 + 1.5); g.stroke();
  }
  g.restore();
}
