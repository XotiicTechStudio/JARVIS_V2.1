// The Thoughts tab: everyone's thinking, talking and work in one live list, a filter per agent
// and kind, one agent's whole mind on the right, and a way to make two agents talk.
import { memRow, mindHtml } from "/static/mind.js";

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
async function api(path, body, method) {
  const r = await fetch(path, { method: method || (body ? "POST" : "GET"), headers: { "Content-Type": "application/json", "X-Worlds": "1" },
    body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `error ${r.status}`);
  return j;
}
const KINDS = { all: "", thinking: "thought", saying: "said", work: "job,task,note" };
let agents = [], rows = [], lastId = 0, kind = "all", who = "", timer = null, picked = "";

function render() {
  const list = rows.filter(m => (!who || m.agent === who));
  $("thList").innerHTML = list.map(m => memRow(m, true)).join("")
    || `<p class="small empty-note">Nothing yet. Thoughts show while agents work on a job, and lines show when two agents talk (start a chat on the right, or let small talk run).</p>`;
}
async function pull(reset) {
  if (reset) { rows = []; lastId = 0; }
  const q = new URLSearchParams({ after: String(lastId) });
  if (KINDS[kind]) q.set("kinds", KINDS[kind]);
  if (who) q.set("agent", who);
  const fresh = await api("/api/agents/feed?" + q).catch(() => []);
  if (fresh.length) { rows = [...fresh, ...rows].slice(0, 400); lastId = Math.max(lastId, ...fresh.map(m => m.id)); }
  render();
}
async function showMind(id) {
  picked = id;
  const a = agents.find(x => x.id === id); if (!a) return;
  try {
    const m = await api(`/api/agents/${id}/mind`);
    $("thMind").innerHTML = `<div class="th-mind-head"><h3>${esc(a.name)}</h3><small>${esc(a.role)}</small>
      <button id="thSee">See it on the planet</button></div>${mindHtml(m)}`;
    $("thSee").onclick = () => { window.AgentHQ.view("planet"); window.Planet.showAgent(id); };
  } catch (e) { $("thMind").innerHTML = `<p class="small">${esc(e.message)}</p>`; }
}
async function loadAgents() {
  agents = await api("/api/agents").catch(() => []);
  const opts = agents.map(a => `<option value="${esc(a.id)}">${esc(a.name)} (${esc(a.role)})</option>`).join("");
  $("thWho").innerHTML = `<option value="">Everyone</option>${opts}`; $("thWho").value = who;
  $("thA").innerHTML = opts; $("thB").innerHTML = opts; if (agents[1]) $("thB").value = agents[1].id;
  $("thAgents").innerHTML = agents.map(a => `<button class="th-agent${a.id === picked ? " on" : ""}" data-id="${esc(a.id)}"><i class="st-${esc(a.live?.status || "idle")}"></i>${esc(a.name)}<small>${esc(a.live?.status || "idle")}</small></button>`).join("")
    || `<p class="small">No agents yet: press Add the premade team on the planet's job board.</p>`;
}
async function loadChatter() {
  const s = await api("/api/agents/chatter").catch(() => null); if (!s) return;
  $("thSmall").checked = s.on; $("thMins").value = s.minutes;
  $("thSmallNote").textContent = `Two free agents chat every ${s.minutes} minutes on your local AI. Never while a job runs, never ${s.quiet}.`;
}
function bind() {
  document.querySelectorAll("#thKinds button").forEach(b => b.onclick = () => {
    kind = b.dataset.k; document.querySelectorAll("#thKinds button").forEach(x => x.classList.toggle("on", x === b)); pull(true); });
  $("thWho").onchange = () => { who = $("thWho").value; pull(true); if (who) showMind(who); };
  $("thList").onclick = e => { const n = e.target.closest(".mr-who"); if (n) showMind(n.dataset.agent); };
  $("thAgents").onclick = e => { const n = e.target.closest(".th-agent"); if (n) { showMind(n.dataset.id); loadAgents(); } };
  $("thTalk").onsubmit = async e => {
    e.preventDefault();
    try { await api("/api/agents/chat", { a: $("thA").value, b: $("thB").value, topic: $("thTopic").value.trim(), lines: 6 });
      $("thTalkMsg").textContent = "They're walking over to talk. Their lines show here and over their heads on the planet."; }
    catch (err) { $("thTalkMsg").textContent = err.message; }
  };
  const save = async () => { try { await api("/api/agents/chatter", { on: $("thSmall").checked, minutes: Number($("thMins").value) }); loadChatter(); }
    catch (err) { $("thSmallNote").textContent = err.message; } };
  $("thSmall").onchange = save; $("thMins").onchange = save;
}
let bound = false;
window.Thoughts = {
  async open() {
    if (!bound) { bound = true; bind(); }
    await loadAgents(); await loadChatter(); await pull(true);
    if (!picked && agents[0]) showMind(agents[0].id);
    clearInterval(timer);
    timer = setInterval(() => { if ($("viewThoughts").classList.contains("on")) { pull(false); loadAgents(); if (picked) showMind(picked); } }, 3000);
  },
  close() { clearInterval(timer); },
};
