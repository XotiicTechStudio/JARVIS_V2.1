// Stock Market World dashboard. Every number shown comes from the Worlds API (real records).
"use strict";

const $ = id => document.getElementById(id);
// the 3D city (city3d.js) sets window.City; if 3D could not load, the rest of the page still works
window.City = window.City || { selected: null, update() {}, event() {}, redraw() {}, onSelect() {}, open() {} };
let S = null, STRATS = null, PROFILES = null, editing = null;

async function api(path, opts = {}) {
  const o = { ...opts, headers: { "X-Worlds": "1", ...(opts.body ? { "Content-Type": "application/json" } : {}) } };
  if (opts.body && typeof opts.body !== "string") o.body = JSON.stringify(opts.body);
  const r = await fetch(path, o);
  const j = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(j.error || j || r.statusText);
  return j;
}
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = v => v == null ? "—" : (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signed = v => v == null ? "—" : (v > 0 ? "+" : "") + money(v);
const cls = v => v > 0 ? "pos" : v < 0 ? "neg" : "";
const pct = v => v == null ? "—" : v.toFixed(1) + "%";
// market times are shown in New York time (the exchange's clock), whatever this PC's time zone is
const ET = "America/New_York";
const time = iso => iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", timeZone: ET }) : "";
const when = iso => iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: ET }) + " ET" : "";

function confirmBox(text) {
  return new Promise(res => {
    $("confirmText").textContent = text;
    const d = $("confirm");
    d.onclose = () => res(d.returnValue === "yes");
    d.showModal();
  });
}

// --- tabs -----------------------------------------------------------------------------------
let tab = "city";
$("tabs").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  tab = b.dataset.tab;
  document.querySelectorAll("#tabs button").forEach(x => x.classList.toggle("on", x === b));
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("on", x.id === "tab-" + tab));
  if (tab === "trades") loadTrades();
  if (tab === "perf") loadPerf();
  if (tab === "charts") loadChart();
  if (tab === "city") City.redraw();
  if (tab === "broker" && window.Broker) Broker.load();
  if (tab === "lab" && window.Lab) Lab.load();
  if (tab === "brain" && window.Brain) Brain.load();
});
function go(name) { document.querySelector(`#tabs button[data-tab="${name}"]`).click(); }

// --- state ----------------------------------------------------------------------------------
async function refresh() {
  try {
    S = await api("/api/state");
    $("connPill").textContent = "connected"; $("connPill").className = "pill";
    render();
  } catch (e) {
    $("connPill").textContent = "offline: " + e.message; $("connPill").className = "pill bad";
  }
}

function render() {
  const a = S.account;
  $("acct").innerHTML = `<div><span>EQUITY</span>${money(a.equity)}</div><div><span>TODAY REALIZED</span><b class="${cls(a.realized_today)}">${signed(a.realized_today)}</b></div><div><span>UNREALIZED</span><b class="${cls(a.unrealized)}">${signed(a.unrealized)}</b></div>`;
  const f = S.feed;
  $("feedPill").textContent = f ? `${f.mode.toUpperCase()} · ${f.source}${f.realtime ? "" : " · not live"}` : "No data feed";
  $("feedPill").className = "pill" + (f ? "" : " bad");
  const k = $("killBtn");
  const bk = S.broker, mp = $("modePill");
  mp.textContent = S.live_trading ? "LIVE · REAL MONEY" : bk?.mode === "live" ? "LIVE MODE · NOT ARMED" : bk?.mode === "alpaca-paper" ? "ALPACA PAPER" : "PAPER TRADING";
  mp.classList.toggle("live", !!S.live_trading);
  if (window.Broker) Broker.state(S);
  k.textContent = S.global_kill ? "KILL SWITCH ON" : "KILL SWITCH"; k.classList.toggle("on", S.global_kill);
  const ban = $("banner");
  if (S.global_kill || S.halt) {
    ban.hidden = false;
    ban.innerHTML = S.global_kill
      ? `<b>Global kill switch is ON.</b> <span>${esc(S.kill_policy)}</span> <button id="killOff">Turn off</button>`
      : `<b>Trading halted:</b> <span>${esc(S.halt)}</span> <button id="resumeBtn">Resume</button>`;
    $("killOff")?.addEventListener("click", () => setKill(false));
    $("resumeBtn")?.addEventListener("click", async () => { await api("/api/resume", { method: "POST", body: {} }); refresh(); });
  } else ban.hidden = true;
  City.update(S);
  renderCards();
  fillBotSelects();
  if (!$("dCash").value) $("dCash").value = a.start_cash;
  $("dInfo").textContent = f ? `Loaded: ${f.source} (${f.symbols.join(", ")}), ${f.mode}, ${f.timezone}.` : "No feed loaded.";
}

