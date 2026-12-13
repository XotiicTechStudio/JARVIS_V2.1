// The Agent World's people: small round robot-folk, toy-like (the XTECH robot stays in the
// warehouse and the Stock World). A wide head whose dark visor is the face: big low eyes drawn
// on the curved glass (blink, happy, thinking, sad, talking, asleep), a smooth bean body in glossy
// white, and the agent's own colour only on its boots, ear discs, waist band, chest light and
// antenna. One small accessory says its job: a headset (manager), round glasses (researcher,
// reviewer), a beanie (writer), a pencil behind the ear (planner). Poses blend smoothly.
import * as THREE from "three";

const SHELL = new THREE.MeshPhysicalMaterial({ color: 0xf6f4f0, roughness: .32, clearcoat: .7, clearcoatRoughness: .22 });
const GLASS = new THREE.MeshPhysicalMaterial({ color: 0x0d0f15, roughness: .12, metalness: .1, clearcoat: 1, clearcoatRoughness: .05 });
const NECK = new THREE.MeshStandardMaterial({ color: 0x3a3d47, roughness: .6 });
const DARK = new THREE.MeshStandardMaterial({ color: 0x2b2c33, roughness: .5 });
const cache = new Map();
function paint(col, dl = 0, glossy = true) {
  const key = col.getHexString() + dl + glossy;
  if (!cache.has(key)) cache.set(key, new THREE.MeshPhysicalMaterial({ color: col.clone().offsetHSL(0, -.08, dl), roughness: glossy ? .35 : .6, clearcoat: glossy ? .5 : 0 }));
  return cache.get(key);
}
const add = (geo, mat, x, y, z, parent) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); parent.add(m); return m; };

// the visor's shape, shared by the glass and the face printed on it (so the eyes follow the curve)
const HEAD_R = .46, V_PHI = 2.0, V_THETA = 1.0, V_THETA0 = 1.02;
const visorGeo = r => new THREE.SphereGeometry(r, 40, 20, Math.PI / 2 - V_PHI / 2, V_PHI, V_THETA0, V_THETA);

// --- the face ----------------------------------------------------------------------------------
const FW = 256, FH = 128;
function drawFace(ctx, mood, lx, ly) {
  ctx.clearRect(0, 0, FW, FH);
  const eye = "#a8f4ff", cx = [100 + lx * 10, 156 + lx * 10], cy = 66 - ly * 10;
  ctx.fillStyle = "rgba(255,130,160,.30)";
  for (const x of [70, 186]) { ctx.beginPath(); ctx.ellipse(x, 92, 15, 8, 0, 0, 7); ctx.fill(); }
  ctx.strokeStyle = ctx.fillStyle = eye; ctx.lineCap = "round"; ctx.lineWidth = 9;
  ctx.shadowColor = eye; ctx.shadowBlur = 10;
  for (const x of cx) {
    ctx.beginPath();
    if (mood === "blink" || mood === "sleep") { ctx.moveTo(x - 12, cy + 4); ctx.quadraticCurveTo(x, cy + (mood === "sleep" ? 11 : 6), x + 12, cy + 4); ctx.stroke(); }
    else if (mood === "happy") { ctx.moveTo(x - 13, cy + 6); ctx.quadraticCurveTo(x, cy - 14, x + 13, cy + 6); ctx.stroke(); }
    else {
      const h = mood === "sad" ? 13 : 19;
      ctx.ellipse(x, cy + (mood === "sad" ? 4 : 0), 12, h, 0, 0, 7); ctx.fill();
      ctx.save(); ctx.shadowBlur = 0; ctx.fillStyle = "#ffffff";
      ctx.beginPath(); ctx.arc(x + 4, cy - 7, 4.5, 0, 7); ctx.fill(); ctx.restore();
      if (mood === "sad") { ctx.save(); ctx.shadowBlur = 0; ctx.lineWidth = 5; ctx.beginPath(); ctx.moveTo(x - 13, cy - 16); ctx.lineTo(x + 11, cy - 22 + (x > 128 ? 0 : 6)); ctx.stroke(); ctx.restore(); }
    }
  }
  ctx.lineWidth = 6; ctx.beginPath();
  if (mood === "talk") { ctx.ellipse(128, 98, 7, 6, 0, 0, 7); ctx.stroke(); }
  else if (mood === "happy") { ctx.arc(128, 90, 11, .15 * Math.PI, .85 * Math.PI); ctx.stroke(); }
  else if (mood === "sad") { ctx.arc(128, 106, 9, 1.2 * Math.PI, 1.8 * Math.PI); ctx.stroke(); }
  else if (mood === "think") { ctx.moveTo(121, 99); ctx.lineTo(136, 96); ctx.stroke(); }
  else if (mood !== "sleep") { ctx.arc(128, 92, 7, .2 * Math.PI, .8 * Math.PI); ctx.stroke(); }
  ctx.shadowBlur = 0;
}

