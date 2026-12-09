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
