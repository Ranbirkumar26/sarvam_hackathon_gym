import assert from "node:assert/strict";
import { TIERS, next, ranks, rate, reps, risen, score, single, tier } from "./web/ranks.js";
import { badges, rested, strong, trained } from "./web/badges.js";
const man = { kg: 75, with: "men" }, now = new Date(2026, 11, 30, 12).getTime(), DAY = 86400000;
const set = (lift, weight, marks, more = {}) => ({ lift, weight, marks, done: marks.length, bad: 0, target: 8, rpe: 8, source: "camera 1", at: now, ...more });
const eight = "gggggggg";

assert.equal(Math.round(single(80, 8) * 10) / 10, 101.3); assert.equal(single(100, 1), 100);
const bench = rate(set("bench", 80, eight), man);                        // the worked example: 75 kg, 80 kg for 8
assert.ok(bench >= 520 && bench <= 560, bench); assert.equal(tier(bench).name, "Platinum");
for (const [points, name] of [[1, "Wood"], [199, "Wood"], [200, "Bronze"], [399, "Silver"], [899, "Titan"], [900, "Olympian"], [1000, "Olympian"]]) assert.equal(tier(points).name, name);
assert.equal(tier(0), null);
for (const w of ["men", "women"]) for (const l of ["squat", "press", "bench", "curl"]) { let old = 0; for (let kg = 5; kg < 400; kg += 5) { const s = score(l, kg, { kg: 70, with: w }); assert.ok(s >= old && s >= 1 && s <= 1000); old = s; } assert.equal(old, 1000); }

assert.equal(reps(set("bench", 60, "ggbbg")), 3);                        // faults don't score
assert.equal(reps(set("bench", 60, "ggggg", { felt: 8 })), 7); assert.equal(reps(set("bench", 60, "ggggg", { felt: 1 })), 9); assert.equal(reps(set("bench", 60, "ggbgg", { felt: 5 })), 4);
assert.equal(reps(set("bench", 20, "g".repeat(45))), 30);
assert.equal(rate(set("bench", 200, eight, { source: "said 1" }), man), 0);      // only told, not seen
assert.equal(tier(rate(set("squat", 0, "g".repeat(50)), man)).name, "Wood"); assert.equal(rate(set("press", 0, eight), man), 0);
assert.deepEqual(ranks([set("bench", 80, eight)], { kg: 0, with: "men" }).lifts, {});

const one = ranks([set("bench", 80, eight)], man), two = ranks([set("bench", 80, eight), set("squat", 60, "ggggg")], man);
assert.ok(two.score > one.score && two.tier.n >= 1);                     // another lift never lowers it
/* What `next` promises has to be true, for every weight. */
for (const l of ["squat", "press", "bench", "curl"]) for (let kg = 20; kg <= 200; kg += 2.5) for (const n of [1, 3, 5, 8, 12]) {
  const r = ranks([set(l, kg, "g".repeat(n))], man).lifts[l], t = next(l, r, man), up = TIERS[r.tier.n];
  let m = /^(\d+) more clean reps? at/.exec(t);
  if (m) assert.equal(tier(rate(set(l, kg, "g".repeat(n + +m[1])), man)).n, up.n, `${l} ${kg}x${n}: ${t}`);
  else if ((m = /about ([\d.]+) kg for (\d+)/.exec(t))) assert.ok(tier(rate(set(l, +m[1], "g".repeat(+m[2])), man)).n >= up.n, `${l} ${kg}x${n}: ${t}`);
  else assert.match(t, /top/);
}
assert.equal(risen([], [set("bench", 80, eight)], man)[0].tier.name, "Platinum"); assert.equal(risen([set("bench", 80, eight)], [set("bench", 80, eight), set("bench", 60, eight)], man).length, 0);

const past = [set("squat", 60, eight, { at: now - 10 * DAY }), set("bench", 75, "g".repeat(10))], got = id => badges(past, 3, now, man).find(b => b.id === id);
assert.ok(got("own").earned && got("ten").earned && got("load").earned && got("load").level === 1); assert.match(got("load").how, /1,230 of 5,000/);
assert.ok(!badges(past, 3, now).find(b => b.id === "own").earned);
assert.equal(trained(past, now).thighs, 0); assert.equal(trained(past, now, true).thighs, 1); assert.equal(rested(past, now).thighs, 10); assert.equal(rested(past, now).chest, 0);
const by = strong(ranks(past, man).lifts); assert.equal(by.chest, by.triceps); assert.equal(by.thighs, by.hamstrings);

globalThis.localStorage = { d: {}, getItem(k) { return this.d[k] ?? null; }, setItem(k, v) { this.d[k] = v; } };
const { remember, sets } = await import("./web/history.js");
remember(set("squat", 150, eight, { source: "best" })); for (let i = 0; i < 230; i++) remember(set("squat", 50, eight, { source: `c${i}` }));
assert.equal(sets().length, 200); assert.equal(sets()[0].source, "best"); assert.equal(sets().at(-1).source, "c229");
