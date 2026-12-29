// Where the coach tells people to stand, and which clips go first when the store is full. Run by tests/test_place.py.
import assert from "node:assert/strict";
import { Guide, Steady, judge, lost } from "../web/place.js";
import { toDrop } from "../web/clips.js";

const WIDE = 16 / 9;
/* A standing person: their height and where their feet are, in picture heights, and their middle, in picture widths. */
const person = (H, foot, x = .5) => {
  const w = .11 * H / WIDE, j = (dx, up) => { const at = { x: x + dx * w, y: foot - up * H }; return { ...at, v: at.y > 1.02 || at.y < -.02 || at.x < 0 || at.x > 1 ? .2 : .95 }; };
  return [[1, .82], [.7, .52], [.7, .285], [.7, .04], [1.1, .63], [1.1, .48]].flatMap(([dx, up]) => [j(dx, up), j(-dx, up)]);
};
const key = (lift, H, foot, x) => judge(person(H, foot, x), lift, WIDE).key;
for (const [lift, H, foot, x, want] of [
  ["squat", .8, .95, .5, "good"], ["squat", .3, .7, .5, "closer"], ["squat", 1.4, 1.5, .5, "back"], ["squat", 1.1, 1.2, .5, "back"], ["squat", .75, .95, .1, "middle"],
  ["squat", .7, 1.15, .5, "down"], ["squat", .7, .5, .5, "up"], ["press", .6, .95, .5, "good"], ["press", .3, .8, .5, "closer"], ["press", .7, .7, .5, "up"],
  ["curl", .8, .95, .5, "good"], ["curl", .3, .8, .5, "closer"], ["bench", .3, .6, .5, "closer"]]) assert.equal(key(lift, H, foot, x), want, `${lift} ${H} ${foot} ${x}`);
assert.equal(judge(null, "squat", WIDE).key, "none");
assert.equal(judge(null, "squat", WIDE, "", 20).key, "dark");

assert.equal(lost(judge(null, "squat", WIDE), 1.1).key, "back");
assert.equal(lost(judge(null, "squat", WIDE), .3).key, "closer");
assert.equal(lost(judge(null, "squat", WIDE), 0).key, "none");

/* Runs a scene: [seconds, the person's height] pairs, and returns what was said. */
const scene = (parts, how = {}) => {
  const guide = new Guide(), said = [];
  let t = 0;
  for (const [long, H] of parts) for (const end = t + long; t < end; t += .05) { const s = guide.next(judge(H && person(H, H > 1 ? H + .1 : .95), "squat", WIDE, guide.now.key), t, how); if (s) said.push(s); }
  return said;
};
assert.deepEqual(scene([[10, .8]]), ["good"], "said once");
assert.deepEqual(scene([[3, .3], [3, .42], [5, .8]]), ["closer", "more", "good"]);
assert.equal(scene([[90, .3]]).length, 4, "it gives up instead of nagging");
assert.deepEqual(scene([[.6, .3], [.3, .8], [.6, .3], [.3, .8]]), [], "a wobble is nothing");
assert.deepEqual(scene([[10, .3]], { free: false }), [], "it waits its turn");
assert.deepEqual(scene([[5, .8], [6, 1.4], [3, .8]], { inSet: true }), ["back", "good"], "in a set, only lost joints matter");
assert.deepEqual(scene([[9, .4]], { inSet: true }), [], "small but readable isn't worth stopping a set for");

/* A still joint is held still, a moving one is followed, and one wild frame is ignored. */
const wobble = new Steady(), base = person(.8, .95);
let least = 1, most = 0, now;
for (let i = 0; i < 90; i++) { now = wobble.next(base.map(j => ({ ...j, y: j.y + (i % 2 ? .004 : -.004) })), i / 30); if (i > 30) { least = Math.min(least, now[0].y); most = Math.max(most, now[0].y); } }
assert(most - least < .004, `still ${most - least}`);
now = wobble.next(base.map((j, i) => i ? j : { ...j, x: .95 }), 3); assert(Math.abs(now[0].x - base[0].x) < .01, "the jump is ignored");
const quick = new Steady();
for (let i = 0; i <= 24; i++) now = quick.next(base.map(j => ({ ...j, y: j.y + .3 * i / 24 })), i / 30);
assert(base[0].y + .3 - now[0].y < .03, `lag ${base[0].y + .3 - now[0].y}`);

const clip = (id, at, kind, note = "") => ({ id, at, kind, note });
assert.deepEqual(toDrop([clip("a", 1, "asked"), clip("b", 2, "fault"), clip("c", 3, "fault", "knee"), clip("d", 4, "fault")], 2).map(c => c.id), ["b", "d"]);
assert.deepEqual(toDrop([clip("a", 1, "fault")], 2), []);
