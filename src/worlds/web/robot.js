// The XTECH robot: the user's model, rigged and animated in Blender (packaging/blender/rig_xtech.py)
// and loaded from models/xtech-rigged.glb. One skeleton (hips, spine, chest, neck, head, arms,
// hands, legs, feet) and nine baked animations: Idle, Walk, Type, Sit, SitType, Think, Cheer,
// Sad, Wave. Each robot gets its own copy of the skeleton and an AnimationMixer, and changing
// mode cross-fades between animations.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { clone } from "three/addons/utils/SkeletonUtils.js";

const URL = "/static/models/xtech-rigged.glb";
const MODEL_H = 1.962;          // the model's height in its own units
export const HIP = 0.5;         // hip joint height as a share of the robot's height
export const SEAT = 0.455;      // seated: seat height under the hips, as a share of height
const MODES = { idle: "Idle", walk: "Walk", work: "Type", type: "Type", think: "Think", cheer: "Cheer",
  sad: "Sad", wave: "Wave", sit: "Sit", sittype: "SitType", sleep: "Sleep" };
export const LIE = 0.42;        // lying on its back: how far the origin sits below the bed top, as a share of height
let base = null, loading = null;
const clips = {};

export function loadRobot() {
  return loading ||= new GLTFLoader().loadAsync(URL).then(g => {
    g.animations.forEach(a => { clips[a.name] = a; });
    g.scene.traverse(o => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.frustumCulled = false;          // skinned: the bind-pose box doesn't follow the animation
      o.raycast = () => {};             // picking uses the cheap hit box instead
      if (o.material) { o.material.envMapIntensity = 1.25; o.material.side = THREE.FrontSide; }
    });
    base = g.scene;
    return base;
  });
}
export const robotReady = () => !!base;
// give the robot's metal something to reflect in a scene that has no environment map of its own
export function setRobotEnv(tex, intensity = 1) {
  base?.traverse(o => { if (o.isMesh && o.material) { o.material.envMap = tex; o.material.envMapIntensity = intensity; o.material.needsUpdate = true; } });
}
export const isSitting = mode => mode === "sit" || mode === "sittype";

const hitMat = new THREE.MeshBasicMaterial({ visible: false });
const hitGeo = new THREE.BoxGeometry(.5, 1, .35);

// A robot `height` units tall, feet at y=0, facing +z. `accent` colours a ring on the ground.
export function makeRobot(height = 2, accent) {
  const g = new THREE.Group();
  const m = clone(base);
  m.scale.setScalar(height / MODEL_H);
  g.add(m);
  const hit = new THREE.Mesh(hitGeo, hitMat);
  hit.scale.set(height, height, height); hit.position.y = height / 2;
  g.add(hit);
  if (accent != null) {
    const ring = new THREE.Mesh(new THREE.RingGeometry(.2, .26, 40),
      new THREE.MeshBasicMaterial({ color: accent, transparent: true, opacity: .85, side: THREE.DoubleSide, depthWrite: false }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = .02; ring.scale.setScalar(height);
    g.add(ring); g.userData.ring = ring;
  }
  g.userData.robot = { mixer: new THREE.AnimationMixer(m), actions: {}, cur: "", act: null, last: null, height };
  return g;
}

// Play `mode` (idle, walk, work/type, think, cheer, sad, wave, sit, sittype, sleep) at `speed`.
// `t` is the scene clock in seconds; each robot keeps its own last time.
export function animateRobot(g, t, mode = "idle", speed = 1) {
  const R = g.userData.robot;
  if (!R) return;
  const dt = R.last == null ? 0 : Math.min(.1, Math.max(0, t - R.last));
  R.last = t;
  const name = MODES[mode] || "Idle";
  if (name !== R.cur && clips[name]) {
    const next = R.actions[name] ||= R.mixer.clipAction(clips[name]);
    next.reset().play();
    if (!R.act) next.time = Math.random() * clips[name].duration;   // crowds don't move in step
    else next.crossFadeFrom(R.act, .35, false);
    R.act = next; R.cur = name;
  }
  if (R.act) R.act.timeScale = speed;
  R.mixer.update(dt);
}
