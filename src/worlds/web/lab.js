// Bot Lab tab: the team, the tryout leaderboard, the AI bot writer and your own bots.
// Uses api(), esc(), money(), signed(), refresh() and go() from app.js.
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  let info = null;
  const out = (html, bad) => { $("labOut").innerHTML = bad ? `<span class="neg">${html}</span>` : html; };

  async function load() {
    exam();
    try { info = await api("/api/lab"); } catch (e) { $("labList").textContent = e.message; return; }
    $("labFolder").textContent = info.folder;
    $("labInd").textContent = "c." + info.indicators;
    const broken = Object.entries(info.broken);
    $("labList").innerHTML = (info.bots.length ? info.bots.map(b => `<div class="bot"><b>${esc(b.title)}</b> <code>${esc(b.kind)}</code><br>${esc(b.description)}
      <div><button data-edit="${esc(b.name)}">Edit</button> <button data-make="${esc(b.name)}">Make a bot with it</button></div></div>`).join("") : "No custom bots yet.")
      + broken.map(([f, why]) => `<div class="bot neg"><b>${esc(f)}</b> not loaded: ${esc(why)}</div>`).join("");
  }

  $("labList").addEventListener("click", async e => {
    const ed = e.target.closest("[data-edit]"), mk = e.target.closest("[data-make]");
    if (ed) { const r = await api("/api/lab/code/" + encodeURIComponent(ed.dataset.edit)); $("labCode").value = r.code; $("labName").value = ed.dataset.edit; $("labCode").scrollIntoView({ behavior: "smooth" }); }
    if (mk) {
      const b = info.bots.find(x => x.name === mk.dataset.make);
      try {
        await api("/api/bots", { method: "POST", body: { name: b.title.slice(0, 40), symbol: "QQQ", auto_trade: false, strategy: { kind: b.kind, trend_filter: false, chop_filter: false } } });
        $("labTeamMsg").innerHTML = `<span class="pos">Made bot "${esc(b.title)}" (watch only). Edit or start it on the Dashboard.</span>`; refresh();
      } catch (err) { $("labTeamMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
    }
  });

  $("labTeam").addEventListener("click", async () => {
    try { const r = await api("/api/lab/team", { method: "POST" }); $("labTeamMsg").innerHTML = r.added.length ? `<span class="pos">Added ${r.added.length} bots (watch only).</span>` : "The whole team is already here."; refresh(); }
    catch (e) { $("labTeamMsg").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  });
  $("labTryout").addEventListener("click", async () => {
    $("labTeamMsg").textContent = "Fetching the last real trading days and testing every bot… (about 10-30 seconds)";
    try {
      const r = await api("/api/lab/tryout", { method: "POST" });
      $("labTeamMsg").textContent = `Last ${r.days} real trading days, $10,000 simulated each, low risk profile:`;
      $("labBoard").innerHTML = "<tr><th>#</th><th>Bot</th><th>Symbol</th><th>Strategy</th><th>Trades</th><th>Win %</th><th>Net P/L</th><th>Max drawdown</th></tr>" + r.rows.map((x, i) =>
        `<tr><td>${i + 1}</td><td>${esc(x.name)}</td><td>${esc(x.symbol)}</td><td>${esc(x.kind.replace(/_/g, " "))}</td><td class="num">${x.trades}</td><td class="num">${x.win_rate == null ? "-" : x.win_rate.toFixed(0)}</td><td class="num ${x.net_pnl >= 0 ? "pos" : "neg"}">${signed(x.net_pnl)}</td><td class="num">${x.max_drawdown == null ? "-" : money(x.max_drawdown)}</td></tr>`).join("");
    } catch (e) { $("labTeamMsg").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  });

  $("labWrite").addEventListener("click", async () => {
    out("The AI is writing your bot… (local model, can take a minute)");
    try {
      const r = await api("/api/lab/write", { method: "POST", body: { description: $("labDesc").value } });
      $("labCode").value = r.code;
      out(r.errors.length ? "The code still breaks a rule: " + esc(r.errors.join("; ")) + " (fix it by hand or try again)" : `Written by ${esc(r.model)}. Read it, then Test it.`, r.errors.length);
    } catch (e) { out(esc(e.message), true); }
  });
  $("labPrompt").addEventListener("click", async () => {
    if (!info) await load();
    const text = info.ai_prompt + " " + ($("labDesc").value.trim() || "<describe your bot here>");
    try { await navigator.clipboard.writeText(text); out("Prompt copied. Paste it into Claude or ChatGPT, then paste the code it gives you into the box below."); }
    catch { $("labCode").value = text; out("Couldn't use the clipboard: the prompt is in the box below, copy it from there."); }
  });
  $("labExample").addEventListener("click", async () => { if (!info) await load(); $("labCode").value = info.example; });
  $("labTest").addEventListener("click", async () => {
    out("Testing on the last real trading days…");
    try {
      const r = await api("/api/lab/test", { method: "POST", body: { code: $("labCode").value, symbol: $("labSym").value } });
      out(`${esc(r.symbol)}, ${r.bars} real bars, $10,000 simulated, low risk: <b>${r.trades}</b> trades, win rate ${r.win_rate == null ? "-" : r.win_rate.toFixed(0) + "%"}, net <b class="${r.net_pnl >= 0 ? "pos" : "neg"}">${signed(r.net_pnl)}</b>${r.max_drawdown == null ? "" : ", max drawdown " + money(r.max_drawdown)}.`);
    } catch (e) { out(esc(e.message), true); }
  });
  $("labSave").addEventListener("click", async () => {
    try {
      info = await api("/api/lab/save", { method: "POST", body: { name: $("labName").value, code: $("labCode").value } });
      out("Saved. It's now a strategy you can pick on the Setup Card, or press Make a bot with it."); await window.reloadStrategies?.(); load();
    } catch (e) { out(esc(e.message), true); }
  });


  // --- the exam -------------------------------------------------------------------------------
  const yes = ok => ok ? `<span class="pos">✔</span>` : `<span class="neg">✘</span>`;
  async function exam() {
    let r; try { r = await api("/api/lab/exam"); } catch { return; }
    if (r.running) { $("examMsg").textContent = "The exam is running: downloading real history and testing every bot (a few minutes)…"; setTimeout(exam, 3000); }
    else if (r.at) $("examMsg").innerHTML = `Last exam: ${new Date(r.at * 1000).toLocaleString()} · <b>${r.results.filter(x => x.passed).length}</b> of ${r.results.length} bots passed.`;
    else $("examMsg").textContent = "No exam yet.";
    $("examBoard").innerHTML = r.results.length ? "<tr><th>Bot</th><th>Trained on</th><th>Exam days</th><th>Exam P/L</th><th>Holding</th><th>Coin flip</th><th>Made money</th><th>Beat holding</th><th>Beat coin</th><th>Result</th></tr>" + r.results.slice().sort((a, b) => (b.passed - a.passed) || ((b.exam?.net_pnl ?? -1e9) - (a.exam?.net_pnl ?? -1e9))).map(x => x.exam ?
      `<tr class="${x.passed ? "passrow" : ""}"><td><b>${esc(x.name)}</b> <small>${esc(x.symbol)}</small></td><td><small>${esc(x.train_days.join(" → "))}</small></td><td><small>${esc(x.exam_days.join(" → "))}</small></td><td class="num ${cls(x.exam.net_pnl)}">${signed(x.exam.net_pnl)} <small>(${x.exam.trades} trades)</small></td><td class="num">${signed(x.buy_and_hold)}</td><td class="num">${signed(x.coin_flip)}</td><td>${yes(x.checks.made_money && x.checks.enough_trades)}</td><td>${yes(x.checks.beat_holding)}</td><td>${yes(x.checks.beat_coin)}</td><td>${x.passed ? `<span class="pill paper">PASSED</span>` : `<small>${esc(x.verdict)}</small>`}</td></tr>`
      : `<tr><td><b>${esc(x.name)}</b></td><td colspan="9"><small>${esc(x.verdict)}</small></td></tr>`).join("") : "";
  }
  $("examRun").addEventListener("click", async () => {
    try { await api("/api/lab/exam", { method: "POST" }); exam(); } catch (e) { $("examMsg").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  });
  $("examStarter").addEventListener("click", async () => {
    try {
      const r = await api("/api/lab/starter", { method: "POST" });
      $("examMsg").innerHTML = r.added.length ? `<span class="pos">Added ${r.added.length} bots that passed. They trade on paper by themselves: watch them in the City and the Brain Lab.</span>`
        : r.passed ? "Every bot that passed is already on your team." : "No bot passed the last exam, so none were added. That's the honest answer: no proven edge right now.";
      refresh();
    } catch (e) { $("examMsg").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  });
  // --- research: what passed, and apply it to your bot ------------------------------------------
  async function research() {
    let r; try { r = await api("/api/lab/research"); } catch { return; }
    const recs = Object.entries(r.recommend || {});
    if (r.running) { $("researchMsg").textContent = "Research running: real history, every bot x bar length x change through the exam (a few minutes)…"; setTimeout(research, 4000); }
    else if (r.at) $("researchMsg").innerHTML = `Last research: ${new Date(r.at * 1000).toLocaleString()} · <b>${recs.filter(([, v]) => v.action === "use").length}</b> of ${recs.length} bots have a change that passed.`;
    else $("researchMsg").textContent = "No research yet.";
    const mine = (typeof S !== "undefined" && S ? S.bots : []).map(b => ({ id: b.id, name: b.config?.name }));
    $("researchBoard").innerHTML = recs.length ? "<tr><th>Bot</th><th>Result</th><th>Bars</th><th>Change</th><th>Exam P/L (unseen days)</th><th></th></tr>" + recs.sort(([, a], [, b]) => (b.action === "use") - (a.action === "use") || b.exam_net - a.exam_net).map(([k, v]) => {
      const bot = mine.find(b => b.id === k || b.name === v.name);
      const act = v.action === "use" && bot ? `<button data-apply="${esc(bot.id)}">Apply to ${esc(bot.name)}</button>` : "";
      return `<tr class="${v.action === "use" ? "passrow" : ""}"><td><b>${esc(v.name)}</b></td><td>${v.action === "use" ? `<span class="pill paper">PASSED</span>` : `<small>${esc(v.why)}</small>`}</td><td>${esc(v.timeframe || "-")}</td><td><small>${esc(v.variant || "-")}${v.settings ? " " + esc(JSON.stringify(v.settings)) : ""}</small></td><td class="num ${cls(v.exam_net)}">${signed(v.exam_net)}</td><td>${act}</td></tr>`;
    }).join("") : "";
  }
  $("researchRun").addEventListener("click", async () => {
    try { await api("/api/lab/research", { method: "POST" }); research(); } catch (e) { $("researchMsg").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  });
  $("researchBoard").addEventListener("click", async (e) => {
    const id = e.target?.dataset?.apply; if (!id) return;
    try { await api("/api/lab/research/apply", { method: "POST", body: { bot: id } }); $("researchMsg").innerHTML = `<span class="pos">Applied. The bot uses the change that passed; start it again to trade with it.</span>`; refresh(); }
    catch (err) { $("researchMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
  });
  research();
  $("labReload").addEventListener("click", async () => { await api("/api/lab/reload", { method: "POST" }); await window.reloadStrategies?.(); load(); });
  window.Lab = { load };
})();