// --- building one ------------------------------------------------------------------------------
// `col` is the agent's colour, `role` its job; height is the whole figure (feet at y=0, faces +z).
export function makeBuddy(col, role = "", height = 2) {
  col = new THREE.Color(col);
  const trim = paint(col, -.04), boot = paint(col, -.14), glow = new THREE.MeshBasicMaterial({ color: col });
  const g = new THREE.Group(), body = new THREE.Group(); g.add(body);
  const s = height / 2; body.scale.setScalar(s);

  const hips = new THREE.Group(); hips.position.y = .42; body.add(hips);
  const bean = [[0, 0], [.2, 0], [.29, .06], [.33, .2], [.32, .34], [.27, .48], [.18, .58], [.07, .63], [0, .64]].map(([x, y]) => new THREE.Vector2(x, y));
  add(new THREE.LatheGeometry(new THREE.SplineCurve(bean).getPoints(24), 36), SHELL, 0, 0, 0, hips);
  const band = add(new THREE.TorusGeometry(.325, .028, 10, 40), trim, 0, .2, 0, hips); band.rotation.x = Math.PI / 2;
  const light = add(new THREE.CircleGeometry(.05, 20), glow, 0, .4, .286, hips); light.rotation.x = -.38;
  add(new THREE.CylinderGeometry(.09, .11, .1, 16), NECK, 0, .66, 0, hips);

  const head = new THREE.Group(); head.position.y = .7; hips.add(head);
  const skull = add(new THREE.SphereGeometry(HEAD_R, 40, 28), SHELL, 0, .36, 0, head); skull.scale.set(1.14, .94, 1);
  const visor = add(visorGeo(HEAD_R * 1.012), GLASS, 0, .36, 0, head); visor.scale.copy(skull.scale);
  const canvas = document.createElement("canvas"); canvas.width = FW; canvas.height = FH;
  const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  const face = add(visorGeo(HEAD_R * 1.02), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }), 0, .36, 0, head);
  face.scale.copy(skull.scale);
  for (const x of [-1, 1]) {
    const ear = add(new THREE.CylinderGeometry(.1, .1, .07, 28), trim, x * .52, .36, 0, head); ear.rotation.z = Math.PI / 2;
    const cap = add(new THREE.CylinderGeometry(.055, .055, .075, 20), SHELL, x * .53, .36, 0, head); cap.rotation.z = Math.PI / 2;
  }
  add(new THREE.CylinderGeometry(.014, .018, .2, 8), SHELL, 0, .88, 0, head);
  const bulb = add(new THREE.SphereGeometry(.052, 16, 12), glow.clone(), 0, .99, 0, head);

  const r = role.toLowerCase();
  if (r === "manager") {
    const bandH = add(new THREE.TorusGeometry(.5, .02, 8, 32, Math.PI), DARK, 0, .38, 0, head); bandH.rotation.y = Math.PI / 2;
    const boom = add(new THREE.TorusGeometry(.32, .013, 6, 20, 1.0), DARK, .48, .22, .05, head); boom.rotation.set(0, -Math.PI / 2, -1.25);
    add(new THREE.SphereGeometry(.032, 10, 8), DARK, .3, .1, .4, head);
  } else if (r === "researcher" || r === "reviewer") {
    const rim = r === "reviewer" ? DARK : paint(new THREE.Color(0xb98a52), 0);
    for (const x of [-1, 1]) add(new THREE.TorusGeometry(.085, .012, 8, 28), rim, x * .12, .33, .5, head);
    add(new THREE.BoxGeometry(.07, .014, .014), rim, 0, .345, .5, head);
  } else if (r === "writer") {
    const hat = add(new THREE.SphereGeometry(HEAD_R * 1.04, 32, 14, 0, Math.PI * 2, 0, 1.05), trim, 0, .38, -.03, head); hat.scale.set(1.14, .98, 1.02);
    const rib = add(new THREE.TorusGeometry(HEAD_R * 1.04 * Math.sin(1.05) * 1.13, .03, 8, 36), trim, 0, .38 + HEAD_R * Math.cos(1.05), -.03, head); rib.rotation.x = Math.PI / 2;
    add(new THREE.SphereGeometry(.075, 12, 10), boot, 0, .86, -.06, head);
  } else if (r === "planner") {
    const pen = add(new THREE.CylinderGeometry(.02, .02, .3, 8), new THREE.MeshStandardMaterial({ color: 0xf2c14e, roughness: .5 }), .5, .56, -.04, head); pen.rotation.z = 1.0;
    const tipM = add(new THREE.ConeGeometry(.02, .05, 8), DARK, .64, .64, -.04, head); tipM.rotation.z = -.57;
  }

  // arms and legs: smooth white parts, joints hidden inside rounded ends
  const limb = (x, y, upper, lower, endGeo, endMat, parent) => {
    const top = new THREE.Group(); top.position.set(x, y, 0); parent.add(top);
    add(new THREE.SphereGeometry(upper[0] * 1.15, 14, 10), SHELL, 0, 0, 0, top);
    add(new THREE.CapsuleGeometry(upper[0], upper[1], 4, 12), SHELL, 0, -upper[1] / 2 - upper[0] * .3, 0, top);
    const mid = new THREE.Group(); mid.position.y = -upper[1] - upper[0] * .6; top.add(mid);
    add(new THREE.CapsuleGeometry(lower[0], lower[1], 4, 12), SHELL, 0, -lower[1] / 2 - lower[0] * .3, 0, mid);
    const tip = add(endGeo, endMat, 0, -lower[1] - lower[0] * 1.1, 0, mid);
    return { top, mid, tip };
  };
  const arms = [-1, 1].map(x => limb(x * .3, .48, [.062, .1], [.066, .08], new THREE.SphereGeometry(.088, 16, 12), SHELL, hips));
  const legs = [-1, 1].map(x => {
    const L = limb(x * .13, .04, [.075, .06], [.08, .05], new THREE.SphereGeometry(.13, 18, 12, 0, Math.PI * 2, 0, Math.PI / 2), boot, hips);
    L.tip.scale.set(1, .85, 1.3); L.tip.position.z = .035; L.tip.position.y -= .04;
    add(new THREE.CylinderGeometry(.13, .13, .03, 18), boot, 0, -.005, 0, L.tip).scale.set(1, 1, 1);
    return L;
  });

  g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  const B = { body, hips, head, arms, legs, bulb, glow: col.clone(), pose: {}, last: null,
    face: { ctx: canvas.getContext("2d"), tex, key: "" }, blink: 1 + Math.random() * 3, seed: Math.random() * 10, scale: s };
  g.userData.buddy = B;
  setFace(B, "idle", 0, 0);
  return g;
}

