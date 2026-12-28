/* "Show me how": the same rep done right and wrong, side by side, in 3D. Loaded only when someone opens it. */
import * as T from "./vendor/three/three.module.min.js";
import { MISTAKES } from "./poses.js";

const UP = new T.Vector3(0, 1, 0), v = a => new T.Vector3(...a), d = new T.Vector3();
const COLOUR = { good: 0x17794a, bad: 0xc22f25, skin: 0xc98d62, dark: 0x1f303c, steel: 0x9aa7af, blue: 0x1c4e9d, yellow: 0xf3b90c };
const paint = (color, more = {}) => new T.MeshStandardMaterial({ color, roughness: .6, ...more });
const ball = new T.SphereGeometry(1, 20, 14);

function limb(a, b) {
  return new T.CylinderGeometry(b, a, 1, 16).translate(0, .5, 0);
}
function between(mesh, a, b) {
  d.subVectors(b, a);
  const long = d.length() || 1e-4;
  mesh.position.copy(a); mesh.quaternion.setFromUnitVectors(UP, d.multiplyScalar(1 / long)); mesh.scale.y = long;
}

function figure(shirt, lift) {
  const g = new T.Group(), part = {}, skin = paint(COLOUR.skin), cloth = paint(shirt), dark = paint(COLOUR.dark), shoe = paint(0xf4f7f8);
  const put = (name, shape, material, size) => { const m = part[name] = new T.Mesh(shape, material); if (size) m.scale.set(...[size].flat().concat(size, size).slice(0, 3)); g.add(m); };
  for (const k of "LR") {
    put(`thigh${k}`, limb(.088, .058), dark); put(`shin${k}`, limb(.054, .038), skin); put(`knee${k}`, ball, dark, .06);
    put(`arm${k}`, limb(.056, .042), cloth); put(`fore${k}`, limb(.041, .029), skin); put(`shoulder${k}`, ball, cloth, .07); put(`elbow${k}`, ball, skin, .042);
    put(`hand${k}`, ball, skin, .042); put(`foot${k}`, new T.BoxGeometry(.25, .08, .1), shoe);
  }
  put("torso", limb(.105, .13), cloth); part.torso.scale.z = 1.4; put("pelvis", ball, dark, [.112, .1, .165]); put("neck", limb(.05, .046), skin);
  put("head", ball, skin, [.1, .125, .088]); put("hair", new T.SphereGeometry(1, 20, 12, 0, Math.PI * 2, 0, Math.PI * .47), dark, [.106, .128, .094]);
  const bar = new T.Group(), steel = paint(COLOUR.steel, { metalness: .6, roughness: .35 });
  bar.add(new T.Mesh(new T.CylinderGeometry(.014, .014, 1.9, 12).rotateX(Math.PI / 2), steel));
  for (const z of [1, -1]) [[.19, COLOUR.blue, .74], [.15, COLOUR.yellow, .8]].forEach(([r, c, at]) => {
    const plate = new T.Mesh(new T.CylinderGeometry(r, r, .045, 36).rotateX(Math.PI / 2), paint(c)); plate.position.z = z * at; bar.add(plate); });
  g.add(bar);
  const floor = new T.Mesh(new T.CylinderGeometry(.85, .85, .05, 48), paint(0xc6d0d6)); floor.position.y = -.025; g.add(floor);
  if (lift === "bench") {
    const top = new T.Mesh(new T.BoxGeometry(1.25, .09, .32), dark); top.position.set(-.1, .39, 0); g.add(top);
    for (const x of [-.55, .4]) { const leg = new T.Mesh(new T.BoxGeometry(.07, .35, .28), steel); leg.position.set(x, .17, 0); g.add(leg); }
  }
  g.pose = p => {
    const j = {};
    for (const k in p) if (Array.isArray(p[k])) j[k] = v(p[k]);
    between(part.torso, j.pelvis, j.mid.clone().lerp(j.head, .12)); part.pelvis.position.copy(j.pelvis);
    between(part.neck, j.mid, j.head); part.head.position.copy(j.head); part.hair.position.copy(j.head);
    part.head.rotation.z = part.hair.rotation.z = lift === "bench" ? -Math.PI / 2 : -Math.min(.6, .5 * Math.atan2(j.mid.x - j.pelvis.x, j.mid.y - j.pelvis.y));
    for (const k of "LR") {
      const [h, n, a, s, e, w] = ["hip", "knee", "ankle", "shoulder", "elbow", "hand"].map(x => j[x + k]);
      between(part[`thigh${k}`], h, n); between(part[`shin${k}`], n, a); between(part[`arm${k}`], s, e); between(part[`fore${k}`], e, w);
      part[`knee${k}`].position.copy(n); part[`shoulder${k}`].position.copy(s); part[`elbow${k}`].position.copy(e); part[`hand${k}`].position.copy(w);
      part[`foot${k}`].position.set(a.x + .06, .04, a.z);
    }
    bar.position.copy(j.bar); bar.rotation.x = -p.tilt;
  };
  return g;
}

