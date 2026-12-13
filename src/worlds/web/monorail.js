// The planet's monorail: a concrete box-beam guideway on T-pillars and a four-car train that
// straddles it. Cars are built along +z (their front), so lookAt() points them down the track.
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const L = 5.6, Wd = 2.5, H = 2.3;              // a car's length, width, body height
export const RIDE = 1.95;                      // car centre above the track line
const BEAM_W = .95, BEAM_H = 1.2;

const mat = {
  body: new THREE.MeshPhysicalMaterial({ color: 0xf3f4f7, roughness: .28, clearcoat: .8, clearcoatRoughness: .15 }),
  glass: new THREE.MeshPhysicalMaterial({ color: 0x141a24, roughness: .08, metalness: .2, clearcoat: 1 }),
  band: new THREE.MeshPhysicalMaterial({ color: 0x1a2230, roughness: .06, metalness: .1, clearcoat: 1, transparent: true, opacity: .72 }),
  inside: new THREE.MeshBasicMaterial({ color: 0xffe2b5 }),
  stripe: new THREE.MeshStandardMaterial({ color: 0xe0294a, roughness: .4 }),
  skirt: new THREE.MeshStandardMaterial({ color: 0x6a6e79, roughness: .55, metalness: .3 }),
  seam: new THREE.MeshStandardMaterial({ color: 0xb8bcc6, roughness: .5 }),
  head: new THREE.MeshBasicMaterial({ color: 0xfff6dc }), tail: new THREE.MeshBasicMaterial({ color: 0xff2a3a }),
  beam: new THREE.MeshStandardMaterial({ color: 0xb9b6bf, roughness: .85 }),
  pier: new THREE.MeshStandardMaterial({ color: 0xa7a4ad, roughness: .9 }),
  rail: new THREE.MeshStandardMaterial({ color: 0x6d717c, roughness: .35, metalness: .7 }),
};
const add = (geo, m, x, y, z, p) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); p.add(o); return o; };

function car(kind) {   // kind: "front" | "mid" | "back"
  const g = new THREE.Group();
  add(new RoundedBoxGeometry(Wd, H, L, 4, .5), mat.body, 0, 0, 0, g);
  // a rounded nose on the lead and tail cars, with a dark wrap-around windscreen
  for (const end of kind === "front" ? [1] : kind === "back" ? [-1] : []) {
    const nose = add(new THREE.SphereGeometry(1, 32, 20, 0, Math.PI * 2, 0, Math.PI / 2), mat.body, 0, -.1, end * (L / 2 - .2), g);
    nose.rotation.x = end * Math.PI / 2; nose.scale.set(Wd / 2 - .02, 1.5, H / 2 - .02);
    // the cab window: the upper front of the nose (after the turn, "up" is the dome's -z side for
    // the front nose and +z for the back one)
    const up = end > 0 ? -Math.PI / 2 : Math.PI / 2;
    const screen = add(new THREE.SphereGeometry(1.012, 40, 16, up - 1.05, 2.1, .28, .78), mat.glass, 0, -.1, end * (L / 2 - .2), g);
    screen.rotation.x = end * Math.PI / 2; screen.scale.copy(nose.scale);
    for (const x of [-.72, .72]) {
      const lamp = add(new THREE.CircleGeometry(.13, 16), end > 0 ? mat.head : mat.tail, x, -.62, end * (L / 2 + 1.1), g);
      lamp.rotation.y = end > 0 ? 0 : Math.PI;
    }
  }
  // the window band with lit seats behind it, a stripe, door outlines, roof pods
  for (const s of [-1, 1]) {
    add(new THREE.BoxGeometry(.04, .78, L - 1), mat.band, s * (Wd / 2 + .005), .32, 0, g);
    add(new THREE.BoxGeometry(.02, .5, L - 1.3), mat.inside, s * (Wd / 2 - .06), .28, 0, g);
    add(new THREE.BoxGeometry(.03, .12, L - .2), mat.stripe, s * (Wd / 2 + .01), -.32, 0, g);
    for (const z of [-L / 4, L / 4]) {
      for (const dz of [-.55, .55]) add(new THREE.BoxGeometry(.03, 1.55, .04), mat.seam, s * (Wd / 2 + .012), -.05, z + dz, g);
      add(new THREE.BoxGeometry(.03, .04, 1.14), mat.seam, s * (Wd / 2 + .012), .72, z, g);
    }
    // skirts that hang down either side of the beam (the bogies are hidden inside)
    add(new RoundedBoxGeometry(.26, .7, L - .8, 2, .1), mat.skirt, s * (BEAM_W / 2 + .17), -H / 2 - .2, 0, g);
  }
  add(new RoundedBoxGeometry(1.4, .28, 1.6, 2, .12), mat.seam, 0, H / 2 + .1, -L / 5, g);
  add(new RoundedBoxGeometry(1.4, .28, 1.0, 2, .12), mat.seam, 0, H / 2 + .1, L / 4, g);
  if (kind !== "front") add(new THREE.BoxGeometry(1.7, 1.9, .5), mat.skirt, 0, -.05, L / 2 + .2, g);   // gangway to the car ahead
  return g;
}

export function buildMonorail(scene, path, pierCount = 16) {
  // guideway: a rectangular beam swept along the loop, steel running strips on top
  const shape = new THREE.Shape();
  shape.moveTo(-BEAM_H / 2, -BEAM_W / 2); shape.lineTo(BEAM_H / 2, -BEAM_W / 2); shape.lineTo(BEAM_H / 2, BEAM_W / 2); shape.lineTo(-BEAM_H / 2, BEAM_W / 2); shape.closePath();
  const beam = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { steps: 320, bevelEnabled: false, extrudePath: path }), mat.beam);
  beam.position.y = -BEAM_H / 2; scene.add(beam);
  const strip = new THREE.Mesh(new THREE.TubeGeometry(path, 320, .07, 6, true), mat.rail); strip.position.y = .03; scene.add(strip);
  // T-pillars
  for (let i = 0; i < pierCount; i++) {
    const u = (i + .5) / pierCount, p = path.getPointAt(u), tg = path.getTangentAt(u);   // half a step: none on the avenues
    const g = new THREE.Group(); g.position.set(p.x, 0, p.z); g.rotation.y = Math.atan2(tg.x, tg.z); scene.add(g);
    add(new THREE.BoxGeometry(2.2, .4, 2.2), mat.pier, 0, .2, 0, g);
    add(new THREE.CylinderGeometry(.48, .6, p.y - 1.9, 16), mat.pier, 0, (p.y - 1.9) / 2, 0, g);
    add(new RoundedBoxGeometry(2.4, .7, 1.3, 2, .15), mat.pier, 0, p.y - BEAM_H - .35, 0, g);
  }
  // the train
  const cars = ["back", "mid", "mid", "front"].map((k, i) => { const c = car(k); scene.add(c); return { car: c, off: i * (L + .7) / path.getLength() }; });
  return cars;
}
