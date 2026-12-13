// A robot's home: a real apartment (bed, desk, couch, kitchen, shelf, plants, lamp, rug) built in
// metres for a 1.7 m robot, and a "roamer" that walks the robot between places and uses them.
// Static furniture is merged into one mesh per material, so a room costs a handful of draw calls.
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { animateRobot, LIE, SEAT } from "/static/robot.js";

export const ROBOT_M = 1.7;            // the robot's height inside a home, in metres

// shared materials (one set for every home)
const M = {
  wood: new THREE.MeshStandardMaterial({ color: 0x6b4630, roughness: .55 }),
  floor: new THREE.MeshStandardMaterial({ color: 0x5a3b28, roughness: .45, emissive: 0x2a170c }),
  wall: new THREE.MeshStandardMaterial({ color: 0x6a5c60, roughness: .9, emissive: 0x3a2e30 }),
  white: new THREE.MeshStandardMaterial({ color: 0xece8e6, roughness: .85, emissive: 0x3a3634 }),
  fabric: new THREE.MeshStandardMaterial({ color: 0x3e3b45, roughness: .95, emissive: 0x16141a }),
  dark: new THREE.MeshStandardMaterial({ color: 0x17141a, roughness: .4, metalness: .5 }),
  steel: new THREE.MeshStandardMaterial({ color: 0x9a9ca3, roughness: .3, metalness: .85 }),
  stone: new THREE.MeshStandardMaterial({ color: 0xd8d3cf, roughness: .35 }),
  leaf: new THREE.MeshStandardMaterial({ color: 0x2f7a46, roughness: .7 }),
  pot: new THREE.MeshStandardMaterial({ color: 0xc9b8a6, roughness: .8 }),
  rug: new THREE.MeshStandardMaterial({ color: 0x5a1a28, roughness: 1 }),
  frame: new THREE.MeshStandardMaterial({ color: 0x1c1d22, roughness: .35, metalness: .7 }),
  light: new THREE.MeshBasicMaterial({ color: 0xfff1e0, toneMapped: false }),
  lamp: new THREE.MeshBasicMaterial({ color: 0xffd9a8, toneMapped: false }),
  glass: new THREE.MeshStandardMaterial({ color: 0x9fb4c8, roughness: .05, metalness: .9, transparent: true, opacity: .14, depthWrite: false }),
};
const RB = (w, h, d, r = .04) => new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2 - .001, h / 2 - .001, d / 2 - .001));

// collects pieces, then merges them per material
export class Kit {
  constructor() { this.parts = new Map(); this.keep = []; }
  add(geo, mat, x, y, z, ry = 0, rx = 0, rz = 0) {
    const m = new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(1, 1, 1));
    const g = (geo.index ? geo.toNonIndexed() : geo.clone()).applyMatrix4(m);
    for (const k of Object.keys(g.attributes)) if (!["position", "normal", "uv"].includes(k)) g.deleteAttribute(k);
    if (!g.attributes.uv) g.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(g.attributes.position.count * 2), 2));
    (this.parts.get(mat) || this.parts.set(mat, []).get(mat)).push(g);
  }
  box(w, h, d, mat, x, y, z, ry = 0, r = .03) { this.add(RB(w, h, d, r), mat, x, y, z, ry); }
  build(group) {
    for (const [mat, geos] of this.parts) {
      const mesh = new THREE.Mesh(mergeGeometries(geos), mat);
      mesh.raycast = () => {};
      group.add(mesh);
    }
    return group;
  }
}

// a place-local frame helper: (x, z) rotated by ry around (ox, oz)
function at(ox, oz, ry) {
  const c = Math.cos(ry), s = Math.sin(ry);
  return (x, z) => [ox + x * c + z * s, oz - x * s + z * c];
}

