// The agents' apartment tower on Agents' Street. Ground floor: a lobby. Above it every agent has
// its own floor: a furnished apartment behind a full-height glass front with a balcony, so you
// can watch it from the street. A glass elevator runs up the back corner (its doors slide open
// at the floor the car is on) and an open stair tower climbs the side; agents on the lowest
// floors take the stairs. Everything here is in the tower's own frame: x across, +z the street
// side (glass front), y up.
import * as THREE from "three";

export const FH = 3.4;                  // floor to floor
const W = 12, D = 9, SLAB = .2;         // room width (x), depth (z)
export const Y = f => f * FH + SLAB;    // the walking surface of floor f
const STAIR_FLOORS = 2;                 // floors 1..2 walk the stairs, the rest ride

const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: .7, metalness: .05, ...o });
const M = {
  concrete: std(0x8d8a93, { roughness: .9 }), frame: std(0x24252c, { roughness: .5, metalness: .4 }),
  slab: std(0x5b5866, { roughness: .9 }), floor: std(0x8a6a52, { roughness: .65 }), wall: std(0xe9e4dc, { roughness: .95 }),
  glass: new THREE.MeshPhysicalMaterial({ color: 0xbfd8ff, transparent: true, opacity: .14, roughness: .05, metalness: .1, depthWrite: false }),
  rail: new THREE.MeshPhysicalMaterial({ color: 0xd8ecff, transparent: true, opacity: .25, roughness: .1, depthWrite: false }),
  wood: std(0x6b4a33, { roughness: .7 }), oak: std(0xb48a5e, { roughness: .6 }), sheet: std(0xf4f1ea, { roughness: .95 }),
  fabric: std(0x4b4e5c, { roughness: 1 }), steel: std(0x9aa0ab, { roughness: .35, metalness: .7 }), dark: std(0x17181d),
  leaf: std(0x3f8a4e, { roughness: .9 }), pot: std(0xd9cbb5, { roughness: .8 }), screen: new THREE.MeshBasicMaterial({ color: 0x8fd3ff }),
  warm: new THREE.MeshBasicMaterial({ color: 0xffe0b0 }), off: new THREE.MeshBasicMaterial({ color: 0x2a2a33 }),
  night: new THREE.MeshBasicMaterial({ color: 0x40507a }), car: new THREE.MeshBasicMaterial({ color: 0xfff1d6 }),
};
const box = (w, h, d, m, x, y, z, p) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, z); p.add(o); return o; };
const cyl = (r1, r2, h, m, x, y, z, p, s = 16) => { const o = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, s), m); o.position.set(x, y, z); p.add(o); return o; };
function label(text, sub, color, w = 512, h = 128) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d");
  g.fillStyle = "#141419"; g.fillRect(0, 0, w, h); g.fillStyle = color; g.fillRect(0, 0, 12, h);
  g.fillStyle = "#f4f1ea"; g.font = `600 ${Math.round(h * .42)}px Segoe UI, sans-serif`; g.textBaseline = "middle"; g.fillText(text, 34, sub ? h * .38 : h * .52);
  if (sub) { g.fillStyle = "#a7a3ad"; g.font = `${Math.round(h * .22)}px Segoe UI, sans-serif`; g.fillText(sub, 36, h * .76); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

// spots in a room: where an agent stands, which way it faces, whether it sits
export const SPOTS = {
  bed: { x: 2.2, z: -2.75, face: 0 }, desk: { x: -4.05, z: 1.1, face: -Math.PI / 2, sit: "sittype" },
  lounge: { x: -1.4, z: 2.15, face: 0, sit: "sit" }, balcony: { x: -1.2, z: 5.4, face: 0 }, window: { x: 3.8, z: 3.7, face: 0 },
};
const ELEV = { x: -4.9, z: -3.4 }, ELEV_OUT = { x: -4.9, z: -1.2 }, STAIR_IN = { x: 5.2, z: -3.25 };
const ENTRY_IN = { x: 0, z: 3.4 }, ENTRY_OUT = { x: 0, z: 8 };

export class Tower {
  constructor(parent, at, rotY) {
    this.g = new THREE.Group(); this.g.position.copy(at); this.g.rotation.y = rotY; parent.add(this.g);
    this.floors = []; this.rooms = []; this.carY = Y(0); this.carGoal = Y(0); this.pick = [];
    this.stairs = new THREE.Group(); this.g.add(this.stairs);
    this.roof = new THREE.Group(); this.g.add(this.roof);
    this.lobby(); this.car(); this.ensure(6);
  }
  v(x, z, y) { return this.g.localToWorld(new THREE.Vector3(x, y, z)); }
  local(p) { return this.g.worldToLocal(p.clone()); }
  inside(p) { const l = this.local(p); return l.x > -6.2 && l.x < 10 && l.z > -4.7 && l.z < 6.6 && (l.y > .1 || (Math.abs(l.x) < 6 && l.z < 4.6)); }
  floorOf(p) { return Math.max(0, Math.round((this.local(p).y - SLAB) / FH)); }

  // --- building ---------------------------------------------------------------------------------
  lobby() {
    const g = new THREE.Group(); this.g.add(g);
    box(W + .6, SLAB, D + 4, M.slab, 0, SLAB / 2, 1.8, g);                          // ground slab and front steps
    box(W, 3.2, .3, M.concrete, 0, 1.6 + SLAB, -D / 2, g);                         // back wall
    for (const x of [-W / 2, W / 2]) box(.3, 3.2, D, M.concrete, x, 1.6 + SLAB, 0, g);
    box(W, 3.2, .06, M.glass, 0, 1.6 + SLAB, D / 2, g);                            // glass front with doors
    for (const x of [-5.9, -3, 3, 5.9]) box(.12, 3.2, .14, M.frame, x, 1.6 + SLAB, D / 2, g);
    box(2.6, .14, .2, M.frame, 0, 2.7, D / 2, g); for (const x of [-1.3, 0, 1.3]) box(.08, 2.5, .16, M.frame, x, 1.45, D / 2, g);
    box(W + 1.4, .3, 2.6, M.frame, 0, 3.45, D / 2 + 1.1, g);                       // canopy
    box(3.2, .03, 2.2, M.warm, 0, 3.29, D / 2 + 1.1, g);
    box(3.4, 1.1, 1, M.oak, 2.6, .75, -1.2, g); box(3.6, .08, 1.2, M.dark, 2.6, 1.34, -1.2, g);   // reception
    box(2.6, .45, 1, M.fabric, -1.6, .45, 1.6, g); box(2.6, .6, .3, M.fabric, -1.6, .8, 1.15, g); // sofa
    for (const [x, z] of [[-5.3, 3.8], [5.3, 3.8], [5.3, -3.6]]) this.plant(x, z, g, 1.3);
    const mail = box(.1, 1.6, 3, M.steel, 5.8, 1.2, 1, g); mail.userData.mail = true;
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(7, 1.2), new THREE.MeshBasicMaterial({ map: label("AGENTS' TOWER", "", "#ffd36b", 768, 128) }));
    sign.position.set(0, 3.8, D / 2 + 2.42); g.add(sign);
    box(W, 3.0, .2, M.wall, 0, Y(0) + 1.5, -D / 2 + .25, g);
  }
  car() {
    const c = new THREE.Group(); this.g.add(c); this.carG = c;
    box(2, .12, 2, M.steel, 0, .06, 0, c); box(2, .06, 2, M.car, 0, 2.7, 0, c);
    for (const [x, z, w, d] of [[-1, 0, .05, 2], [1, 0, .05, 2], [0, -1, 2, .05]]) box(w, 2.7, d, M.rail, x, 1.38, z, c);
    box(1.9, .05, .05, M.steel, 0, 1.0, -.95, c);                                  // hand rail
    c.position.set(ELEV.x, Y(0), ELEV.z);
  }
  plant(x, z, p, s = 1) {
    cyl(.28 * s, .22 * s, .5 * s, M.pot, x, .25 * s + SLAB, z, p, 14);
    const l = new THREE.Mesh(new THREE.SphereGeometry(.45 * s, 12, 10), M.leaf); l.position.set(x, .85 * s + SLAB, z); l.scale.y = 1.3; p.add(l);
  }
  ensure(n) {
    const want = Math.max(6, Math.min(24, n));
    while (this.floors.length < want) this.floor(this.floors.length + 1);
    // the roof sits on top of the highest floor
    this.roof.clear(); const top = (this.floors.length + 1) * FH;
    box(W + .6, .4, D + .6, M.concrete, 0, top + .2, 0, this.roof);
    for (const [w, d, x, z] of [[W + .6, .3, 0, D / 2 + .15], [W + .6, .3, 0, -D / 2 - .15], [.3, D, W / 2 + .15, 0], [.3, D, -W / 2 - .15, 0]]) box(w, 1, d, M.concrete, x, top + .9, z, this.roof);
    cyl(1.1, 1.1, 2, M.steel, 3.5, top + 1.4, -2.5, this.roof); cyl(.08, .08, 5, M.frame, -4, top + 2.9, -3, this.roof, 6);
    this.beacon = new THREE.Mesh(new THREE.SphereGeometry(.18, 10, 8), new THREE.MeshBasicMaterial({ color: 0xff3348 })); this.beacon.position.set(-4, top + 5.5, -3); this.roof.add(this.beacon);
    for (const x of [-2, 0]) { box(1.6, .5, .8, M.wood, x, top + .65, 2.5, this.roof); const l = new THREE.Mesh(new THREE.SphereGeometry(.45, 10, 8), M.leaf); l.position.set(x, top + 1.1, 2.5); l.scale.set(1.5, .7, .8); this.roof.add(l); }
    this.stairsTo(this.floors.length);
  }
  floor(f) {
    const g = new THREE.Group(); g.position.y = f * FH; this.g.add(g);
    const room = { f, g, owner: null };
    room.wallM = M.wall.clone(); room.floorM = M.floor.clone();                    // these glow warm when it's lit
    box(W + .6, SLAB, D + .6, M.slab, 0, SLAB / 2, 0, g);                          // slab (the floor below's ceiling)
    box(W - .2, .02, D - .2, room.floorM, 0, SLAB + .01, 0, g);
    box(W + .6, .22, .3, M.frame, 0, SLAB / 2, D / 2 + 2.05, g);                   // balcony edge
    box(W + .6, SLAB, 1.9, M.slab, 0, SLAB / 2, D / 2 + 1.1, g);
    box(W + .6, 1.05, .05, M.rail, 0, SLAB + .55, D / 2 + 2.05, g);
    box(W + .6, .06, .08, M.steel, 0, SLAB + 1.08, D / 2 + 2.05, g);
    // walls: solid back and sides, the accent wall behind the bed, glass front with slim frames
    const accent = std(0x777777, { roughness: .9 }); room.accent = accent;
    box(W, FH - SLAB, .25, room.wallM, 0, SLAB + (FH - SLAB) / 2, -D / 2, g);
    box(5.2, FH - SLAB - .02, .04, accent, 2.2, SLAB + (FH - SLAB) / 2, -D / 2 + .15, g);
    box(.25, FH - SLAB, D, room.wallM, -W / 2, SLAB + (FH - SLAB) / 2, 0, g);
    box(.25, FH - SLAB, D - 1.6, room.wallM, W / 2, SLAB + (FH - SLAB) / 2, .8, g);   // right wall, a door gap to the stairs
    box(.25, .6, 1.6, M.wall, W / 2, FH - .3, -3.7, g);
    box(W, FH - SLAB, .05, M.glass, 0, SLAB + (FH - SLAB) / 2, D / 2, g);
    for (let x = -W / 2; x <= W / 2 + .01; x += 3) box(.1, FH - SLAB, .12, M.frame, x, SLAB + (FH - SLAB) / 2, D / 2, g);
    // elevator shaft (glass) and its doors
    for (const [x, z, w, d] of [[-3.8, -3.4, .06, 2.2], [-4.9, -2.3, 2.2, .06]]) {
      const s = box(w, FH - SLAB, d, M.rail, x, SLAB + (FH - SLAB) / 2, z, g); if (d < .1) s.visible = false;
    }
    room.doors = [-1, 1].map(s => box(1.05, 2.5, .06, M.steel, ELEV.x + s * .52, SLAB + 1.25, -2.3, g));
    box(2.3, .3, .1, M.frame, ELEV.x, SLAB + 2.65, -2.3, g);
    // ceiling light
    room.light = box(3, .04, 1.2, M.off, 1, FH - .03, 0, g);
    // bed: pillow to the back wall, a blanket in the owner's colour
    const bed = new THREE.Group(); bed.position.set(SPOTS.bed.x, SLAB, SPOTS.bed.z); g.add(bed);
    box(1.5, .3, 3.3, M.wood, 0, .2, 0, bed); box(1.4, .2, 3.1, M.sheet, 0, .43, 0, bed);
    box(1.6, 1.0, .12, M.wood, 0, .55, -1.65, bed); box(1.0, .16, .5, M.sheet, 0, .6, -1.25, bed);
    const blanket = std(0x888888, { roughness: .85 }); room.blanket = blanket;
    const flat = box(1.44, .1, 1.9, blanket, 0, .56, .6, bed);
    const cover = new THREE.Group(); cover.visible = false; bed.add(cover);
    const quilt = new THREE.Mesh(new THREE.CylinderGeometry(.72, .72, 2.1, 24, 1, false, -Math.PI / 2, Math.PI), blanket);
    quilt.rotation.x = Math.PI / 2; quilt.scale.set(1, 1, .85); quilt.position.set(0, .5, .55); cover.add(quilt);
    room.bed = bed; room.flat = flat; room.cover = cover;
    box(.6, .5, .5, M.oak, 3.5, SLAB + .25, -3.9, g); room.lamp = cyl(.16, .2, .3, M.off, 3.5, SLAB + .65, -3.9, g, 12);   // nightstand + lamp
    // desk with a screen, a stool
    box(1, .06, 2.2, M.oak, -5.35, SLAB + .9, 1.1, g); for (const z of [.1, 2.1]) box(.9, .9, .06, M.oak, -5.35, SLAB + .45, z, g);
    room.screen = box(.05, .75, 1.3, M.off, -5.75, SLAB + 1.4, 1.1, g); box(.06, .82, 1.38, M.dark, -5.79, SLAB + 1.4, 1.1, g);
    cyl(.32, .32, .08, M.fabric, -4.15, SLAB + .5, 1.1, g, 18); cyl(.05, .05, .45, M.steel, -4.15, SLAB + .24, 1.1, g, 6);
    // lounge: an armchair facing the window, a rug, a floor lamp, a plant, a bookshelf
    const rug = new THREE.Mesh(new THREE.CircleGeometry(1.6, 40), std(0x3d3a48, { roughness: 1 })); rug.rotation.x = -Math.PI / 2; rug.position.set(-1.4, SLAB + .02, 2.4); g.add(rug);
    room.rug = rug;
    box(1.3, .45, 1.1, M.fabric, -1.4, SLAB + .23, 2.05, g); box(1.3, .8, .25, M.fabric, -1.4, SLAB + .6, 1.5, g);
    for (const x of [-2.05, -.75]) box(.22, .35, 1.1, M.fabric, x, SLAB + .55, 2.05, g);
    box(.8, .4, .5, M.oak, .35, SLAB + .2, 2.3, g);                                  // side table
    cyl(.03, .03, 1.8, M.dark, -2.9, SLAB + .9, 1.5, g, 6); room.flamp = cyl(.25, .32, .35, M.off, -2.9, SLAB + 1.9, 1.5, g, 14);
    this.plant(5.2, 3.7, g, 1.1);
    box(2.4, 2.2, .4, M.oak, -1.6, SLAB + 1.1, -4.2, g);
    const bc = ["#c44", "#3a7bd5", "#e0b040", "#4a9", "#a5c", "#ddd"];
    for (let i = 0; i < 14; i++) box(.13, .48, .3, std(bc[(i * 7 + f) % 6]), -2.65 + i * .15, SLAB + (i < 7 ? 1.55 : .75), -4.15, g);
    // name plate on the balcony rail
    room.plate = new THREE.Mesh(new THREE.PlaneGeometry(2.4, .5), new THREE.MeshBasicMaterial({ map: label("Vacant", "", "#555") }));
    room.plate.position.set(3.4, SLAB + .62, D / 2 + 2.1); g.add(room.plate);
    g.traverse(o => { if (o.isMesh) { o.userData.room = f; this.pick.push(o); } });
    this.floors.push(g); this.rooms.push(room);
  }
  stairsTo(n) {
    this.stairs.clear();
    const stepGeo = new THREE.BoxGeometry(1.5, .14, .55), per = 10, rise = FH / 2 / per, run = 5 / per;
    const steps = new THREE.InstancedMesh(stepGeo, M.concrete, (n + 1) * per * 2); let k = 0; const m4 = new THREE.Matrix4();
    for (let f = 0; f <= n; f++) {
      for (let i = 0; i < per; i++) {
        m4.makeTranslation(7.1, Y(f) + (i + 1) * rise - .07, -2.5 + (i + .5) * run); steps.setMatrixAt(k++, m4);
        m4.makeTranslation(8.9, Y(f) + FH / 2 + (i + 1) * rise - .07, 2.5 - (i + .5) * run); steps.setMatrixAt(k++, m4);
      }
      box(3.6, SLAB, 1.5, M.slab, 8, Y(f) + FH / 2 - SLAB / 2, 3.25, this.stairs);    // half landing
      box(3.6, SLAB, 1.5, M.slab, 8, Y(f) - SLAB / 2, -3.25, this.stairs);            // floor landing
    }
    this.stairs.add(steps);
    const h = (n + 1) * FH;
    for (const [x, z] of [[6.2, -4], [9.8, -4], [6.2, 4], [9.8, 4]]) box(.18, h, .18, M.frame, x, h / 2, z, this.stairs);
    box(.04, h, 8, M.rail, 9.8, h / 2, 0, this.stairs);
    for (let f = 1; f <= n; f++) box(3.6, .1, .1, M.frame, 8, Y(f) + 1.05, 4, this.stairs);
  }

  // --- who lives where, lights, the elevator ------------------------------------------------------
  setRoom(i, agent, color) {
    if (this.rooms.length <= i) this.ensure(i + 1);
    const r = this.rooms[i], id = agent?.id || null;
    if (r.owner === id && r.name === agent?.name) return;
    r.owner = id; r.name = agent?.name;
    const c = new THREE.Color(color || 0x777777);
    r.blanket.color.copy(c); r.accent.color.copy(agent ? c.clone().lerp(new THREE.Color(0xe9e4dc), .55) : new THREE.Color(0xd8d3cb));
    r.plate.material.map?.dispose(); r.plate.material.map = label(agent ? agent.name : "Vacant", agent ? `floor ${r.f}` : "", agent ? "#" + c.getHexString() : "#555"); r.plate.material.needsUpdate = true;
    r.g.traverse(o => { if (o.isMesh) o.userData.agent = id || undefined; });
  }
  // state: "away" | "home" | "asleep"
  light(i, state, night) {
    const r = this.rooms[i]; if (!r) return;
    const on = state === "home";
    r.light.material = on ? M.warm : state === "asleep" ? M.night : M.off;
    r.lamp.material = state !== "away" ? M.warm : M.off; r.flamp.material = on && night ? M.warm : M.off;
    r.screen.material = on ? M.screen : M.off;
    const glow = on ? (night ? 0x5a3c1c : 0x1e1508) : state === "asleep" && night ? 0x0c1020 : 0x000000;
    if (r.glow !== glow) { r.glow = glow; for (const m of [r.wallM, r.floorM, r.accent]) m.emissive.setHex(glow); }
  }
  spot(i, key) { const s = SPOTS[key]; return this.v(s.x, s.z, Y(i + 1)); }
  update(dt, t, riders) {
    // the car goes where someone is waiting for it or riding it
    if (riders.length) this.carGoal = riders[0];
    const d = this.carGoal - this.carY; this.carY += Math.sign(d) * Math.min(Math.abs(d), 7 * dt);
    this.carG.position.y = this.carY;
    this.rooms.forEach(r => { const open = Math.abs(this.carY - Y(r.f)) < .15 ? 1 : 0;
      r.doors.forEach((dr, k) => { const want = ELEV.x + (k ? 1 : -1) * (.52 + open * .95); dr.position.x += (want - dr.position.x) * Math.min(1, dt * 5); }); });
    if (this.beacon) this.beacon.visible = Math.sin(t * 3) > 0;
  }
  carSpot(p) { const l = this.local(p); return Math.hypot(l.x - ELEV.x, l.z - ELEV.z) < .5; }

  // --- routes (world points): through the lobby, then the stairs or the elevator ---------------------
  up(f) {   // lobby -> floor f's door (f >= 1)
    if (f <= STAIR_FLOORS) {
      const p = [this.v(STAIR_IN.x, STAIR_IN.z, Y(0)), this.v(7.1, -3.25, Y(0))];
      for (let k = 0; k < f; k++) p.push(this.v(7.1, -2.5, Y(k)), this.v(7.1, 2.5, Y(k) + FH / 2), this.v(7.1, 3.3, Y(k) + FH / 2), this.v(8.9, 3.3, Y(k) + FH / 2),
        this.v(8.9, 2.5, Y(k) + FH / 2), this.v(8.9, -2.5, Y(k + 1)), this.v(8.9, -3.25, Y(k + 1)), this.v(7.1, -3.25, Y(k + 1)));
      p.push(this.v(STAIR_IN.x, STAIR_IN.z, Y(f)));
      return p;
    }
    return [this.v(ELEV_OUT.x, ELEV_OUT.z, Y(0)), this.v(ELEV.x, ELEV.z, Y(0)), this.v(ELEV.x, ELEV.z, Y(f)), this.v(ELEV_OUT.x, ELEV_OUT.z, Y(f))];
  }
  route(from, to, toFloor) {
    const inF = this.inside(from) ? this.floorOf(from) : -1, path = [];
    if (inF === toFloor && toFloor >= 0) return [to.clone()];
    if (inF >= 1) path.push(...this.up(inF).reverse());
    if (inF >= 0 && toFloor < 0) path.push(this.v(ENTRY_IN.x, ENTRY_IN.z, Y(0)), this.v(ENTRY_OUT.x, ENTRY_OUT.z, 0));
    if (inF < 0 && toFloor >= 0) path.push(this.v(ENTRY_OUT.x, ENTRY_OUT.z, 0), this.v(ENTRY_IN.x, ENTRY_IN.z, Y(0)));
    if (toFloor >= 1) path.push(...this.up(toFloor));
    path.push(to.clone());
    return path;
  }
  view(i) {   // a camera spot in front of floor i+1, looking in
    const f = i + 1;
    return { pos: this.v(1.5, D / 2 + 11, Y(f) + 4.2), look: this.v(.5, -.5, Y(f) + .9) };
  }
}