const VIEWS = { side: .6, front: Math.PI / 2 - .1 };

export function stage(canvas) {
  const gl = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  gl.setPixelRatio(Math.min(2, devicePixelRatio));
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(12, 2, .1, 80);
  scene.add(new T.HemisphereLight(0xffffff, 0x8a98a1, 2.2));
  const sun = new T.DirectionalLight(0xffffff, 2.4); sun.position.set(-3, 6, 5); scene.add(sun);
  let held = null, two = [], lift = "", mistake = null, turn = 0, wanted = 0, playing = !matchMedia("(prefers-reduced-motion: reduce)").matches, at = playing ? 0 : 1.6, last = 0, seen = true, frame = 0, dragging = null;

  function show(nextLift, key) {
    if (nextLift !== lift) {
      lift = nextLift;
      two.forEach(g => { scene.remove(g); g.traverse(m => { if (m.geometry !== ball) m.geometry?.dispose(); m.material?.dispose(); }); });
      two = ["good", "bad"].map(k => { const g = figure(COLOUR[k], lift); scene.add(g); return g; });
    }
    mistake = MISTAKES[lift][key]; wanted = VIEWS[mistake.view]; draw();
  }
  /* Down in 1.3 s, a short stop, up in 1.1 s. A pressed bar goes up first. */
  const phase = t => { const x = t % 3.4, ease = k => (1 - Math.cos(Math.PI * Math.min(1, Math.max(0, k)))) / 2; return x < 1.5 ? ease(x / 1.3) : 1 - ease((x - 1.8) / 1.1); };
  function draw() {
    if (!mistake) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const ratio = gl.getPixelRatio();
    if (canvas.width !== Math.floor(w * ratio) || canvas.height !== Math.floor(h * ratio)) { gl.setSize(w, h, false); camera.aspect = w / h; }
    // Far enough back to fit both figures, however narrow the page is.
    const apart = 1.05, tall = Math.tan(6 * Math.PI / 180), far = Math.max((lift === "press" ? 1.22 : 1.08) / tall, 2.05 / (tall * camera.aspect));
    camera.position.set(0, 1 + far * .1, far); camera.lookAt(0, lift === "bench" ? .62 : lift === "press" ? 1.02 : .9, 0); camera.updateProjectionMatrix();
    turn += (wanted - turn) * (dragging ? 1 : .14);
    const u = held ?? phase(at);
    two[0].pose(mistake.good(u)); two[1].pose(mistake.bad(u));
    two.forEach((g, i) => { g.position.x = i ? apart : -apart; g.rotation.y = -turn; });
    gl.render(scene, camera);
  }
  function loop(now) {
    frame = 0;
    if (playing) at += Math.min(.05, (now - last) / 1000);
    last = now; draw();
    if (seen && !document.hidden && canvas.clientWidth && (playing || dragging || Math.abs(wanted - turn) > .002)) go();
  }
  const go = () => { if (!frame) { frame = requestAnimationFrame(loop); } };
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) { last = performance.now(); go(); } }).observe(canvas);
  document.addEventListener("visibilitychange", () => { last = performance.now(); go(); });
  new ResizeObserver(() => { draw(); go(); }).observe(canvas);
  canvas.addEventListener("pointerdown", e => { dragging = e.clientX; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", e => { if (dragging === null) return; wanted -= (e.clientX - dragging) / 130; dragging = e.clientX; go(); });
  for (const end of ["pointerup", "pointercancel"]) canvas.addEventListener(end, () => { dragging = null; });
  canvas.addEventListener("keydown", e => { const way = { ArrowLeft: 1, ArrowRight: -1 }[e.key]; if (way) { e.preventDefault(); wanted += way * .3; last = performance.now(); go(); } });
  return {
    show: (l, k) => { show(l, k); last = performance.now(); go(); }, view: k => { wanted = VIEWS[k]; last = performance.now(); go(); },
    hold: u => { held = u; playing = false; last = performance.now(); go(); },
    play: on => { playing = on; if (on) held = null; last = performance.now(); go(); }, playing: () => playing, stop: () => { cancelAnimationFrame(frame); frame = 0; playing = false; },
    still: t => { playing = false; at = t; turn = wanted; draw(); },
  };
}