// ---- pieces (each adds to the kit at a spot, facing ry; most return the spots they offer) ----
export function bed(k, ox, oz, ry, duvetMat) {
  const p = at(ox, oz, ry);
  const put = (w, h, d, mat, x, y, z, r) => { const [X, Z] = p(x, z); k.box(w, h, d, mat, X, y, Z, ry, r); };
  put(1.7, .28, 2.15, M.wood, 0, .2, 0);                  // frame
  for (const [x, z] of [[-.78, -1], [.78, -1], [-.78, 1], [.78, 1]]) put(.08, .14, .08, M.wood, x, .07, z);
  put(1.6, .24, 2.0, M.white, 0, .46, .02, .08);          // mattress
  put(1.75, 1.05, .1, M.wood, 0, .55, -1.1, .03);         // headboard
  put(1.66, .05, .05, M.lamp, 0, 1.06, -1.04);            // reading light strip
  for (const x of [-.4, .4]) put(.6, .13, .38, M.white, x, .64, -.78, .06);   // pillows
  // duvet: flat (bed made) and a raised cover over a sleeping robot; both kept separate to toggle
  const flat = new THREE.Mesh(RB(1.66, .08, 1.4, .03), duvetMat), cover = new THREE.Mesh(RB(1.66, .34, 1.45, .12), duvetMat);
  for (const [m, y] of [[flat, .62], [cover, .72]]) { const [X, Z] = p(0, .32); m.position.set(X, y, Z); m.rotation.y = ry; }
  cover.visible = false;
  return { flat, cover, top: .58, spot: { name: "bed", ...xz(p(0, .12)), ry, pose: "lie", top: .58, ap: p(1.25, .3) } };
}
export function nightstand(k, ox, oz, ry) {
  const p = at(ox, oz, ry), [X, Z] = p(0, 0);
  k.box(.5, .5, .42, M.wood, X, .25, Z, ry);
  k.add(new THREE.CylinderGeometry(.07, .1, .3, 12), M.dark, X, .65, Z);
  k.add(new THREE.CylinderGeometry(.13, .18, .18, 16), M.lamp, X, .88, Z);
}
export function desk(k, ox, oz, ry, screenMat) {
  const p = at(ox, oz, ry);
  const put = (w, h, d, mat, x, y, z, r) => { const [X, Z] = p(x, z); k.box(w, h, d, mat, X, y, Z, ry, r); };
  put(1.6, .05, .72, M.wood, 0, .74, 0, .015);
  for (const x of [-.76, .76]) put(.05, .72, .66, M.dark, x, .36, 0, .01);
  put(.5, .03, .16, M.dark, 0, .775, .1);                 // keyboard
  for (const s of [-1, 1]) put(.62, .38, .03, M.dark, s * .34, 1.08, -.24, .01);   // two monitors
  for (const s of [-1, 1]) put(.04, .2, .04, M.dark, s * .34, .86, -.26);
  const screens = [-1, 1].map(s => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(.58, .34), screenMat);
    const [X, Z] = p(s * .34, -.22); m.position.set(X, 1.08, Z); m.rotation.y = ry; return m;
  });
  // office chair (static; the robot sits on it)
  put(.5, .08, .5, M.fabric, 0, .47, .55, .03);
  put(.48, .6, .07, M.fabric, 0, .82, .82, .03);
  put(.05, .4, .05, M.steel, 0, .25, .55);
  for (let i = 0; i < 5; i++) { const a = i / 5 * Math.PI * 2; const [X, Z] = p(Math.cos(a) * .22, .55 + Math.sin(a) * .22); k.box(.05, .04, .05, M.steel, X, .04, Z); }
  return { screens, spot: { name: "desk", ...xz(p(0, .58)), ry: ry + Math.PI, pose: "sit", top: .51, ap: p(.1, 1.15) } };
}
export function couch(k, ox, oz, ry) {
  const p = at(ox, oz, ry);
  const put = (w, h, d, mat, x, y, z, r) => { const [X, Z] = p(x, z); k.box(w, h, d, mat, X, y, Z, ry, r); };
  put(2.1, .3, .9, M.fabric, 0, .25, 0, .06);
  for (const x of [-.52, .52]) put(1.0, .16, .74, M.fabric, x, .46, .06, .07);
  put(2.1, .48, .2, M.fabric, 0, .62, -.36, .08);
  for (const x of [-1.0, 1.0]) put(.18, .5, .9, M.fabric, x, .38, 0, .07);
  put(.42, .34, .12, M.rug, -.6, .66, -.2, .06);          // cushion
  const [X, Z] = p(0, 1.05);                               // coffee table
  k.box(1.0, .05, .55, M.wood, X, .4, Z, ry, .02);
  for (const [x, z] of [[-.45, -.22], [.45, -.22], [-.45, .22], [.45, .22]]) { const [a, b] = p(x, 1.05 + z); k.box(.04, .38, .04, M.dark, a, .19, b); }
  return { spot: { name: "couch", ...xz(p(.4, .1)), ry, pose: "sit", top: .52, ap: p(.4, .75) } };
}
export function kitchen(k, ox, oz, ry) {
  const p = at(ox, oz, ry);
  const put = (w, h, d, mat, x, y, z, r) => { const [X, Z] = p(x, z); k.box(w, h, d, mat, X, y, Z, ry, r); };
  put(2.2, .86, .6, M.dark, 0, .43, 0, .02);              // base cabinets
  put(2.26, .05, .64, M.stone, 0, .885, 0, .01);           // counter
  put(2.2, .7, .34, M.dark, 0, 1.85, -.13, .02);           // wall cabinets
  put(2.0, .03, .03, M.lamp, 0, 1.48, -.18);               // under-cabinet light
  put(.5, .02, .35, M.steel, .5, .91, 0);                  // sink
  put(.06, .28, .06, M.steel, .5, 1.04, -.2);              // tap
  put(.7, 1.9, .66, M.steel, 1.5, .95, .02, .04);          // fridge
  return { spot: { name: "kitchen", ...xz(p(.1, .62)), ry: ry + Math.PI, pose: "type", ap: p(.1, .62) } };
}
export function shelf(k, ox, oz, ry) {
  const p = at(ox, oz, ry);
  const put = (w, h, d, mat, x, y, z, r) => { const [X, Z] = p(x, z); k.box(w, h, d, mat, X, y, Z, ry, r); };
  for (const x of [-.6, .6]) put(.04, 1.9, .34, M.wood, x, .95, 0, .01);
  for (let i = 0; i < 5; i++) put(1.22, .03, .34, M.wood, 0, .02 + i * .46, 0, .01);
  const cols = [M.rug, M.white, M.dark, M.pot, M.leaf];
  for (let r = 0; r < 4; r++) for (let i = 0; i < 6; i++) if ((r * 7 + i * 3) % 5) put(.07, .3 - (i % 3) * .03, .24, cols[(r + i) % cols.length], -.45 + i * .17, .2 + r * .46, 0, .01);
  return { spot: { name: "shelf", ...xz(p(0, .75)), ry: ry + Math.PI, pose: "think", ap: p(0, .75) } };
}
export function plant(k, x, z, s = 1) {
  k.add(new THREE.CylinderGeometry(.2 * s, .15 * s, .4 * s, 16), M.pot, x, .2 * s, z);
  for (let i = 0; i < 9; i++) {
    const a = i * 2.4, r = .1 + (i % 3) * .06;
    k.add(new THREE.SphereGeometry(.16 * s, 8, 6).scale(.55, 1.6, .55), M.leaf, x + Math.cos(a) * r * s, (.55 + (i % 4) * .14) * s, z + Math.sin(a) * r * s, 0, Math.cos(a) * .5, Math.sin(a) * .5);
  }
}
export function floorLamp(k, x, z) {
  k.add(new THREE.CylinderGeometry(.16, .16, .03, 20), M.dark, x, .015, z);
  k.add(new THREE.CylinderGeometry(.015, .015, 1.5, 8), M.steel, x, .76, z);
  k.add(new THREE.CylinderGeometry(.14, .22, .26, 20, 1, true), M.lamp, x, 1.55, z);
}
export function rug(k, x, z, w, d, ry = 0) { k.add(RB(w, .015, d, .005), M.rug, x, .008, z, ry); }
const xz = ([x, z]) => ({ x, z });

