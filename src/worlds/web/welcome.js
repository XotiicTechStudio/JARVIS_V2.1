// First run of a World: start with the premade setup or build everything yourself.
// Shown only when that World is empty and nobody has chosen yet (GET /api/welcome).
const TEXT = {
  agents: { title: "Welcome to Agent World", lead: "Your agents live here and work for you and JARVIS on your PC's local AI.",
    premade: ["Use the premade team", "Atlas (manager), Nova (planner), Scout (researcher), Ticker (stock researcher), Byte (coder), Echo (content), Ledger (numbers) and Judge (reviewer), ready to work."],
    own: ["I'll make my own", "Start empty and hire agents yourself: click a building, or open the guide for templates."] },
  stocks: { title: "Welcome to the Stock Market World", lead: "Paper trading only: every trade is simulated with pretend money.",
    premade: ["Add the premade bots", "The ready-made bots, on paper and stopped until you press Start. The Bot Lab exam can test them first."],
    own: ["I'll build my own", "Start empty and make your bots on the Setup Card."] },
};
async function call(body) {
  const r = await fetch("/api/welcome", body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Worlds": "1" }, body: JSON.stringify(body) } : {});
  const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || `error ${r.status}`); return j;
}
export async function welcome(world, after) {
  let st; try { st = await call(); } catch { return; }
  if (!st[world]?.ask) return;
  const t = TEXT[world], d = document.createElement("div"); d.className = "welcome";
  d.innerHTML = `<div class="welcome-card"><h2>${t.title}</h2><p>${t.lead}</p>
    <button class="welcome-opt primary" data-c="premade"><b>${t.premade[0]}</b><span>${t.premade[1]}</span></button>
    <button class="welcome-opt" data-c="own"><b>${t.own[0]}</b><span>${t.own[1]}</span></button>
    <p class="small" id="welcomeMsg">You can always add the premade ones later, or remove them.</p></div>`;
  document.body.appendChild(d);
  d.querySelectorAll(".welcome-opt").forEach(b => b.onclick = async () => {
    try { await call({ world, choice: b.dataset.c }); d.remove(); after?.(); }
    catch (e) { d.querySelector("#welcomeMsg").textContent = e.message; }
  });
}
