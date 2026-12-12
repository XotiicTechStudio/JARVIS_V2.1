// Real Trading tab (Alpaca paper / live) and the Paper Test tab. Uses api(), esc(), money(),
// signed(), confirmBox(), refresh() and go() from app.js. Keys are sent once to this PC's own
// server and are never shown again; the server enforces every limit, this page only asks.
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  let S = null, B = null;

  function render() {
    if (!B) return;
    document.querySelectorAll("#bkModes button").forEach(b => b.classList.toggle("on", b.dataset.mode === B.mode));
    const k = B.keys;
    $("bkKeys").innerHTML = `Paper keys: <b>${esc(k["alpaca-paper"] || "not saved")}</b> · Live keys: <b>${esc(k.live || "not saved")}</b>`;
    $("bkArmPanel").hidden = B.mode !== "live";
    const ban = $("bkBanner");
    if (B.armed) {
      const L = B.limits;
      ban.className = "broker-banner live";
      ban.innerHTML = `<b>LIVE TRADING ARMED · REAL MONEY</b> up to ${money(L.max_capital)} total, ${money(L.max_order)} per order; stops after a ${money(L.max_daily_loss)} loss today. Real P/L today: <b>${signed(B.realized_today.live)}</b>`;
    } else if (B.mode === "live") {
      ban.className = "broker-banner warn"; ban.innerHTML = "<b>Live mode, not armed.</b> No real-money entries until you arm it below (exits of open positions still go through).";
    } else if (B.mode === "alpaca-paper") {
      ban.className = "broker-banner"; ban.innerHTML = `<b>Alpaca paper.</b> Orders go to your Alpaca paper account (fake money at a real broker). Today: ${signed(B.realized_today["alpaca-paper"])}`;
    } else {
      ban.className = "broker-banner"; ban.innerHTML = "<b>Simulated.</b> Nothing leaves this PC. Set up Alpaca below to test with a real broker.";
    }
    if (B.alert) ban.innerHTML += `<div class="neg"><b>${esc(B.alert)}</b></div>`;
    $("bkRules").innerHTML = B.rules.map(r => `<li>${esc(r)}</li>`).join("");
    $("bkPositions").innerHTML = B.positions.length
      ? B.positions.map(p => `<div><b>${esc(p.bot)}</b> ${p.qty} ${esc(p.symbol)} @ ${p.entry_price.toFixed(2)} <small>(${esc(p.mode)})</small></div>`).join("")
      : "None.";
    $("bkCloseAll").disabled = !B.positions.length;
  }

  async function load() {
    try { B = await api("/api/broker"); render(); } catch (e) { $("bkMsg").textContent = e.message; }
    try {
      const t = await api("/api/broker/trades");
      $("bkTrades").innerHTML = t.length
        ? "<tr><th>Bot</th><th>Mode</th><th>Qty</th><th>Entry</th><th>Exit</th><th>P/L</th><th>When</th></tr>" + t.slice(0, 50).map(x =>
          `<tr><td>${esc(x.bot)}</td><td>${esc(x.mode)}</td><td class="num">${x.qty}</td><td class="num">${x.entry_price.toFixed(2)}</td><td class="num">${x.exit_price.toFixed(2)}</td><td class="num ${x.pnl >= 0 ? "pos" : "neg"}">${signed(x.pnl)}</td><td>${esc(new Date(x.exit_ts).toLocaleString())}</td></tr>`).join("")
        : "<tr><td class='small'>No broker trades yet.</td></tr>";
    } catch { /* ignore */ }
    if (B && B.mode !== "off") account(B.mode);
  }

  async function account(mode) {
    $("bkAccount").textContent = "Asking Alpaca…";
    try {
      const a = await api("/api/broker/account?mode=" + encodeURIComponent(mode));
      $("bkAccount").innerHTML = `<div>${mode === "live" ? "<b class='neg'>LIVE account</b>" : "Paper account"} · ${esc(a.status)} · market ${a.market_open ? "open" : "closed"}</div>
        <div>Cash <b>${money(a.cash)}</b> · Equity <b>${money(a.equity)}</b></div>
        <div>Day trades (last 5 days): ${a.daytrade_count}${a.equity < 25000 ? " of 3 allowed under $25,000" : ""}</div>
        ${a.positions.length ? "<div>At Alpaca: " + a.positions.map(p => `${esc(p.symbol)} ${esc(p.qty)} (${signed(Number(p.unrealized_pl))})`).join(", ") + "</div>" : ""}`;
    } catch (e) { $("bkAccount").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
  }

  $("bkModes").addEventListener("click", async e => {
    const b = e.target.closest("button[data-mode]"); if (!b || !B || b.dataset.mode === B.mode) return;
    const m = b.dataset.mode;
    if (m === "live" && !await confirmBox("Switch to LIVE mode? Nothing trades with real money until you also arm it with limits; arming lasts one trading day.")) return;
    try { await api("/api/broker/mode", { method: "POST", body: { mode: m } }); $("bkMsg").textContent = ""; }
    catch (err) { $("bkMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
    await load(); refresh();
  });
  $("bkSaveKeys").addEventListener("click", async () => {
    const body = { mode: $("bkKeyMode").value, key_id: $("bkKeyId").value.trim(), secret: $("bkSecret").value.trim() };
    $("bkSecret").value = "";
    try {
      const r = await api("/api/broker/keys", { method: "POST", body });
      $("bkKeyId").value = "";
      $("bkKeys").innerHTML += r.check.ok ? `<br><span class="pos">Connected: account ${esc(r.check.status)}, cash ${money(r.check.cash)}.</span>` : `<br><span class="neg">Saved, but Alpaca said: ${esc(r.check.error)}</span>`;
      B = r; render();
    } catch (err) { $("bkKeys").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
  });
  $("bkArm").addEventListener("click", async () => {
    const body = { phrase: $("bkPhrase").value.trim(), max_order: Number($("bkOrder").value), max_capital: Number($("bkCapital").value), max_daily_loss: Number($("bkLoss").value) };
    if (!await confirmBox(`Arm LIVE trading with REAL MONEY for today? Up to ${money(body.max_capital)} total, ${money(body.max_order)} per order, stopping after a ${money(body.max_daily_loss)} loss. Only bots with broker orders on will trade. You can lose this money.`)) return;
    try { await api("/api/broker/arm", { method: "POST", body }); $("bkMsg").textContent = ""; $("bkPhrase").value = ""; }
    catch (err) { $("bkMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
    await load(); refresh();
  });
  $("bkDisarm").addEventListener("click", async () => { await api("/api/broker/disarm", { method: "POST" }); await load(); refresh(); });
  $("bkRefresh").addEventListener("click", load);
  $("bkCloseAll").addEventListener("click", async () => {
    if (!await confirmBox("Sell every open broker position now at market price? (Your bots' simulated positions are not touched.)")) return;
    try { await api("/api/broker/close-all", { method: "POST", body: { confirm: true } }); } catch (err) { $("bkMsg").textContent = err.message; }
    await load();
  });

  // --- Paper Test ---------------------------------------------------------------------------
  async function paperTest(kind) {
    const speed = Number($("ptSpeed").value);
    $("ptMsg").textContent = kind === "recent" ? "Fetching the last real trading days…" : "Starting…";
    try {
      const st = await api("/api/papertest", { method: "POST", body: { kind, speed } });
      $("ptMsg").innerHTML = `<span class="pos">Started: ${st.started.map(esc).join(", ")}.</span>`;
      await refresh(); go("city");
    } catch (err) { $("ptMsg").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
  }
  $("ptLive").addEventListener("click", () => paperTest("live"));
  $("ptRecent").addEventListener("click", () => paperTest("recent"));
  $("dLive").addEventListener("click", async () => {
    try { await api("/api/feed", { method: "POST", body: { provider: "live" } }); $("dLiveInfo").textContent = "Live market data on."; refresh(); }
    catch (err) { $("dLiveInfo").innerHTML = `<span class="neg">${esc(err.message)}</span>`; }
  });

  window.Broker = { load, state(s) { S = s; if (s.broker) { B = { ...(B || {}), ...s.broker }; if (document.getElementById("tab-broker").classList.contains("on")) render(); } } };
})();