// ---- a whole home, the window wall at +z (looking out over the plaza) ----
// width 7.2 x depth 6 x height 3; returns {group, spots, bed, screens}
export function buildHome(color) {
  const k = new Kit(), g = new THREE.Group();
  const W = 7.2, D = 6, H = 3, hw = W / 2, hd = D / 2;
  k.box(W + .3, .14, D + .3, M.floor, 0, -.07, 0, 0, .01);
  k.box(W + .3, .2, D + .3, M.dark, 0, H + .1, 0, 0, .01);                 // ceiling slab
  k.box(W + .3, H, .15, M.wall, 0, H / 2, -hd - .075, 0, .01);             // back wall
  for (const s of [-1, 1]) k.box(.15, H, D, M.wall, s * (hw + .075), H / 2, 0, 0, .01);
  for (const x of [-2, 0, 2]) k.box(1.1, .03, .5, M.light, x, H - .02, -.6);   // ceiling lights
  // window wall: knee wall, sill, frame grid of real windows (mullions and a transom)
  k.box(W + .3, .5, .18, M.wall, 0, .25, hd, 0, .01);
  k.box(W + .3, .06, .3, M.stone, 0, .53, hd, 0, .01);
  k.box(W + .3, .22, .2, M.frame, 0, H - .11, hd, 0, .01);
  for (let i = 0; i <= 6; i++) k.box(.09, H - .55, .16, M.frame, -hw + i * W / 6, .55 + (H - .55) / 2, hd, 0, .01);
  k.box(W, .07, .14, M.frame, 0, 2.2, hd, 0, .01);
  // furniture
  const duvet = new THREE.MeshStandardMaterial({ color: new THREE.Color(color).lerp(new THREE.Color(0x777777), .35).multiplyScalar(.8), roughness: .9 });
  const screenMat = new THREE.MeshBasicMaterial({ color, toneMapped: false, transparent: true, opacity: .8 });
  const B = bed(k, -2.35, -1.9, 0, duvet);
  nightstand(k, -1.15, -2.7, 0);
  const Dk = desk(k, 2.0, -2.55, 0, screenMat);
  const Sh = shelf(k, .15, -2.82, 0);
  const Kt = kitchen(k, 3.25, .6, -Math.PI / 2);
  const C = couch(k, -3.05, 1.2, Math.PI / 2);
  rug(k, -.6, .9, 2.6, 2.0);
  plant(k, -3.1, 2.6, 1.1); plant(k, 1.5, 2.55, .9);
  floorLamp(k, -3.2, -.25);
  // glass panes, one per window (separate: transparent)
  const panes = new THREE.Mesh(new THREE.PlaneGeometry(W, H - .55), M.glass);
  panes.position.set(0, .55 + (H - .55) / 2, hd + .04); panes.renderOrder = 3;
  k.build(g); g.add(B.flat, B.cover, ...Dk.screens, panes);
  const spots = {
    desk: Dk.spot, bed: B.spot, couch: C.spot, kitchen: Kt.spot, shelf: Sh.spot,
    window: { name: "window", x: -.4, z: 2.35, ry: 0, pose: "think", ap: [-.4, 2.35] },
    plant: { name: "plant", x: -2.55, z: 2.2, ry: Math.atan2(-.55, .4), pose: "type", ap: [-2.55, 2.2] },
  };
  return { group: g, spots, bed: B, screenMat, hub: [0, .4], size: { W, D, H } };
}

