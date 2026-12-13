// Agent minds, shared by the planet's agent panel and the Thoughts tab. Everything shown comes
// from /api/agents/{id}/mind and /api/agents/feed: real thoughts, words, jobs and results.
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const KIND = { thought: "Thinking", said: "Said", heard: "Heard", job: "Job", task: "Result", note: "Note" };
const when = ts => {
  const d = new Date(ts * 1000), s = (Date.now() - d) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
};
export function memRow(m, withName = false) {
  const who = withName ? `<b class="mr-who" data-agent="${esc(m.agent)}">${esc(m.name)}</b>` : "";
  const to = m.kind === "said" && m.otherName ? ` <small>to ${esc(m.otherName)}</small>` : "";
  const text = m.kind === "heard" ? esc(m.text) : m.kind === "said" ? `"${esc(m.text)}"` : esc(m.text);
  const head = who || to ? `<div class="mr-head">${who}${to}</div>` : "";
  return `<div class="mrow k-${esc(m.kind)}"><i>${KIND[m.kind] || esc(m.kind)}</i><div class="mr-body">${head}<span>${text}</span></div><time>${when(m.ts)}</time></div>`;
}
export function mindHtml(m) {
  const sec = (title, list, empty) => `<h4>${title}</h4><div class="mlist">${list.map(x => memRow(x)).join("") || `<p class="small">${empty}</p>`}</div>`;
  return `<div class="mind">
    <div class="mind-now"><span>Doing</span><b>${esc(m.doing)}</b>${m.live?.tool ? `<small>using ${esc(m.live.tool)}</small>` : ""}</div>
    ${sec("Thinking", m.thinking.slice(0, 6), "No thoughts yet. They show while it works on a job.")}
    ${sec("Saying", m.saying.slice(0, 8), "Hasn't talked with anyone yet.")}
    ${sec("Memory", m.memory.filter(x => ["job", "task", "note"].includes(x.kind)).slice(0, 12), "Nothing remembered yet: give it a job.")}
  </div>`;
}