const ST_COL = { stopped: "#4a3036", watching: "#ffd6dc", signal: "#ffb547", in_position: "#38e08c", paused: "#a88a90", stopping: "#ffb547", error: "#ff4d6d" };

function renderCards() {
  const bots = S.bots;
  const trades = bots.reduce((n, b) => n + b.today.trades, 0), wins = bots.reduce((n, b) => n + b.today.wins, 0);
  $("dashTiles").innerHTML = [
    ["Equity", money(S.account.equity)], ["Cash", money(S.account.cash)],
    ["Today realized", `<span class="${cls(S.account.realized_today)}">${signed(S.account.realized_today)}</span>`],
    ["Unrealized", `<span class="${cls(S.account.unrealized)}">${signed(S.account.unrealized)}</span>`],
    ["Trades today", trades], ["Win rate today", trades ? pct(100 * wins / trades) : "—"],
    ["Bots running", bots.filter(b => b.status !== "stopped" && b.status !== "error").length + " / " + bots.length],
  ].map(([k, v]) => `<div class="tile"><span>${k}</span><b>${v}</b></div>`).join("");
  if (!bots.length) { $("cards").innerHTML = `<div class="empty">No bots yet. <button onclick="go('setup')">Create one on the Setup Card</button></div>`; return; }
  $("cards").innerHTML = bots.map(b => {
    const c = b.config, s = c.strategy, run = b.status !== "stopped" && b.status !== "error";
    const p = b.position, sig = b.last_signal;
    return `<div class="card" style="--st:${b.killed ? "#ff4d6d" : ST_COL[b.status]}">
      <h4>${esc(c.name)} <span class="status">${b.killed ? "killed" : esc(b.status.replace("_", " "))}</span></h4>
      <dl class="kv">
        <dt>Symbol / strategy</dt><dd>${esc(c.symbol)} · ${esc(s.kind)} · ${esc(s.style)}</dd>
        <dt>Today</dt><dd class="${cls(b.today.pnl)}">${b.today.trades} trades · ${signed(b.today.pnl)}${b.today.trades ? " · " + pct(100 * b.today.wins / b.today.trades) + " win" : ""}</dd>
        <dt>Position</dt><dd>${p ? `${p.direction} ${p.qty} @ ${p.entry.toFixed(2)} · stop ${p.stop.toFixed(2)}` : "none"}</dd>
        <dt>Last signal</dt><dd title="${esc(sig?.text)}">${sig ? time(sig.ts) + " " + esc(sig.text.slice(0, 46)) : "—"}</dd>
        <dt>Risk</dt><dd>${esc(c.profile)} (${b.profile.risk_per_trade_pct}%/trade, ${b.profile.max_daily_loss_pct}% day)</dd>
        <dt>Automatic trading</dt><dd>${c.auto_trade ? "on (paper)" : "off: watch only"}${c.broker_orders ? " · broker orders on" : ""}</dd>
        ${b.error ? `<dt>Error</dt><dd class="neg">${esc(b.error)}</dd>` : ""}
        ${b.finished ? `<dt>Note</dt><dd>${esc(b.finished)}</dd>` : ""}
      </dl>
      <div class="btns">
        ${run ? `<button data-a="stop" data-b="${b.id}">Stop</button>` : `<button class="primary" data-a="start" data-b="${b.id}">Start</button>`}
        ${run && b.status !== "paused" ? `<button data-a="pause" data-b="${b.id}">Pause</button>` : ""}
        ${b.status === "paused" ? `<button data-a="resume" data-b="${b.id}">Resume</button>` : ""}
        <button data-a="${b.killed ? "unkill" : "kill"}" data-b="${b.id}" class="${b.killed ? "" : "danger"}">${b.killed ? "Unkill" : "Kill"}</button>
        <button data-a="edit" data-b="${b.id}">Edit</button><button data-a="chart" data-b="${b.id}">Chart</button>
        <button data-a="trades" data-b="${b.id}">Trades</button>
        ${run ? "" : `<button data-a="delete" data-b="${b.id}">Delete</button>`}
      </div></div>`;
  }).join("");
}