// ---- roaming: walk the robot to a spot (through the middle of the room) and use it ----
// want: "work" (desk), "sleep" (bed) or "free" (a random activity every 15-35 s).
const FREE = ["couch", "kitchen", "window", "shelf", "plant", "couch", "window"];
export function makeRoamer(robot, home, opts = {}) {
  const H = opts.height ?? ROBOT_M;
  const st = { spot: null, path: [], goal: null, until: 0, pos: new THREE.Vector2(home.hub[0], home.hub[1]), ry: 0, posed: false, last: null };
  const go = (name, now) => {
    const s = home.spots[name]; if (!s) return;
    st.goal = name; st.posed = false;
    const from = st.spot ? home.spots[st.spot] : null;
    st.path = [];
    if (from?.ap) st.path.push(new THREE.Vector2(...from.ap));
    for (const v of [...(from?.via || [])].reverse()) st.path.push(new THREE.Vector2(...v));
    st.path.push(new THREE.Vector2(...home.hub));
    for (const v of s.via || []) st.path.push(new THREE.Vector2(...v));
    st.path.push(new THREE.Vector2(...s.ap));
    st.spot = null;
    st.until = now + 15 + Math.random() * 20;
  };
  function update(t, want, override) {
    const dt = st.last == null ? 0 : Math.min(.1, t - st.last); st.last = t;
    const goal = want === "work" ? "desk" : want === "sleep" ? "bed" : null;
    if (goal && st.goal !== goal) go(goal, t);
    else if (!goal && (!st.goal || st.goal === "desk" || st.goal === "bed" || (st.spot && t > st.until))) {
      let n; do { n = FREE[Math.floor(Math.random() * FREE.length)]; } while (n === st.goal);
      go(n, t);
    }
    let mode = "idle";
    if (st.path.length) {                       // walking
      const nxt = st.path[0], d = nxt.clone().sub(st.pos), len = d.length(), step = .9 * dt;
      if (len <= step) { st.pos.copy(nxt); st.path.shift(); } else st.pos.addScaledVector(d, step / len);
      if (len > .01) st.ry = Math.atan2(d.x, d.y);
      robot.position.set(st.pos.x, 0, st.pos.y); robot.rotation.y = st.ry;
      mode = "walk";
      if (!st.path.length) st.spot = st.goal;
    } else if (st.spot) {                       // using the spot
      const s = home.spots[st.spot];
      robot.rotation.y = s.ry;
      if (s.pose === "sit") { robot.position.set(s.x, s.top - SEAT * H, s.z); mode = want === "work" ? "sittype" : "sit"; }
      else if (s.pose === "lie") { robot.position.set(s.x, s.top - LIE * H, s.z); mode = "sleep"; }
      else { robot.position.set(s.x, 0, s.z); mode = s.pose; }
      st.pos.set(s.x, s.z);
    }
    if (override && mode !== "walk" && mode !== "sleep") {       // cheer / sad / wave: stand up for it
      mode = override; const s = st.spot && home.spots[st.spot];
      if (s?.pose === "sit") robot.position.y = 0;
    }
    const asleep = mode === "sleep";
    home.bed.cover.visible = asleep; home.bed.flat.visible = !asleep;
    animateRobot(robot, t, mode, opts.speed?.() ?? 1);
    return { mode, spot: st.spot, walking: st.path.length > 0 };
  }
  return { update, state: st };
}