function setFace(B, mood, lx, ly) {
  const key = `${mood}${Math.round(lx * 3)}${Math.round(ly * 3)}`;
  if (key === B.face.key) return;
  B.face.key = key; drawFace(B.face.ctx, mood, lx, ly); B.face.tex.needsUpdate = true;
}

// --- poses: joint angles per mode, blended towards every frame -----------------------------------
// arm "out" angles are outward for both arms (raised to the side = bigger).
const JOINTS = ["lift", "hipY", "lean", "turn", "headX", "headY", "headZ", "aLx", "aLo", "eL", "aRx", "aRo", "eR", "lLx", "kL", "lRx", "kR", "lie"];
function target(mode, t, B) {
  const p = Object.fromEntries(JOINTS.map(k => [k, 0]));
  p.aLo = p.aRo = .14; p.eL = p.eR = -.12;
  const ph = t + B.seed;
  if (mode === "walk") {
    const w = Math.sin(t * 8 + B.seed);
    p.lLx = w * .55; p.lRx = -w * .55; p.kL = Math.max(0, w) * .6; p.kR = Math.max(0, -w) * .6;
    p.aLx = -w * .6; p.aRx = w * .6; p.eL = p.eR = -.3;
    p.hipY = Math.abs(Math.cos(t * 8 + B.seed)) * .045; p.lean = .07; p.turn = w * .06; p.headZ = -w * .04;
  } else if (mode === "work" || mode === "type" || mode === "sittype") {
    p.aLx = p.aRx = -1.0; p.aLo = p.aRo = .05;
    p.eL = -.6 + Math.sin(t * 12 + B.seed) * .18; p.eR = -.6 + Math.sin(t * 12 + 2.1 + B.seed) * .18;
    p.headX = .3 + Math.sin(t * 2.2) * .03; p.headY = Math.sin(t * .8 + B.seed) * .14;
  } else if (mode === "think") {
    p.aRx = -1.1; p.aRo = -.25; p.eR = -1.95;                // hand to chin
    p.aLx = -.55; p.aLo = -.35; p.eL = -1.35;                // other arm folded under it
    p.headX = -.16; p.headZ = .17 + Math.sin(ph * .7) * .04; p.headY = Math.sin(ph * .45) * .12;
  } else if (mode === "cheer") {
    const j = Math.abs(Math.sin(t * 5.5 + B.seed));
    p.hipY = j * .3; p.kL = p.kR = (1 - j) * .5; p.lLx = p.lRx = -(1 - j) * .25;
    p.aLo = p.aRo = 2.55; p.eL = p.eR = -.2 + Math.sin(t * 11) * .2; p.headX = -.18;
  } else if (mode === "sad") {
    p.headX = .5; p.aLo = p.aRo = .04; p.eL = p.eR = 0; p.lean = .14; p.hipY = -.02;
  } else if (mode === "wave") {
    p.aRo = 2.5; p.aRx = -.2; p.eR = -.35 + Math.sin(t * 9) * .5; p.headZ = -.14; p.headY = .12; p.aLo = .2;
  } else if (mode === "sleep") {
    p.lie = 1; p.aLo = p.aRo = .3; p.headY = .3; p.hipY = Math.sin(t * 1.4) * .008;
  } else {                                                  // idle: breathe, look around, shift weight
    p.hipY = Math.sin(ph * 1.6) * .01; p.headY = Math.sin(ph * .37) * .4 * (Math.sin(ph * .11) > .2 ? 1 : .15);
    p.headX = Math.sin(ph * .23) * .07; p.headZ = Math.sin(ph * .19) * .05; p.lean = Math.sin(ph * .3) * .02;
    p.aLo = p.aRo = .14 + Math.sin(ph * 1.6) * .015;
  }
  if (mode === "sit" || mode === "sittype") { p.lLx = p.lRx = -1.5; p.kL = p.kR = 1.5; p.hipY = -.16; p.lean = 0; p.lift = B.seatLift || 0; }
  return p;
}

