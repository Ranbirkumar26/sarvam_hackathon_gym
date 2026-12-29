/* Where each joint is during a rep, for the "Show me how" figure. Lengths are in metres. `u` goes from 0, the start, to 1. */
const R = Math.PI / 180, clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const add = (a, b) => a.map((v, i) => v + b[i]), sub = (a, b) => a.map((v, i) => v - b[i]), times = (a, k) => a.map(v => v * k);
const size = a => Math.hypot(...a), dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const SHIN = .43, THIGH = .43, BACK = .5, ARM = .29, FORE = .26, WIDE = .19;

/* The middle joint of an arm from a to b, bending towards `pole`. */
function bend(a, b, pole) {
  const d = sub(b, a), long = clamp(size(d), .001, ARM + FORE - 1e-4), n = times(d, 1 / size(d));
  const x = (ARM * ARM - FORE * FORE + long * long) / (2 * long), h = Math.sqrt(Math.max(0, ARM * ARM - x * x));
  let p = sub(pole, times(n, dot(pole, n)));
  p = times(p, 1 / size(p));
  return add(a, add(times(n, x), times(p, h)));
}

/* `tilt` lifts the left end of the bar, for one arm behind the other. */
function body({ shoulder, hip, knees, feet, grip, pole, bar, head, tilt = 0 }) {
  const out = { bar, head, mid: shoulder, pelvis: hip, tilt: Math.atan2(tilt, grip) };
  [1, -1].forEach((side, i) => {
    const k = "LR"[i], s = add(shoulder, [0, 0, side * WIDE]), hand = add(bar, [0, side * tilt, side * grip]);
    Object.assign(out, { [`shoulder${k}`]: s, [`hip${k}`]: add(hip, [0, 0, side * .1]), [`knee${k}`]: knees[i], [`ankle${k}`]: feet[i],
      [`hand${k}`]: hand, [`elbow${k}`]: bend(s, hand, [pole[0], pole[1], pole[2] * side]) });
  });
  return out;
}

export function squat(u, { deep = 99, tip = 0, cave = 0 } = {}) {
  const shin = 33 * R * Math.min(1, u * deep / 99), thigh = (3 + (deep - 3) * u) * R;
  const knee = [SHIN * Math.sin(shin), .09 + SHIN * Math.cos(shin)], hip = [knee[0] - THIGH * Math.sin(thigh), knee[1] + THIGH * Math.cos(thigh), 0];
  const back = Math.asin(clamp((.05 - hip[0]) / BACK, -.9, .9)) + tip * R * u;
  const shoulder = [hip[0] + BACK * Math.sin(back), hip[1] + BACK * Math.cos(back), 0], bar = add(shoulder, [-.085 * Math.cos(back * .6), .05, 0]);
  return body({ shoulder, hip, bar, grip: .4, pole: [-.5, -1, .35], head: add(shoulder, [.03 + .1 * Math.sin(back), .27 - .05 * Math.sin(tip * R * u), 0]),
    knees: [1, -1].map(s => [...knee, s * (.15 + (.07 - cave) * u)]), feet: [1, -1].map(s => [0, .09, s * .17]) });
}

export function press(u, { lean = 0, tilt = 0 } = {}) {
  const shoulder = [-lean * u, 1.45 - lean * .25 * u, 0], bar = [.13 * (1 - u) + (.02 - lean * .7) * u, 1.47 + .5 * u - tilt * u, 0];
  return body({ shoulder, hip: [lean * .35 * u, .95, 0], bar, grip: .27, pole: [.5, -1, .3], head: add(shoulder, [-.02 - lean * .5 * u, .27, 0]), tilt: tilt * u,
    knees: [1, -1].map(s => [.01, .52, s * .15]), feet: [1, -1].map(s => [0, .09, s * .17]) });
}

export function bench(u, { tilt = 0 } = {}) {
  const shoulder = [0, .56, 0];
  return body({ shoulder, hip: [-.5, .54, 0], bar: [-.05, .7 + .38 * (1 - u) - tilt * (1 - u), 0], grip: .33, pole: [-.35, -1, 1.1], head: [.27, .6, 0], tilt: tilt * (1 - u),
    knees: [1, -1].map(s => [-.86, .52, s * .2]), feet: [1, -1].map(s => [-.8, .09, s * .24]) });
}

