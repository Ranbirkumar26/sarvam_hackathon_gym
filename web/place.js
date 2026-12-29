/* Where to stand. Works out from the joints whether the camera sees the lifter well, and when the coach should say something about it. */
const [LS, RS, LH, RH, LK, RK, LA, RA, LE, RE, LW, RW] = Array(12).keys();
/* Shares of a standing person's height, measured on people. The numbers from the tracker are in picture heights. */
const LEG_AND_BACK = .79, BACK = .30, UPPER_ARM = .186, ARM = .33, REACH = .43;
/* In our test the tracker lost people entirely once they took up about a seventh of the longer side of the picture. At a fifth it was still fine. */
const SMALL = .27, SMALL_TALL = .35, KEEP = .9;

const seen = (j, least = .55) => j.v >= least && j.x > .005 && j.x < .995 && j.y > .005 && j.y < .985;

/* What to tell them: { key, size, hard }. Keys: good, none, dark, back, closer, middle, up, down. `hard` means reps would be missed.
   `was` is the last answer, so a person standing on the edge of "good" doesn't hear it change back and forth. */
export function judge(p, lift, aspect, was = "", light = 255) {
  const core = p ? Math.max(...(lift === "squat" ? [LS, RS, LH, RH] : [LS, RS, LE, RE]).map(i => p[i].v)) : 0;
  if (core < .4) return { key: light < 38 ? "dark" : "none", size: 0, hard: true };
  const far = (a, b) => Math.hypot((p[a].x - p[b].x) * aspect, p[a].y - p[b].y), most = (a, b, c, d) => Math.max(far(a, b), far(c, d));
  const any = (...js) => js.some(j => seen(p[j])), both = (...js) => js.every(j => seen(p[j]));
  const top = Math.min(p[LS].y, p[RS].y), back = most(LS, LH, RS, RH), upper = most(LS, LE, RS, RE);
  const legs = most(LH, LK, RH, RK), shins = any(LA, RA) ? most(LK, LA, RK, RA) : legs;
  const upright = lift !== "bench", hips = any(LH, RH);
  const size = lift === "squat" ? Math.max((back + legs + shins) / LEG_AND_BACK, back / BACK) : upright && hips ? back / BACK : upper / UPPER_ARM;
  const sides = [LS, RS, LE, RE].map(i => p[i].x), middle = (Math.min(...sides) + Math.max(...sides)) / 2;
  const say = (key, hard = false) => ({ key, size, hard });

  let above = false, below = false, hard = false;
  if (lift === "squat") {
    const knees = any(LK, RK);
    above = top < .02; below = !knees || !any(LA, RA); hard = !knees || !any(LS, RS);
  } else {
    above = lift === "curl" ? top < .02 : top - REACH * size < -.02;
    below = lift === "curl" && top + ARM * 1.1 * size > 1;
    hard = !(both(LS, LE) || both(RS, RE)) || lift === "curl" && !any(LW, RW);
  }
  if (above || below) {
    // Room at the other end means the camera points the wrong way. No room means they are too close.
    const room = above ? !below && (lift === "squat" ? Math.max(p[LA].y, p[RA].y) < .8 : top + .55 * size < .85) : top - .2 * size > .12;
    return say(room && upright ? above ? "up" : "down" : "back", hard);
  }
  if (sides.some(x => x < .01) && sides.some(x => x > .99)) return say("back", true);
  if (sides.some(x => x < .01 || x > .99)) return say("middle", true);
  const least = Math.max(SMALL_TALL, SMALL * aspect) * (was === "closer" ? 1 : KEEP);
  if (size < least) return say("closer", size < least * .75);
  if (upright && (middle < .2 || middle > .8)) return say("middle");
  return say(hard ? "back" : "good", hard);
}

/* Someone the tracker has just lost is most likely too close or too far, going by how big they were last. */
export const lost = (answer, size) => answer.key !== "none" || !size ? answer : { ...answer, key: size > .9 ? "back" : size < .5 ? "closer" : "none" };

