// The trading city: one tower per bot around the Risk Control dome. Hand-drawn on a canvas.
// Every visual comes from the real state: a stopped bot is dark, a watching bot has lit windows,
// a pending signal shows an amber beacon, an open position a green (long) / red (short) beam, an
// error flashes red. Nothing moves unless a bot is running.
"use strict";

const City = (() => {
  const cv = document.getElementById("city");
  const ctx = cv.getContext("2d");
  let state = null, hits = [], hover = null, onSelect = () => {}, raf = 0, t0 = performance.now();

  const COL = {
    stopped: "#3a3566", watching: "#4fe3ff", signal: "#ffb547", in_position: "#38e08c",
    paused: "#8f8ab8", stopping: "#ffb547", error: "#ff4d6d",
  };
  const LABEL = {
    stopped: "stopped", watching: "watching for a setup", signal: "signal approved, filling next bar",
    in_position: "in a position", paused: "paused", stopping: "closing, then stopping", error: "error",
  };

  // deterministic "random" so the skyline and stars don't jump between frames
  function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

  function size() {
    const r = cv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    cv.width = Math.max(1, r.width * d); cv.height = Math.max(1, r.height * d);
    ctx.setTransform(d, 0, 0, d, 0, 0);
    return [r.width, r.height];
  }

  function backdrop(w, h, horizon) {
    const g = ctx.createLinearGradient(0, 0, 0, horizon);
    g.addColorStop(0, "#0a0630"); g.addColorStop(1, "#3a1a9a");
    ctx.fillStyle = g; ctx.fillRect(0, 0, w, horizon);
    const r = rng(7);
    ctx.fillStyle = "#ffffffaa";
    for (let i = 0; i < 90; i++) { const x = r() * w, y = r() * horizon * 0.8, s = r() * 1.6 + .3; ctx.fillRect(x, y, s, s); }
    // far skyline (scenery, not data)
    const r2 = rng(42);
    for (let x = -10; x < w; ) {
      const bw = 26 + r2() * 46, bh = 30 + r2() * horizon * 0.45;
      ctx.fillStyle = "#170d4f"; ctx.fillRect(x, horizon - bh, bw, bh);
      ctx.fillStyle = "#ffd36a33";
      for (let wy = horizon - bh + 8; wy < horizon - 6; wy += 11)
        for (let wx = x + 5; wx < x + bw - 6; wx += 9) if (r2() > .72) ctx.fillRect(wx, wy, 3, 5);
      x += bw + 4 + r2() * 10;
    }
    const f = ctx.createLinearGradient(0, horizon, 0, h);
    f.addColorStop(0, "#1b1170"); f.addColorStop(1, "#06041a");
    ctx.fillStyle = f; ctx.fillRect(0, horizon, w, h - horizon);
    ctx.strokeStyle = "#7c6cff40"; ctx.lineWidth = 1;
    for (let i = -20; i <= 20; i++) { ctx.beginPath(); ctx.moveTo(w / 2 + i * 14, horizon); ctx.lineTo(w / 2 + i * w * .09, h); ctx.stroke(); }
    for (let k = 1; k < 14; k++) { const y = horizon + (h - horizon) * Math.pow(k / 14, 1.8); ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
  }

  function dome(x, y, rad, danger, t) {
    const c = danger ? "#ff4d6d" : "#4fe3ff";
    ctx.save();
    ctx.shadowColor = c; ctx.shadowBlur = danger ? 30 + 10 * Math.sin(t * 4) : 22;
    ctx.fillStyle = danger ? "#4a0e22" : "#0f2b56";
    ctx.beginPath(); ctx.ellipse(x, y, rad * 1.5, rad * .42, 0, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(x, y, rad, Math.PI, 0); ctx.fillStyle = danger ? "#ff4d6d55" : "#bfe9ff55"; ctx.fill();
    ctx.strokeStyle = c; ctx.lineWidth = 1.5; ctx.stroke();
    for (let a = 1; a < 6; a++) { ctx.beginPath(); ctx.moveTo(x - rad + a * rad / 3, y); ctx.lineTo(x, y - rad); ctx.globalAlpha = .35; ctx.stroke(); }
    ctx.restore();
    ctx.fillStyle = danger ? "#ffb3c1" : "#bfe9ff"; ctx.font = "600 11px Segoe UI"; ctx.textAlign = "center";
    ctx.fillText(danger ? "RISK CONTROL · TRADING BLOCKED" : "RISK CONTROL", x, y + rad * .42 + 16);
  }

  function tower(b, x, base, scale, t, selected) {
    const st = b.status, col = b.killed ? COL.error : COL[st] || COL.stopped;
    const live = st !== "stopped" && st !== "error";
    const w = 44 * scale, floors = 9, fh = 15 * scale, h = floors * fh, side = 14 * scale;
    // side + front faces
    ctx.fillStyle = "#120c3e";
    ctx.beginPath(); ctx.moveTo(x + w / 2, base); ctx.lineTo(x + w / 2 + side, base - side * .6);
    ctx.lineTo(x + w / 2 + side, base - h - side * .6); ctx.lineTo(x + w / 2, base - h); ctx.fill();
    const g = ctx.createLinearGradient(x - w / 2, 0, x + w / 2, 0);
    g.addColorStop(0, "#1d1460"); g.addColorStop(1, "#2a1d82");
    ctx.fillStyle = g; ctx.fillRect(x - w / 2, base - h, w, h);
    ctx.strokeStyle = selected ? "#ffffff" : col + "88"; ctx.lineWidth = selected ? 2 : 1;
    ctx.strokeRect(x - w / 2, base - h, w, h);
    // windows: lit only while the bot runs
    const r = rng(b.id.length * 97 + b.id.charCodeAt(0));
    for (let f = 0; f < floors; f++) for (let c = 0; c < 4; c++) {
      const on = live && r() > .25, wx = x - w / 2 + 6 * scale + c * 9.5 * scale, wy = base - h + 5 * scale + f * fh;
      ctx.fillStyle = on ? (st === "paused" ? "#8f8ab899" : "#fff3c4cc") : "#ffffff14";
      ctx.fillRect(wx, wy, 5 * scale, 8 * scale);
    }
    // beacon / beam
    const topY = base - h;
    if (st === "in_position" && b.position) {
      const c = b.position.direction === "long" ? COL.in_position : COL.error;
      const beam = ctx.createLinearGradient(0, topY - 140 * scale, 0, topY);
      beam.addColorStop(0, c + "00"); beam.addColorStop(1, c + "cc");
      ctx.fillStyle = beam; ctx.fillRect(x - 5 * scale, topY - 140 * scale, 10 * scale, 140 * scale);
    }
    const pulse = live ? .55 + .45 * Math.sin(t * (st === "signal" ? 6 : 2) + x) : .25;
    ctx.save(); ctx.shadowColor = col; ctx.shadowBlur = live ? 18 * pulse : 0;
    ctx.fillStyle = col; ctx.globalAlpha = st === "error" ? (Math.sin(t * 8) > 0 ? 1 : .2) : Math.max(.35, pulse);
    ctx.beginPath(); ctx.arc(x, topY - 8 * scale, 5 * scale, 0, Math.PI * 2); ctx.fill(); ctx.restore();
    ctx.strokeStyle = col + "aa"; ctx.beginPath(); ctx.ellipse(x, topY - 8 * scale, 16 * scale, 4 * scale, 0, 0, Math.PI * 2); ctx.stroke();
    // label card (real numbers only)
    const lines = [b.config.name, b.killed ? "KILL SWITCH ON" : LABEL[st] || st];
    const p = b.today.trades ? `${b.today.trades} trade${b.today.trades > 1 ? "s" : ""} today · ${fmt$(b.today.pnl)}` : "no trades today";
    lines.push(p);
    if (b.position) lines.push(`${b.position.direction} ${b.position.qty} @ ${b.position.entry.toFixed(2)}`);
    ctx.font = `600 ${11 * Math.max(.85, scale)}px Segoe UI`;
    const lw = Math.max(...lines.map(s => ctx.measureText(s).width)) + 16, lh = lines.length * 14 + 10;
    const ly = topY - (st === "in_position" ? 150 : 34) * scale - lh;
    ctx.fillStyle = "#0b0830e6"; ctx.strokeStyle = col + "cc"; ctx.lineWidth = 1;
    roundRect(x - lw / 2, ly, lw, lh, 7); ctx.fill(); ctx.stroke();
    ctx.textAlign = "center";
    lines.forEach((s, i) => { ctx.fillStyle = i === 0 ? col : i === 2 && b.today.pnl ? (b.today.pnl > 0 ? "#38e08c" : "#ff4d6d") : "#d8d4ff"; ctx.fillText(s, x, ly + 17 + i * 14); });
    ctx.beginPath(); ctx.moveTo(x, ly + lh); ctx.lineTo(x, topY - 14 * scale); ctx.strokeStyle = col + "55"; ctx.stroke();
    hits.push({ id: b.id, x0: x - Math.max(w, lw) / 2, x1: x + Math.max(w, lw) / 2, y0: ly, y1: base });
  }

  function roundRect(x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  function fmt$(v) { return (v >= 0 ? "+$" : "-$") + Math.abs(v).toFixed(2); }

  function visible() { return cv.offsetWidth > 50 && cv.offsetHeight > 50; }

  function draw() {
    if (!visible()) return;  // hidden tab: nothing to draw (and 0x0 sizes would break the maths)
    const [w, h] = size(), t = (performance.now() - t0) / 1000, horizon = h * .42;
    hits = [];
    backdrop(w, h, horizon);
    if (!state) return;
    const danger = state.global_kill || !!state.halt;
    const cx = w / 2, cy = horizon + (h - horizon) * .55;
    const bots = state.bots;
    // towers behind the dome first (smaller, higher), then in front
    const placed = bots.map((b, i) => {
      const a = Math.PI + (i + 1) * Math.PI / (bots.length + 1);   // arc behind the dome
      const ex = Math.cos(a) * w * .38, ey = Math.sin(a) * (h - horizon) * .42;
      const base = cy + ey + 10, scale = .8 + (base - horizon) / (h - horizon) * .5;
      return { b, x: cx + ex, base, scale };
    }).sort((p, q) => p.base - q.base);
    placed.forEach(p => tower(p.b, p.x, p.base, p.scale, t, p.b.id === hover || p.b.id === City.selected));
    dome(cx, cy + 30, Math.min(w, h) * .09, danger, t);
    const hint = document.getElementById("cityHint");
    if (!bots.length) hint.textContent = "No bots yet. Create one on the Setup Card: its tower appears here.";
    else if (!bots.some(b => b.status !== "stopped" && b.status !== "error")) hint.textContent = "Every bot is stopped, so the city is dark. Start one on the Dashboard.";
    else hint.textContent = "";
  }

  function loop() {
    draw();
    const running = state && state.bots.some(b => b.status !== "stopped");
    raf = running && !document.hidden && visible() ? requestAnimationFrame(loop) : 0;
  }

  cv.addEventListener("mousemove", e => {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const h = hits.slice().reverse().find(k => x >= k.x0 && x <= k.x1 && y >= k.y0 && y <= k.y1);
    const id = h ? h.id : null;
    if (id !== hover) { hover = id; if (!raf) draw(); }
  });
  cv.addEventListener("click", () => { if (hover) onSelect(hover); });
  window.addEventListener("resize", () => { if (!raf) draw(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !raf) loop(); });

  return {
    selected: null,
    update(s) { state = s; if (!raf) loop(); },
    onSelect(fn) { onSelect = fn; },
    redraw() { if (!raf) loop(); },
  };
})();