/* `swing` brings the elbow forward and `lean` rocks the body back, both in metres at the top. */
export function curl(u, { from = 8, to = 135, swing = 0, lean = 0 } = {}) {
  const shoulder = [-lean * u, 1.45 - lean * .2 * u, 0], a = Math.asin(clamp(swing * u / ARM)), elbow = [shoulder[0] + ARM * Math.sin(a), shoulder[1] - ARM * Math.cos(a)], b = a + (from + (to - from) * u) * R;
  return body({ shoulder, hip: [lean * .3 * u, .95, 0], bar: [elbow[0] + (FORE - .002) * Math.sin(b), elbow[1] - (FORE - .002) * Math.cos(b), 0], grip: WIDE, pole: [-1, -.6, 0], head: add(shoulder, [-lean * .4 * u, .27, 0]),
    knees: [1, -1].map(s => [.01, .52, s * .15]), feet: [1, -1].map(s => [0, .09, s * .17]) });
}

/* Each mistake the camera can see: what is wrong, how to fix it, the poses, and the side it shows from best. */
const half = most => u => u * most;
export const MISTAKES = {
  squat: {
    shallow: { name: "Not deep enough", wrong: "Hips stop above the knees.", right: "Hips reach knee height.", view: "side", good: u => squat(u), bad: u => squat(u, { deep: 66 }) },
    lean: { name: "Back tips forward", wrong: "The chest drops towards the floor.", right: "Chest up, back braced.", view: "side", good: u => squat(u), bad: u => squat(u, { tip: 30 }) },
    knees: { name: "Knees cave in", wrong: "The knees fall towards each other.", right: "Knees follow the toes.", view: "front", good: u => squat(u), bad: u => squat(u, { cave: .16 }) },
  },
  press: {
    lockout: { name: "Arms not straight", wrong: "The bar stops halfway up.", right: "Arms straight overhead.", view: "front", good: u => press(u), bad: u => press(half(.55)(u)) },
    arch: { name: "Leaning back", wrong: "The lower back bends to push the bar.", right: "Ribs down, body in one line.", view: "side", good: u => press(u), bad: u => press(u, { lean: .2 }) },
    uneven: { name: "One arm behind", wrong: "One hand gets there late.", right: "Both hands move together.", view: "front", good: u => press(u), bad: u => press(u, { tilt: .07 }) },
  },
  bench: {
    shallow: { name: "Not reaching the chest", wrong: "The bar turns around too early.", right: "The bar touches the chest.", view: "side", good: u => bench(u), bad: u => bench(half(.5)(u)) },
    lockout: { name: "Arms not straight", wrong: "The next rep starts with bent arms.", right: "Arms straight at the top.", view: "side", good: u => bench(u), bad: u => bench(.4 + u * .6) },
    uneven: { name: "One arm behind", wrong: "One side of the bar lags.", right: "Both sides rise together.", view: "front", good: u => bench(u), bad: u => bench(u, { tilt: .07 }) },
  },
  curl: {
    lockout: { name: "Arms stay bent", wrong: "The next rep starts before the arms are straight.", right: "Arms straight at the bottom, every rep.", view: "side", good: u => curl(u), bad: u => curl(u, { from: 62 }) },
    shallow: { name: "Stopping halfway", wrong: "The hands turn around at chest height.", right: "Curl until the hands are near the shoulders.", view: "side", good: u => curl(u), bad: u => curl(u, { to: 92 }) },
    elbow: { name: "Elbows swing forward", wrong: "The upper arms help lift the weight.", right: "Elbows stay by the ribs.", view: "side", good: u => curl(u), bad: u => curl(u, { swing: .22, to: 105 }) },
    arch: { name: "Rocking the body", wrong: "The back throws the weight up.", right: "Stand still. Only the forearms move.", view: "side", good: u => curl(u), bad: u => curl(u, { lean: .2 }) },
  },
};
/* A fault the coach called, as the mistake that shows it. */
export const shows = (lift, fault) => ({ partial: lift === "press" ? "lockout" : "shallow", hips: "lean", ...(lift === "press" ? { shallow: "lockout" } : {}) })[fault] || (MISTAKES[lift][fault] ? fault : null);