const HOLD = { good: .8, none: 3, dark: 3 };      // seconds it has to stay true first. Anything else: 1.2
const AGAIN = [3.5, 5, 9], MOST = 4;               // seconds before saying it again, and how many times

/* Turns a stream of answers into the few things worth saying. */
export class Guide {
  constructor() { this.now = { key: "", size: 0, hard: false }; this.was = ""; this.since = 0; this.said = null; this.times = 0; this.at = -99; this.size = 0; this.helped = false; }

  /* `free`: the coach may speak now. `inSet`: only what would lose reps is worth interrupting for. Returns a line's key, or "". */
  next(answer, t, { free = true, inSet = false } = {}) {
    if (answer.key !== this.was) { this.was = answer.key; this.since = t; }
    if (t - this.since < (inSet && answer.key !== "good" ? 2.5 : HOLD[answer.key] ?? 1.2)) return "";
    this.now = answer;
    if (!free) return "";
    if (answer.key === "good") {
      if (this.said === "good" || inSet && !this.helped) return "";
      this.said = "good"; this.times = 0; this.at = t; this.helped = false;
      return "good";
    }
    if (inSet && !answer.hard) return "";
    const same = answer.key === this.said;
    if (same && (this.times >= MOST || t - this.at < AGAIN[Math.min(this.times, AGAIN.length) - 1])) return "";
    if (!same && t - this.at < 2) return "";
    // Moving the right way, but not there yet.
    const moved = this.size && answer.size / this.size, nearly = same && (answer.key === "closer" ? moved > 1.08 : answer.key === "back" && moved && moved < .92);
    this.times = same ? this.times + 1 : 1; this.said = answer.key; this.at = t; this.size = answer.size; this.helped = true;
    return nearly ? "more" : answer.key;
  }
}

/* How bright the picture is, 0 to 255. */
const eye = globalThis.document?.createElement("canvas");
export function brightness(video) {
  eye.width = 32; eye.height = 18;
  const pen = eye.getContext("2d", { willReadFrequently: true });
  pen.drawImage(video, 0, 0, 32, 18);
  const d = pen.getImageData(0, 0, 32, 18).data;
  let sum = 0;
  for (let i = 0; i < d.length; i += 4) sum += .3 * d[i] + .59 * d[i + 1] + .11 * d[i + 2];
  return sum / (d.length / 4);
}

/* Steadies the drawing: still joints stay still, fast ones aren't held back (a One Euro filter). Joints that jump are ignored for a moment. */
export class Steady {
  constructor() { this.last = null; }
  next(p, t) {
    if (!p) { this.last = null; return p; }
    const old = this.last, dt = old ? t - old.t : 0;
    if (!old || dt <= 0 || dt > .5) { this.last = { t, p: p.map(j => ({ ...j, dx: 0, dy: 0, odd: 0 })) }; return p; }
    const mix = cut => 1 / (1 + 1 / (2 * Math.PI * cut * dt));
    const back = Math.max(.05, Math.hypot(p[LS].x - p[LH].x, p[LS].y - p[LH].y), Math.hypot(p[RS].x - p[RH].x, p[RS].y - p[RH].y));
    this.last = { t, p: p.map((j, i) => {
      const o = old.p[i];
      if (o.odd < 3 && o.v > .5 && Math.hypot(j.x - o.x, j.y - o.y) > back * Math.max(.5, 6 * dt)) return { ...o, v: Math.min(o.v, j.v), odd: o.odd + 1 };
      const slow = mix(1), dx = o.dx + slow * ((j.x - o.x) / dt - o.dx), dy = o.dy + slow * ((j.y - o.y) / dt - o.dy), a = mix(1.6 + 14 * Math.hypot(dx, dy));
      return { x: o.x + a * (j.x - o.x), y: o.y + a * (j.y - o.y), v: j.v, dx, dy, odd: 0 };
    }) };
    return this.last.p;
  }
}
