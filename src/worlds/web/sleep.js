// Bedtime for the robots, shared by Agent World and the Stock World. The user picks:
//   auto   - the world decides (Agent World: night on Pacific time; Stock World: market closed or bot off)
//   custom - sleep from `sleep` to `wake` (Pacific time, may cross midnight)
//   never  - always awake
// plus "wake up" / "go to bed" for one robot or everyone, which lasts OVERRIDE_H hours.
// Saved in this browser (localStorage); it only changes what the robots do on screen.
const KEY = "worlds.bedtime.v1";
export const OVERRIDE_H = 2;
const PT = "America/Los_Angeles";

function load() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; }
}
let state = load();
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* private mode */ } }
function world(w) { return state[w] ||= { mode: "auto", sleep: "22:00", wake: "07:00", all: null, one: {} }; }

const okTime = v => /^([01]\d|2[0-3]):[0-5]\d$/.test(v);
export function getBedtime(w) { const s = world(w); return { mode: s.mode, sleep: s.sleep, wake: s.wake }; }
export function setBedtime(w, { mode, sleep, wake }) {
  const s = world(w);
  if (["auto", "custom", "never"].includes(mode)) s.mode = mode;
  if (okTime(sleep)) s.sleep = sleep;
  if (okTime(wake)) s.wake = wake;
  save();
}

function ptMinutes(d = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: PT, hour: "numeric", minute: "numeric", hour12: false })
    .formatToParts(d).map(x => [x.type, x.value]));
  return (Number(p.hour) % 24) * 60 + Number(p.minute);
}
const mins = hhmm => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3));
function inWindow(from, to, now = ptMinutes()) {
  const a = mins(from), b = mins(to);
  return a <= b ? now >= a && now < b : now >= a || now < b;
}

// wake (awake=true) or put to bed (awake=false) one robot, or everyone when id is null
export function override(w, id, awake) {
  const s = world(w), o = { awake, until: Date.now() + OVERRIDE_H * 3600e3 };
  if (id == null) { s.all = o; s.one = {}; } else s.one[id] = o;
  save();
}
export function clearOverrides(w) { const s = world(w); s.all = null; s.one = {}; save(); }
function live(o) { return o && o.until > Date.now() ? o : null; }

// should this robot be asleep now? `autoAsleep` is the world's own rule for "auto" mode
export function asleep(w, id, autoAsleep) {
  const s = world(w);
  const o = live(s.one[id]) || live(s.all);
  if (o) return !o.awake;
  if (s.mode === "never") return false;
  if (s.mode === "custom") return inWindow(s.sleep, s.wake);
  return !!autoAsleep;
}
export function overrideOf(w, id) {
  const s = world(w), o = live(s.one[id]) || live(s.all);
  return o && { awake: o.awake, mins: Math.ceil((o.until - Date.now()) / 60000) };
}

// the bedtime panel's form (same for both worlds); `rows` = [{id, name, asleep}]
export function bedtimeHtml(w, rows, autoText) {
  const b = getBedtime(w), esc = t => String(t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  return `<div class="bedtime">
    <label>Bedtime <select data-bt="mode">
      <option value="auto"${b.mode === "auto" ? " selected" : ""}>Automatic (${esc(autoText)})</option>
      <option value="custom"${b.mode === "custom" ? " selected" : ""}>My times</option>
      <option value="never"${b.mode === "never" ? " selected" : ""}>Never sleep</option></select></label>
    <div class="bt-times"${b.mode === "custom" ? "" : " hidden"}>
      <label>Sleep at <input type="time" data-bt="sleep" value="${b.sleep}"></label>
      <label>Wake at <input type="time" data-bt="wake" value="${b.wake}"></label>
      <small>Pacific time</small></div>
    <p class="bt-all"><button data-bt-all="wake">☀ Wake everyone (${OVERRIDE_H} h)</button>
      <button data-bt-all="bed">🌙 Everyone to bed (${OVERRIDE_H} h)</button>
      <button data-bt-all="clear">↺ Back to the schedule</button></p>
    <div class="bt-list">${rows.map(r => {
      const o = overrideOf(w, r.id);
      return `<div class="bt-row"><b>${esc(r.name)}</b> <small>${r.asleep ? "asleep 💤" : "awake"}${o ? ` · for ${o.mins} min` : ""}</small>
        <button data-bt-one="${esc(r.id)}" data-awake="${r.asleep ? 1 : 0}">${r.asleep ? "☀ Wake up" : "🌙 To bed"}</button></div>`;
    }).join("")}</div></div>`;
}
// hook the form up; `redraw` repaints the panel after a change
export function bindBedtime(w, root, redraw) {
  root.querySelectorAll("[data-bt]").forEach(el => el.addEventListener("change", () => {
    const v = k => root.querySelector(`[data-bt="${k}"]`)?.value;
    setBedtime(w, { mode: v("mode"), sleep: v("sleep"), wake: v("wake") });
    redraw();
  }));
  root.querySelectorAll("[data-bt-all]").forEach(el => el.addEventListener("click", () => {
    const k = el.dataset.btAll;
    if (k === "clear") clearOverrides(w); else override(w, null, k === "wake");
    redraw();
  }));
  root.querySelectorAll("[data-bt-one]").forEach(el => el.addEventListener("click", () => {
    override(w, el.dataset.btOne, el.dataset.awake === "1");
    redraw();
  }));
}