$("cards").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-a]"); if (!btn) return;
  const a = btn.dataset.a, id = btn.dataset.b;
  try {
    if (a === "edit") { editBot(id); go("setup"); return; }
    if (a === "chart") { $("cBot").value = id; go("charts"); return; }
    if (a === "trades") { $("tBot").value = id; go("trades"); return; }
    if (a === "delete") {
      if (!await confirmBox(`Delete ${id}? Its recorded trades stay in the history.`)) return;
      await api(`/api/bots/${id}`, { method: "DELETE" });
    } else if (a === "kill") {
      if (!await confirmBox(`Turn on ${id}'s kill switch? It places no new orders and its open position closes at the next bar's open.`)) return;
      await api(`/api/bots/${id}/kill`, { method: "POST" });
    } else await api(`/api/bots/${id}/${a}`, { method: "POST" });
  } catch (err) { alert(err.message); }
  refresh();
});

async function setKill(on) {
  if (on && !await confirmBox("Turn on the GLOBAL kill switch? No bot places any new order, and every open position closes at the next bar's open (market).")) return;
  await api("/api/kill", { method: "POST", body: { on } });
  refresh();
}
$("killBtn").addEventListener("click", () => setKill(!S?.global_kill));

function fillBotSelects() {
  const opts = S.bots.map(b => `<option value="${b.id}">${esc(b.config.name)}</option>`).join("");
  for (const [id, all] of [["cBot", false], ["tBot", true], ["pBot", true], ["bBot", false]]) {
    const el = $(id), v = el.value;
    const html = (all ? `<option value="">All bots</option>` : id === "bBot" ? `<option value="">Use the Setup Card's settings</option>` : "") + opts;
    if (el.dataset.html !== html) { el.innerHTML = html; el.dataset.html = html; if ([...el.options].some(o => o.value === v)) el.value = v; }
  }
  const sb = $("sBot"), v = sb.value;
  const html = `<option value="">+ New bot</option>` + opts;
  if (sb.dataset.html !== html) { sb.innerHTML = html; sb.dataset.html = html; sb.value = v; }
}

// --- event log ("thoughts") -----------------------------------------------------------------
function addLog(e) {
  const li = document.createElement("li");
  li.className = "k-" + e.kind;
  li.innerHTML = `<time>${time(e.ts)}</time><b>${esc(e.bot === "*" ? "ALL" : e.bot)}</b>${esc(e.text)}`;
  const ol = $("log"); ol.prepend(li);
  while (ol.children.length > 200) ol.lastChild.remove();
}
async function startStream() {
  (await api("/api/events")).forEach(addLog);
  const es = new EventSource("/api/stream");
  let pending = false;
  es.onmessage = m => {
    const e = JSON.parse(m.data); addLog(e); City.event(e); window.Brain?.event(e);
    if (!pending) { pending = true; setTimeout(() => { pending = false; refresh(); if (tab === "charts") loadChart(); }, 400); }
  };
}

// --- setup card -----------------------------------------------------------------------------
const NUMS = [["stop_atr", "Stop (ATR)", .25], ["target_r", "Quick target (R)", .25], ["trail_atr", "Trailing stop (ATR)", .25],
  ["profit_lock_r", "Profit lock after (R)", .1], ["profit_lock_keep_r", "Lock in (R)", .05], ["chop_max", "Chop filter max", 1],
  ["max_hold_bars", "Max bars held", 1], ["cooldown_bars", "Cooldown bars", 1]];
