/* Muscles trained and badges earned, counted from the sets in this browser. Nothing here rewards training every day. */
import { dayOf, daysIn, monday, records, streak } from "./progress.js";
import { clean, seen } from "./ranks.js";

/* 1 for the muscles a lift is for, half for the ones that help. */
export const WORKS = {
  squat: { thighs: 1, glutes: 1, hamstrings: .5, core: .5 },
  press: { shoulders: 1, triceps: .5, core: .5 },
  bench: { chest: 1, triceps: .5, shoulders: .5 },
};
export const MUSCLES = { chest: "Chest", shoulders: "Shoulders", triceps: "Triceps", core: "Core", thighs: "Thighs", glutes: "Glutes", hamstrings: "Hamstrings" };
const GROUPS = { squat: "Legs", press: "Shoulders", bench: "Chest" }, STEPS = [25, 100, 300];

export function trained(all, now = Date.now(), ever = false) {
  const sum = Object.fromEntries(Object.keys(MUSCLES).map(m => [m, 0]));
  for (const s of all) if (ever || monday(s.at) === monday(now)) for (const [m, k] of Object.entries(WORKS[s.lift])) sum[m] += k;
  return sum;
}

/* Whole days since each muscle was last worked, as a main muscle or a helper. */
export function rested(all, now = Date.now()) {
  const out = {};
  for (const s of all) for (const m of Object.keys(WORKS[s.lift])) out[m] = Math.min(out[m] ?? Infinity, Math.max(0, Math.round((dayOf(now) - dayOf(s.at)) / 86400000)));
  return out;
}
/* The rank of each muscle is the best rank of the lifts that work it. Lifts that it only helps in count when there is nothing else. */
export function strong(lifts) {
  const out = {};
  for (const m of Object.keys(MUSCLES)) {
    const mine = Object.keys(WORKS).filter(l => lifts[l] && WORKS[l][m]), main = mine.filter(l => WORKS[l][m] === 1);
    const best = (main.length ? main : mine).map(l => lifts[l]).sort((a, b) => b.score - a.score)[0];
    if (best) out[m] = best.tier;
  }
  return out;
}

/* Only reps that the camera judged count. A set someone only told the coach about can't earn a badge for form or weight. */
const LOADS = [1000, 5000, 25000], tonnes = kg => `${kg / 1000}t`;
export function badges(all, goal = 3, now = Date.now(), me = null) {
  const out = Object.entries(GROUPS).map(([lift, name]) => {
    const have = all.filter(s => s.lift === lift).reduce((n, s) => n + clean(s), 0), got = STEPS.filter(n => have >= n).at(-1) || 0, next = STEPS.find(n => have < n);
    return { id: lift, name, face: got || STEPS[0], earned: got > 0, level: STEPS.indexOf(got) + 1, how: next ? `${have} of ${next} clean reps` : `${have} clean reps. That's the top one.`, lift };
  });
  const moved = Math.round(all.reduce((n, s) => n + clean(s) * (s.weight || 0), 0)), load = LOADS.filter(n => moved >= n).at(-1) || 0, more = LOADS.find(n => moved < n);
  out.push({ id: "load", name: "Heavy mover", face: tonnes(load || LOADS[0]), earned: load > 0, level: LOADS.indexOf(load) + 1, how: `${moved.toLocaleString("en-IN")} ${more ? `of ${more.toLocaleString("en-IN")} ` : ""}kg lifted in clean reps` });
  const weeks = new Map();
  for (const s of all) { const w = monday(s.at); weeks.set(w, [...weeks.get(w) || [], s]); }
  const has = test => all.some(test), one = (id, name, face, earned, how) => out.push({ id, name, face, earned, how, level: 0 });
  one("ten", "Loaded ten", "10", has(s => s.weight > 0 && clean(s) >= 10), "Ten clean reps with weight in one set");
  one("own", "Own weight", "1×", !!me?.kg && has(s => s.weight >= me.kg && clean(s) >= 1), me?.kg ? `A clean rep with ${me.kg} kg, what you weigh` : "A clean rep with what you weigh");
  one("five", "Clean five", "5", has(s => seen(s) && /g{5}/.test(s.marks || "")), "Five clean reps in a row");
  one("fixed", "Fixed it", "✓", has(s => /bg{3}/.test(s.marks || "")), "Correct a mistake, then three clean reps");
  one("better", "Beat yourself", "+1", Object.keys(GROUPS).some(l => { const mine = all.filter(s => s.lift === l); return mine.some((s, i) => { const old = records(mine.slice(0, i))[l]; return old && (s.weight > old.weight || s.weight === old.weight && s.done > old.done); }); }), "More weight or reps than your best");
  one("three", "All three", "3", [...weeks.values()].some(w => new Set(w.map(s => s.lift)).size === 3), "Squat, press and bench in one week");
  one("rest", "Smart rest", "zz", [...weeks.keys()].some(w => { const d = [...daysIn(all, w)].sort((a, b) => a - b); return d.some((n, i) => i && n - d[i - 1] >= 2); }), "A rest day between two training days");
  one("week", "On target", `${goal}`, streak(all, goal, now) > 0, `${goal} training days in a week`);
  return out;
}
/* The ones that `after` has and `before` hadn't. */
export const fresh = (before, after) => after.filter(b => b.earned && !before.some(a => a.id === b.id && a.earned && a.level === b.level));

