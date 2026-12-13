// Brain Lab: every bot's mind in one place. Each card is a bot with its latest thought (the last
// reason it wrote down: a signal, a skip, a rejection, an exit) and a strip of its recent
// activity; below is the full thought log you can filter. Real events only, live from /api/stream.
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const KIND = { signal: "💡 idea", skipped: "✋ held back", rejected: "⛔ blocked by risk rules", entry: "🟢 bought / entered", exit: "🔴 closed", stop_moved: "🛡 moved its stop", info: "ℹ note", error: "⚠ error", halt: "⛔ halted", kill: "⛔ kill switch" };
  const log = [];              // newest last
  let filterBot = "", filterKind = "";
  const t = ts => new Date(ts).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });

  function cards() {
    if (typeof S === "undefined" || !S) return;
    const now = Date.now();
    $("brainCards").innerHTML = S.bots.map(b => {
      const mine = log.filter(e => e.bot === b.id);
      const last = mine[mine.length - 1];
      const recent = mine.filter(e => now - Date.parse(e.ts) < 30 * 60e3).length;
      const strip = mine.slice(-24).map(e => `<i class="bk-${esc(e.kind)}" title="${esc(KIND[e.kind] || e.kind)}: ${esc(e.text)}"></i>`).join("");
      const fresh = last && now - Date.parse(last.ts) < 8000;
      return `<div class="brain ${fresh ? "fresh" : ""} ${filterBot === b.id ? "sel" : ""}" data-bot="${esc(b.id)}">
        <div class="brain-head"><div class="brain-orb ${b.config.auto_trade ? "on" : ""}"></div><b>${esc(b.config.name)}</b><small>${esc(b.config.symbol)} · ${esc((b.config.strategy?.kind || "").replace(/_/g, " "))}</small></div>
        <div class="brain-think">${last ? `<small>${esc(KIND[last.kind] || last.kind)} · ${t(last.ts)}</small><div>${esc(last.text)}</div>` : `<small>No thoughts yet: start it on the Dashboard.</small>`}</div>
        <div class="brain-strip">${strip}</div>
        <small>${b.config.auto_trade ? "trades by itself (paper)" : "watch only"} · ${recent} thoughts in the last 30 min · ${esc(String(b.status || "").replace(/_/g, " "))}</small></div>`;
    }).join("") || `<p class="small">No bots yet. Add the team or the starter pack in the Bot Lab.</p>`;
  }
  function list() {
    const rows = log.filter(e => (!filterBot || e.bot === filterBot) && (!filterKind || e.kind === filterKind)).slice(-300).reverse();
    $("brainLog").innerHTML = rows.map(e => `<li class="k-${esc(e.kind)}"><time>${t(e.ts)}</time><b>${esc(e.bot === "*" ? "ALL" : (S?.bots.find(b => b.id === e.bot)?.config.name || e.bot))}</b><span class="bk">${esc(KIND[e.kind] || e.kind)}</span> ${esc(e.text)}${e.price ? ` <small>@ ${Number(e.price).toFixed(2)}</small>` : ""}</li>`).join("") || `<li class="small">Nothing here yet.</li>`;
  }
  function filters() {
    const cur = $("brainBot").value;
    $("brainBot").innerHTML = `<option value="">All bots</option>` + (S?.bots || []).map(b => `<option value="${esc(b.id)}">${esc(b.config.name)}</option>`).join("");
    $("brainBot").value = cur;
  }
  let loaded = false, timer = null;
  async function load() {
    if (!loaded) { loaded = true; (await api("/api/events")).slice().reverse().forEach(e => { if (!log.some(x => x.id === e.id)) log.push(e); }); log.sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts)); }
    filters(); cards(); list();
  }
  function event(e) {
    log.push(e); if (log.length > 2000) log.shift();
    if (document.querySelector("#tab-brain.on")) { clearTimeout(timer); timer = setTimeout(() => { cards(); list(); }, 300); }
  }
  $("brainBot").addEventListener("change", () => { filterBot = $("brainBot").value; cards(); list(); });
  $("brainKind").addEventListener("change", () => { filterKind = $("brainKind").value; list(); });
  $("brainCards").addEventListener("click", e => { const c = e.target.closest("[data-bot]"); if (!c) return; filterBot = filterBot === c.dataset.bot ? "" : c.dataset.bot; $("brainBot").value = filterBot; cards(); list(); });
  setInterval(() => { if (document.querySelector("#tab-brain.on")) cards(); }, 5000);
  window.Brain = { load, event };
})();
