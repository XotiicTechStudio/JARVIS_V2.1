// The XTECH robot (the user's model, models/xtech-robot.glb) for every world. The file is shape
// only (no colours, no skeleton), so here we paint it like the reference picture (white shell,
// black joints and head, a glowing cyan visor ring) and cut it into parts with joints (head,
// arms at the shoulders, legs at the hips) so it can walk, type, wave, cheer and slump.
import * as THREE from "three";

let base = null;          // {parts: {name: {geo, pivot}}, height}
let loading = null;

async function readGlb(url) {
  const buf = await (await fetch(url)).arrayBuffer();
  const dv = new DataView(buf);
  const jsonLen = dv.getUint32(12, true);
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, jsonLen)));
  const binStart = 20 + jsonLen + 8;
  const acc = i => {
    const a = json.accessors[i], bv = json.bufferViews[a.bufferView];
    const off = binStart + (bv.byteOffset || 0) + (a.byteOffset || 0);
    const n = a.count * (a.type === "VEC3" ? 3 : 1);
    return a.componentType === 5126 ? new Float32Array(buf.slice(off, off + n * 4))
      : a.componentType === 5125 ? new Uint32Array(buf.slice(off, off + n * 4)) : new Uint16Array(buf.slice(off, off + n * 2));
  };
  const prim = json.meshes[0].primitives[0];
  return { pos: acc(prim.attributes.POSITION), idx: acc(prim.indices) };
}

const WHITE = [0.93, 0.94, 0.95], BLACK = [0.035, 0.037, 0.045], METAL = [0.32, 0.33, 0.36], CYAN = [0.25, 0.95, 1.0];

async function prepare() {
  const { pos, idx } = await readGlb("/static/models/xtech-robot.glb");
  let ymin = Infinity, ymax = -Infinity;
  for (let i = 1; i < pos.length; i += 3) { ymin = Math.min(ymin, pos[i]); ymax = Math.max(ymax, pos[i]); }
  const H = ymax - ymin, CX = -0.025;
  const n = pos.length / 3;
  const hOf = i => (pos[i * 3 + 1] - ymin) / H;
  // which part a point belongs to (from where it sits: the model's arms hang clear of the body)
  const partOf = (x, h) => {
    const ax = Math.abs(x - CX);
    if (h > 0.855) return "head";
    if (h > 0.395 && ax > (h >= 0.6 ? 0.185 : 0.215)) return x < CX ? "armL" : "armR";
    if (h < 0.53) return x < CX ? "legL" : "legR";
    return "body";
  };
  // the paint job, matching the reference picture
  const colour = (x, y, z, h) => {
    const ax = Math.abs(x - CX);
    if (h > 0.865) return (z > 0.015 && Math.abs(x + 0.02) > 0.074 && h < 0.982 && h > 0.89) ? CYAN : BLACK;
    if (h > 0.84) return BLACK;                                         // neck
    const arm = h > 0.395 && ax > (h >= 0.6 ? 0.185 : 0.215);
    if (arm) {
      if (h < 0.475) return h < 0.44 ? WHITE : BLACK;                   // fingers / palm
      if (h < 0.53) return METAL;                                        // wrist actuators
      if (h > 0.645 && h < 0.70 && ax > 0.27) return BLACK;             // elbow pads
      return WHITE;
    }
    if (h > 0.70) return (h > 0.80 && ax > 0.12 && ax < 0.17) ? BLACK : WHITE;  // chest, straps
    if (h > 0.645) return BLACK;                                         // waist band
    if (h > 0.535) return h > 0.6 ? BLACK : METAL;                       // hip joints
    if (h > 0.33) return ax < 0.055 ? BLACK : WHITE;                     // thighs
    if (h > 0.29) return WHITE;                                          // knees
    if (h > 0.10) return z > -0.035 ? WHITE : BLACK;                     // shins / actuators
    if (h > 0.07) return METAL;                                          // ankles
    return h < 0.012 ? WHITE : BLACK;                                    // shoes and soles
  };
  const col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) col.set(colour(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2], hOf(i)), i * 3);
  // split the triangles into parts by their middle point
  const tris = {};
  for (let t = 0; t < idx.length; t += 3) {
    const a = idx[t], b = idx[t + 1], c = idx[t + 2];
    const x = (pos[a * 3] + pos[b * 3] + pos[c * 3]) / 3, h = (hOf(a) + hOf(b) + hOf(c)) / 3;
    (tris[partOf(x, h)] ||= []).push(a, b, c);
  }
  // joints, in model units, with the feet at y = 0
  const J = { head: [CX, 0.85 * H, -0.02], armL: [CX - 0.2, 0.80 * H, -0.02], armR: [CX + 0.2, 0.80 * H, -0.02],
              legL: [CX - 0.09, 0.53 * H, 0], legR: [CX + 0.09, 0.53 * H, 0], body: [CX, 0.53 * H, 0] };
  const parts = {};
  for (const [name, list] of Object.entries(tris)) {
    const map = new Map(), p = [], c = [], ix = [];
    const [jx, jy, jz] = J[name];
    for (const v of list) {
      let k = map.get(v);
      if (k === undefined) {
        k = map.size; map.set(v, k);
        p.push(pos[v * 3] - jx, pos[v * 3 + 1] - ymin - jy, pos[v * 3 + 2] - jz);
        c.push(col[v * 3], col[v * 3 + 1], col[v * 3 + 2]);
      }
      ix.push(k);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(c, 3));
    g.setIndex(ix); g.computeVertexNormals();
    parts[name] = { geo: g, pivot: new THREE.Vector3(jx, jy, jz) };
  }
  return { parts, height: H };
}