const SHAPE = {          // front view on the left, back view on the right
  shoulders: ["M38 62a13 13 0 0 1 13-13l4 16-15 10z", "M102 62a13 13 0 0 0-13-13l-4 16 15 10z", "M178 62a13 13 0 0 1 13-13l4 14-15 11z", "M242 62a13 13 0 0 0-13-13l-4 14 15 11z"],
  chest: ["M56 52h13v24q-13 4-15-8z", "M71 52h13l2 16q-2 12-15 8z"],
  core: ["M57 81h26l-2 38H59z"],
  triceps: ["M176 78l12-3-2 30-11-2z", "M244 78l-12-3 2 30 11-2z"],
  thighs: ["M54 132h15l-1 52H57z", "M86 132H71l1 52h11z"],
  glutes: ["M194 118h15v20q-14 4-17-8z", "M211 118h15l2 12q-3 12-17 8z"],
  hamstrings: ["M193 142h15l-2 42h-11z", "M227 142h-15l2 42h11z"],
};
const BODY = x => `<g transform="translate(${x})"><circle cx="70" cy="24" r="14"/><path d="M63 36h14v10H63z"/><path d="M52 47h36q12 2 13 16l4 44-3 24h-8l-1-24-6-34-1 40 2 20-3 60-2 48H72l-2-72-2 72H57l-2-48-3-60 2-20-1-40-6 34-1 24h-8l-3-24 4-44q1-14 13-16z"/></g>`;
export const GREENS = [["#c3ced5", "Not yet"], ["#8fcbaa", "A little"], ["#3f9d6b", "2 sets or more"], ["#17794a", "5 sets or more"]];
/* `colours` paints by rank instead of by sets. */
export function bodyMap(sum, when = "this week", colours = null) {
  const shade = colours ? (_, m) => colours[m]?.colour || "#c3ced5" : n => n <= 0 ? "#c3ced5" : n < 2 ? "#8fcbaa" : n < 5 ? "#3f9d6b" : "#17794a";
  const words = colours ? Object.entries(colours).map(([m, t]) => `${MUSCLES[m].toLowerCase()} ${t.name}`).join(", ") : Object.entries(sum).filter(([, n]) => n > 0).map(([m]) => MUSCLES[m].toLowerCase()).join(", ");
  return `<svg viewBox="20 0 242 262" role="img" aria-label="${colours ? "Strength rank" : `Trained ${when}`}: ${words || "nothing yet"}"><g fill="#dfe5e8">${BODY(0)}${BODY(140)}</g>${Object.entries(SHAPE).map(([m, paths]) => paths.map(d => `<path d="${d}" fill="${shade(sum[m], m)}"/>`).join("")).join("")}<g font-family="Hind" font-size="11" fill="#4a5b67" text-anchor="middle"><text x="70" y="258">Front</text><text x="210" y="258">Back</text></g></svg>`;
}
const PLATE = ["#f3b90c", "#f3b90c", "#1c4e9d", "#c22f25"];
export function badgeArt(b) {
  const c = b.earned ? PLATE[b.level] : "#dfe5e8", ink = b.earned && b.level > 1 ? "#fff" : b.earned ? "#14212b" : "#4a5b67";
  return `<svg viewBox="0 0 80 80" aria-hidden="true"><circle cx="40" cy="40" r="38" fill="${c}"/><circle cx="40" cy="40" r="30" fill="none" stroke="${ink}" stroke-opacity=".35" stroke-width="2"/><text x="40" y="${b.face.length > 2 || b.face > 99 ? 49 : 50}" text-anchor="middle" font-family="Khand" font-weight="700" font-size="${String(b.face).length > 2 ? 25 : 30}" fill="${ink}">${b.face}</text></svg>`;
}