// Plays `mode` (idle, walk, work/type, think, cheer, sad, wave, sit, sittype, sleep); `talking`
// moves the mouth. `t` is the scene clock in seconds.
export function animateBuddy(g, t, mode = "idle", speed = 1, talking = false) {
  const B = g.userData.buddy;
  if (!B) return;
  const dt = B.last == null ? 1 : Math.min(.1, Math.max(0, t - B.last)); B.last = t;
  const want = target(mode, t * speed, B), k = 1 - Math.exp(-dt * 9), P = B.pose;
  for (const j of JOINTS) P[j] = P[j] == null ? want[j] : P[j] + (want[j] - P[j]) * k;
  B.hips.position.y = .42 + P.hipY; B.hips.rotation.set(P.lean, P.turn, 0);
  B.head.rotation.set(P.headX, P.headY, P.headZ);
  const [aL, aR] = B.arms, [lL, lR] = B.legs;
  aL.top.rotation.set(P.aLx, 0, -P.aLo); aL.mid.rotation.x = P.eL;
  aR.top.rotation.set(P.aRx, 0, P.aRo); aR.mid.rotation.x = P.eR;
  lL.top.rotation.x = P.lLx; lL.mid.rotation.x = P.kL; lR.top.rotation.x = P.lRx; lR.mid.rotation.x = P.kR;
  // in bed: on its back along the bed, head to the pillow (-z), centred on the spot
  B.body.rotation.x = -Math.PI / 2 * P.lie;
  B.body.position.set(0, P.lie * (.5 + .33 * B.scale) + P.lift, P.lie * .95 * B.scale);
  B.blink -= dt;
  const blinking = B.blink < 0; if (B.blink < -.13) B.blink = 2 + Math.random() * 4;
  const mood = mode === "sleep" ? "sleep" : mode === "cheer" || mode === "wave" ? "happy" : blinking ? "blink"
    : mode === "sad" ? "sad" : talking && Math.sin(t * 13) > 0 ? "talk" : mode === "think" ? "think" : "idle";
  const lx = mode === "think" ? .7 : mode === "work" || mode === "type" || mode === "sittype" ? 0 : Math.sin(t * .37 + B.seed) * .6;
  const ly = mode === "think" ? 1 : mode === "work" || mode === "type" || mode === "sittype" ? -.8 : 0;
  setFace(B, mood, lx, ly);
  B.bulb.material.color.copy(B.glow).multiplyScalar(mode === "work" || mode === "think" ? .7 + Math.sin(t * 6) * .3 : mode === "sleep" ? .3 : 1);
}