export function loadRobot() {
  if (!loading) loading = prepare().then(b => { base = b; return b; });
  return loading;
}
export function robotReady() { return base !== null; }

function material() {
  const m = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: .32, metalness: .15, clearcoat: .8, clearcoatRoughness: .2 });
  // the cyan visor ring glows (it's the only cyan in the paint)
  m.onBeforeCompile = sh => {
    sh.fragmentShader = sh.fragmentShader.replace("#include <emissivemap_fragment>",
      "#include <emissivemap_fragment>\n totalEmissiveRadiance += vColor.rgb * step(0.45, vColor.b - vColor.r) * 2.2;");
  };
  return m;
}
const MAT = { m: null };

// A robot: a THREE.Group, `height` world units tall, feet at y=0, facing +z.
// `accent` tints a light strip on its chest (each agent or bot its own colour).
export function makeRobot(height = 2, accent = 0x3fe8ff) {
  const g = new THREE.Group();
  if (!base) return g;
  MAT.m ||= material();
  const s = height / base.height;
  const rig = new THREE.Group(); rig.scale.setScalar(s); g.add(rig);
  const parts = {};
  for (const [name, p] of Object.entries(base.parts)) {
    const holder = new THREE.Group(); holder.position.copy(p.pivot);
    const mesh = new THREE.Mesh(p.geo, MAT.m); holder.add(mesh);
    (name === "head" || name.startsWith("arm") ? (parts.body ? parts.body.holder : rig) : rig).add(holder);
    parts[name] = { holder, rest: holder.position.clone() };
  }
  // the head and arms ride on the body so the body can lean and bob
  for (const k of ["head", "armL", "armR"]) if (parts[k] && parts.body) {
    parts.body.holder.add(parts[k].holder);
    parts[k].holder.position.copy(base.parts[k].pivot).sub(base.parts.body.pivot);
    parts[k].rest = parts[k].holder.position.clone();
  }
  const strip = new THREE.Mesh(new THREE.BoxGeometry(.16, .012, .01), new THREE.MeshBasicMaterial({ color: accent, toneMapped: false }));
  strip.position.set(-0.025, 0.76 * base.height - base.parts.body.pivot.y, 0.115);
  parts.body?.holder.add(strip);
  g.userData.robot = { parts, strip, phase: Math.random() * 6 };
  return g;
}

// Pose a robot for this frame. mode: idle | walk | work (typing) | think | cheer | sad | wave
export function animateRobot(g, t, mode = "idle", speed = 1) {
  const r = g.userData.robot; if (!r) return;
  const P = r.parts, k = t * speed + r.phase;
  const set = (name, x = 0, y = 0, z = 0) => { const p = P[name]; if (p) p.holder.rotation.set(x, y, z); };
  let bob = 0, lean = 0;
  set("head"); set("armL"); set("armR"); set("legL"); set("legR"); set("body");
  if (mode === "walk") {
    const s = Math.sin(k * 6);
    set("legL", s * .5); set("legR", -s * .5);
    set("armL", -s * .45, 0, -.05); set("armR", s * .45, 0, .05);
    bob = Math.abs(Math.cos(k * 6)) * .025; lean = .06;
    set("head", 0, Math.sin(k * 3) * .08);
  } else if (mode === "work") {
    set("armL", -1.0 + Math.sin(k * 14) * .08, 0, -.1); set("armR", -1.0 + Math.cos(k * 15) * .08, 0, .1);
    set("head", .25 + Math.sin(k * .7) * .05, Math.sin(k * .5) * .2);
    lean = .1;
  } else if (mode === "think") {
    set("armR", -1.7, .3, .55); set("armL", -.2, 0, -.1);
    set("head", -.15, Math.sin(k * .8) * .35, .1);
  } else if (mode === "cheer") {
    const s = Math.sin(k * 9);
    set("armL", -2.7 + s * .2, 0, -.3); set("armR", -2.7 - s * .2, 0, .3);
    bob = Math.abs(s) * .12; set("head", -.25);
  } else if (mode === "sad") {
    set("armL", .05, 0, -.02); set("armR", .05, 0, .02); set("head", .55); lean = .18;
  } else if (mode === "wave") {
    set("armR", -2.6, 0, .4 + Math.sin(k * 8) * .35); set("head", -.1, .2);
  } else {   // idle: breathing and looking around
    set("armL", Math.sin(k) * .03, 0, -.04); set("armR", -Math.sin(k) * .03, 0, .04);
    set("head", Math.sin(k * .6) * .05, Math.sin(k * .37) * .4);
    bob = Math.sin(k * 1.6) * .006;
  }
  if (P.body) { P.body.holder.rotation.x = lean; P.body.holder.position.y = P.body.rest.y + bob; }
}