const DEFAULTS = { stop_atr: 1.5, target_r: 1.5, trail_atr: 2, profit_lock_r: 1, profit_lock_keep_r: .25, chop_max: 61.8, max_hold_bars: 120, cooldown_bars: 5 };

window.reloadStrategies = async () => {
  STRATS = await api("/api/strategies");
  const cur = $("sKind").value;
  $("sKind").innerHTML = Object.keys(STRATS.rules).map(k => `<option value="${k}">${k.replace(/_/g, " ")}</option>`).join("");
  if (STRATS.rules[cur]) $("sKind").value = cur;
};
function buildSetup() {
  $("sKind").innerHTML = Object.keys(STRATS.rules).map(k => `<option value="${k}">${k.replace(/_/g, " ")}</option>`).join("");
  $("sTpl").innerHTML += Object.entries(STRATS.templates).map(([k, t]) => `<option value="${k}">${esc(t.name)}: ${esc(t.notes)}</option>`).join("");
  $("sNums").innerHTML = NUMS.map(([k, label, step]) => {
    const [lo, hi] = STRATS.ranges[k];
    return `<label>${label} <small>${lo}–${hi}</small><input type="number" id="n_${k}" min="${lo}" max="${hi}" step="${step}"></label>`;
  }).join("");
  $("stratList").innerHTML = Object.entries(STRATS.rules).map(([k, t]) => `<div class="tile"><span>${k.replace(/_/g, " ")}</span><p>${esc(t)}</p></div>`).join("")
    + `<div class="tile"><span>Exits (every strategy)</span><p>Stop = entry ± stop ATR. Scalp: quick target at target R. Trend: trailing stop at trail ATR. Both: whichever comes first. Profit lock moves the stop to lock in some R once the trade is up enough. Every position closes 5 minutes before the 16:00 ET close. Every exit records its reason.</p></div>`;
  $("sKind").addEventListener("change", showRule);
  $("sProfile").addEventListener("change", showProfile);
  $("sTpl").addEventListener("change", () => { const t = STRATS.templates[$("sTpl").value]; if (t) fillForm({ ...t, auto_trade: false, profile: "low", timeframe: "1Min" }); });
  $("sBot").addEventListener("change", () => $("sBot").value ? editBot($("sBot").value) : newBot());
  $("sNew").addEventListener("click", newBot);
  newBot();
}
function showRule() { $("sRule").textContent = STRATS.rules[$("sKind").value] || ""; }
function showProfile() {
  const p = PROFILES[$("sProfile").value];
  const rows = [["Risk per trade", p.risk_per_trade_pct + "% of equity"], ["Max position", p.max_position_pct + "% of equity"],
    ["Loss brake (daily)", p.max_daily_loss_pct + "%"], ["Profit brake (daily)", p.profit_brake_pct ? p.profit_brake_pct + "%" : "off"],
    ["Max exposure", p.max_exposure_pct + "%"], ["Max open positions", p.max_open_positions], ["Max trades per day", p.max_trades_per_day],
    ["Cooldown", `${p.cooldown_minutes} min after ${p.loss_streak} losses in a row`]];
  $("sProfileTable").innerHTML = rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join("");
}
function fillForm(c) {
  const s = { ...DEFAULTS, trend_filter: true, chop_filter: true, session_only: true, allow_short: false, kind: "ema50_cross", style: "both", ...(c.strategy || {}) };
  $("sName").value = c.name || ""; $("sSymbol").value = c.symbol || ""; $("sTf").value = c.timeframe || "1Min";
  $("sKind").value = s.kind; $("sStyle").value = s.style; $("sProfile").value = c.profile || "low";
  $("sAuto").checked = !!c.auto_trade; $("sBroker").checked = !!c.broker_orders; $("sTrend").checked = s.trend_filter; $("sChop").checked = s.chop_filter;
  $("sSession").checked = s.session_only; $("sShort").checked = s.allow_short; $("sNotes").value = c.notes || "";
  NUMS.forEach(([k]) => $("n_" + k).value = s[k]);
  showRule(); showProfile();
}
function newBot() { editing = null; $("sBot").value = ""; $("sName").disabled = false; fillForm({}); $("sSave").textContent = "Create bot"; $("sMsg").textContent = ""; }
function editBot(id) {
  const b = S.bots.find(x => x.id === id); if (!b) return;
  editing = id; $("sBot").value = id; fillForm(b.config); $("sSave").textContent = "Save changes";
  $("sMsg").textContent = b.status !== "stopped" ? "Stop the bot to change its settings." : "";
}
function readForm() {
  const strategy = { kind: $("sKind").value, style: $("sStyle").value, trend_filter: $("sTrend").checked, chop_filter: $("sChop").checked,
    session_only: $("sSession").checked, allow_short: $("sShort").checked };
  NUMS.forEach(([k]) => { const v = $("n_" + k).value; if (v !== "") strategy[k] = Number(v); });
  return { name: $("sName").value.trim(), symbol: $("sSymbol").value.trim().toUpperCase(), timeframe: $("sTf").value,
    profile: $("sProfile").value, auto_trade: $("sAuto").checked, broker_orders: $("sBroker").checked, notes: $("sNotes").value, strategy };
}
$("setupForm").addEventListener("submit", async e => {
  e.preventDefault();
  const body = readForm();
  try {
    if (editing) await api(`/api/bots/${editing}`, { method: "PUT", body });
    else { const r = await api("/api/bots", { method: "POST", body }); editing = r.id; }
    $("sMsg").innerHTML = `<span class="pos">Saved.</span>`;
    await refresh(); editBot(editing);
  } catch (err) { $("sMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
});

// --- charts ---------------------------------------------------------------------------------
let chartData = null, chartHits = [];
async function loadChart() {
  const id = $("cBot").value; if (!id) { chartData = null; drawChart(); return; }
  try { chartData = await api(`/api/bots/${id}/chart?limit=240`); } catch { chartData = null; }
  drawChart();
}
$("cBot").addEventListener("change", loadChart);
function drawChart() {
  const cv = $("chart"), c = cv.getContext("2d"), r = cv.getBoundingClientRect(), d = devicePixelRatio || 1;
  cv.width = r.width * d; cv.height = r.height * d; c.setTransform(d, 0, 0, d, 0, 0);
  const W = r.width, H = r.height; c.clearRect(0, 0, W, H); chartHits = [];
  c.font = "12px Segoe UI"; c.fillStyle = "#a8898f";
  if (!chartData || !chartData.bars.length) {
    c.textAlign = "center"; c.fillText(S && S.bots.length ? "No bars yet: start the bot (it charts the data it has seen)." : "Create a bot first.", W / 2, H / 2);
    $("cInfo").textContent = ""; return;
  }
  const B = chartData.bars, n = B.length, padL = 10, padR = 64, top = 16, priceH = H * .62, volH = H * .1, rsiTop = top + priceH + volH + 26, rsiH = H - rsiTop - 22;
  const vals = B.flatMap(b => [b[2], b[3]]).concat(["ema9", "ema21", "ema50", "vwap"].flatMap(k => chartData[k].filter(v => v != null)));
  const lo = Math.min(...vals), hi = Math.max(...vals), sx = (W - padL - padR) / n;
  const y = p => top + (hi - p) / (hi - lo || 1) * priceH, x = i => padL + i * sx + sx / 2;
  c.strokeStyle = "#ffffff10"; c.fillStyle = "#a8898f"; c.textAlign = "left";
  for (let k = 0; k <= 5; k++) { const p = lo + (hi - lo) * k / 5, yy = y(p); c.beginPath(); c.moveTo(padL, yy); c.lineTo(W - padR, yy); c.stroke(); c.fillText(p.toFixed(2), W - padR + 6, yy + 4); }
  const vmax = Math.max(...B.map(b => b[5])) || 1;
  B.forEach((b, i) => {
    const up = b[4] >= b[1], col = up ? "#38e08c" : "#ff4d6d";
    c.strokeStyle = col; c.beginPath(); c.moveTo(x(i), y(b[2])); c.lineTo(x(i), y(b[3])); c.stroke();
    c.fillStyle = col; const yo = y(Math.max(b[1], b[4])), yc = y(Math.min(b[1], b[4]));
    c.fillRect(x(i) - Math.max(1, sx * .35), yo, Math.max(2, sx * .7), Math.max(1, yc - yo));
    c.globalAlpha = .35; const vh = b[5] / vmax * volH; c.fillRect(x(i) - Math.max(1, sx * .35), top + priceH + volH + 6 - vh, Math.max(2, sx * .7), vh); c.globalAlpha = 1;
  });
  const line = (arr, col, yf) => { c.strokeStyle = col; c.lineWidth = 1.4; c.beginPath(); let on = false; arr.forEach((v, i) => { if (v == null) { on = false; return; } on ? c.lineTo(x(i), yf(v)) : c.moveTo(x(i), yf(v)); on = true; }); c.stroke(); c.lineWidth = 1; };
  line(chartData.ema9, "#ffd6dc", y); line(chartData.ema21, "#dc143c", y); line(chartData.ema50, "#ffd36a", y); line(chartData.vwap, "#ff7ad9", y);
  const t0 = new Date(B[0][0]).getTime(), step = n > 1 ? new Date(B[1][0]).getTime() - t0 : 60000;
  chartData.markers.forEach(m => {
    const i = Math.round((new Date(m.ts).getTime() - t0) / step); if (i < 0 || i >= n) return;
    const xx = x(i), yy = y(m.price), entry = m.kind === "entry";
    c.fillStyle = entry ? "#38e08c" : "#ffe08a"; c.beginPath();
    if (entry) { c.moveTo(xx, yy + 4); c.lineTo(xx - 6, yy + 14); c.lineTo(xx + 6, yy + 14); } else { c.moveTo(xx, yy - 4); c.lineTo(xx - 6, yy - 14); c.lineTo(xx + 6, yy - 14); }
    c.fill(); chartHits.push({ x: xx, y: entry ? yy + 9 : yy - 9, text: `${when(m.ts)} · ${m.text} @ ${m.price.toFixed(2)}` });
  });
  // RSI
  const ry = v => rsiTop + (100 - v) / 100 * rsiH;
  c.strokeStyle = "#ffffff14"; [30, 50, 70].forEach(v => { c.beginPath(); c.moveTo(padL, ry(v)); c.lineTo(W - padR, ry(v)); c.stroke(); c.fillStyle = "#a8898f"; c.fillText(v, W - padR + 6, ry(v) + 4); });
  line(chartData.rsi, "#ffb3c1", ry);
  c.fillStyle = "#a8898f"; c.fillText("RSI 14", padL + 4, rsiTop - 6);
  const legend = [["EMA9", "#ffd6dc"], ["EMA21", "#dc143c"], ["EMA50", "#ffd36a"], ["VWAP", "#ff7ad9"]];
  legend.forEach(([t, col], k) => { c.fillStyle = col; c.fillText(t, padL + 6 + k * 62, top + 12); });
  const last = B[n - 1];
  $("cInfo").textContent = `${n} bars · last ${when(last[0])} · close ${last[4].toFixed(2)} · ${S.feed ? S.feed.mode : ""}`;
}
$("chart").addEventListener("mousemove", e => {
  const r = $("chart").getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const h = chartHits.find(k => Math.abs(k.x - mx) < 8 && Math.abs(k.y - my) < 10), tip = $("chartTip");
  if (h) { tip.hidden = false; tip.textContent = h.text; tip.style.left = e.clientX + 12 + "px"; tip.style.top = e.clientY + 12 + "px"; } else tip.hidden = true;
});
window.addEventListener("resize", () => { if (tab === "charts") drawChart(); if (tab === "perf") loadPerf(); });

// --- trades ---------------------------------------------------------------------------------
async function loadTrades() {
  const q = new URLSearchParams({ bot: $("tBot").value, period: $("tPeriod").value });
  $("tCsv").href = "/api/trades?format=csv&" + q;
  const rows = await api("/api/trades?" + q);
  if (!rows.length) { $("tTable").innerHTML = `<tr><td class="small">No trades recorded for this filter.</td></tr>`; return; }
  $("tTable").innerHTML = `<tr><th>Bot</th><th>Symbol</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Entry time</th><th>Exit time</th><th>Fees</th><th>Realized P/L</th><th>Return</th><th>Exit reason</th><th>Entry reason</th><th>Mode</th></tr>`
    + rows.map(t => `<tr><td>${esc(t.bot)}</td><td>${esc(t.symbol)}</td><td>${t.direction}</td><td class="num">${t.qty}</td>
      <td class="num">${t.entry_price.toFixed(2)}</td><td class="num">${t.exit_price.toFixed(2)}</td><td>${when(t.entry_ts)}</td><td>${when(t.exit_ts)}</td>
      <td class="num">${money(t.fees)}</td><td class="num ${cls(t.pnl)}">${signed(t.pnl)}</td><td class="num">${(100 * t.pnl / (t.entry_price * t.qty)).toFixed(2)}%</td>
      <td>${esc(t.exit_reason)}</td><td>${esc(t.entry_reason)}</td><td>${esc((t.source || t.mode).split(":")[0])}</td></tr>`).join("");
}
$("tBot").addEventListener("change", loadTrades); $("tPeriod").addEventListener("change", loadTrades);

// --- performance ----------------------------------------------------------------------------
function tiles(m, el) {
  const T = [["Net P/L", `<span class="${cls(m.net_pnl)}">${signed(m.net_pnl)}</span>`], ["Trades", m.trades], ["Wins / losses", `${m.wins} / ${m.losses}`],
    ["Win rate", pct(m.win_rate)], ["Avg win", money(m.avg_win)], ["Avg loss", money(m.avg_loss)], ["Largest win", money(m.largest_win)],
    ["Largest loss", money(m.largest_loss)], ["Profit factor", m.profit_factor ?? "—"], ["Max drawdown", m.max_drawdown != null ? money(m.max_drawdown) : "—"],
    ["Fees", money(m.fees)], ["Avg hold", m.avg_hold_minutes != null ? m.avg_hold_minutes + " min" : "—"]];
  if (m.sharpe != null) T.push(["Sharpe (daily)", m.sharpe]);
  if (m.return_pct != null) T.push(["Return", pct(m.return_pct)]);
  if (m.exposure_pct != null) T.push(["Time in market", pct(m.exposure_pct)]);
  el.innerHTML = T.map(([k, v]) => `<div class="tile"><span>${k}</span><b>${v}</b></div>`).join("");
}
function drawCurve(cv, curve, start) {
  const c = cv.getContext("2d"), r = cv.getBoundingClientRect(), d = devicePixelRatio || 1;
  cv.width = r.width * d; cv.height = r.height * d; c.setTransform(d, 0, 0, d, 0, 0);
  const W = r.width, H = r.height; c.clearRect(0, 0, W, H); c.font = "12px Segoe UI"; c.fillStyle = "#a8898f";
  if (!curve.length) { c.textAlign = "center"; c.fillText("No closed trades yet, so there is no equity curve.", W / 2, H / 2); return; }
  const v = [start, ...curve.map(p => p[1])], lo = Math.min(...v), hi = Math.max(...v);
  const x = i => 12 + i / (v.length - 1 || 1) * (W - 80), y = p => 14 + (hi - p) / (hi - lo || 1) * (H - 30);
  c.strokeStyle = "#ffffff14"; c.beginPath(); c.moveTo(12, y(start)); c.lineTo(W - 68, y(start)); c.stroke();
  const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, "#dc143c66"); g.addColorStop(1, "#dc143c00");
  c.beginPath(); v.forEach((p, i) => i ? c.lineTo(x(i), y(p)) : c.moveTo(x(i), y(p)));
  c.strokeStyle = "#ff6b81"; c.lineWidth = 2; c.stroke(); c.lineTo(x(v.length - 1), H); c.lineTo(x(0), H); c.fillStyle = g; c.fill();
  c.fillStyle = "#a8898f"; c.fillText(money(hi), W - 64, 18); c.fillText(money(lo), W - 64, H - 8);
}
async function loadPerf() {
  const q = new URLSearchParams({ bot: $("pBot").value, period: $("pPeriod").value });
  const p = await api("/api/performance?" + q);
  tiles(p.metrics, $("pTiles"));
  drawCurve($("equity"), p.curve, S ? S.account.start_cash : 0);
  $("pDays").innerHTML = Object.entries(p.daily).map(([d, v]) => `<div class="day"><span class="small">${d}</span><b class="${cls(v)}">${signed(v)}</b></div>`).join("") || `<span class="small">No trading days recorded.</span>`;
  $("pNote").textContent = `${p.note} Open positions: ${signed(p.unrealized)} unrealized (not counted above).`;
}
$("pBot").addEventListener("change", loadPerf); $("pPeriod").addEventListener("change", loadPerf);

// --- backtest -------------------------------------------------------------------------------
$("bRun").addEventListener("click", async () => {
  const id = $("bBot").value, out = $("bOut");
  const body = { csv: $("bCsv").value.trim(), start_cash: Number($("bCash").value), bot: id || readForm() };
  if (!id && !body.bot.name) body.bot.name = "backtest";
  if (!id && !body.bot.symbol) body.bot.symbol = "QQQ";
  out.innerHTML = `<p class="small">Running…</p>`; $("bRun").disabled = true;
  try {
    const r = await api("/api/backtest", { method: "POST", body });
    out.innerHTML = `<h3>Backtest · simulated on ${r.bars} recorded bars (${when(r.from)} → ${when(r.to)})</h3><div class="tiles" id="bTiles"></div>
      <canvas class="equity" id="bCurve"></canvas><p class="small">${r.notes.map(esc).join(" ")}</p>
      <div class="table-wrap"><table class="grid">${r.trades.length ? `<tr><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Entry time</th><th>Exit time</th><th>P/L</th><th>Exit reason</th><th>Entry reason</th></tr>` + r.trades.slice(-300).reverse().map(t => `<tr><td>${t.direction}</td><td class="num">${t.qty}</td><td class="num">${t.entry_price.toFixed(2)}</td><td class="num">${t.exit_price.toFixed(2)}</td><td>${when(t.entry_ts)}</td><td>${when(t.exit_ts)}</td><td class="num ${cls(t.pnl)}">${signed(t.pnl)}</td><td>${esc(t.exit_reason)}</td><td>${esc(t.entry_reason)}</td></tr>`).join("") : `<tr><td class="small">No trades: the strategy never found a setup the risk manager approved.</td></tr>`}</table></div>`;
    tiles(r.metrics, $("bTiles")); drawCurve($("bCurve"), r.curve, body.start_cash);
  } catch (err) { out.innerHTML = `<p class="neg">${esc(err.message)}</p>`; }
  $("bRun").disabled = false;
});

// --- market data / account ------------------------------------------------------------------
$("dLoad").addEventListener("click", async () => {
  try {
    await api("/api/feed", { method: "POST", body: { files: { [$("dSym").value.trim().toUpperCase()]: $("dPath").value.trim() }, speed: Number($("dSpeed").value) } });
    refresh();
  } catch (err) { $("dInfo").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
});
$("dCashBtn").addEventListener("click", async () => {
  try { await api("/api/account", { method: "POST", body: { start_cash: Number($("dCash").value) } }); refresh(); }
  catch (err) { alert(err.message); }
});

City.onSelect(id => { City.selected = id; $("cBot").value = id; go("charts"); });

(async () => {
  [STRATS, PROFILES] = await Promise.all([api("/api/strategies"), api("/api/profiles")]);
  buildSetup();
  await refresh();
  startStream();
  setInterval(refresh, 3000);
})();
