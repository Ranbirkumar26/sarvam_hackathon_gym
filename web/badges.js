/* Muscles trained and badges earned, counted from the sets in this browser. Nothing here rewards training every day. */
import { dayOf, daysIn, monday, records, streak } from "./progress.js";
import { clean, seen } from "./ranks.js";

/* 1 for the muscles a lift is for, half for the ones that help. */
export const WORKS = {
  squat: { thighs: 1, glutes: 1, hamstrings: .5, core: .5 },
  press: { shoulders: 1, triceps: .5, core: .5 },
  bench: { chest: 1, triceps: .5, shoulders: .5 },
  curl: { biceps: 1 },
};
export const MUSCLES = { chest: "Chest", shoulders: "Shoulders", triceps: "Triceps", biceps: "Biceps", core: "Core", thighs: "Thighs", glutes: "Glutes", hamstrings: "Hamstrings" };
const GROUPS = { squat: "Legs", press: "Shoulders", bench: "Chest", curl: "Arms" }, STEPS = [25, 100, 300];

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
  one("three", "Big three", "3", [...weeks.values()].some(w => ["squat", "press", "bench"].every(l => w.some(s => s.lift === l))), "Squat, press and bench in one week");
  one("rest", "Smart rest", "zz", [...weeks.keys()].some(w => { const d = [...daysIn(all, w)].sort((a, b) => a - b); return d.some((n, i) => i && n - d[i - 1] >= 2); }), "A rest day between two training days");
  one("week", "On target", `${goal}`, streak(all, goal, now) > 0, `${goal} training days in a week`);
  return out;
}
/* The ones that `after` has and `before` hadn't. */
export const fresh = (before, after) => after.filter(b => b.earned && !before.some(a => a.id === b.id && a.earned && a.level === b.level));

/* Half a body, front and back, drawn to the right of x = 0 and mirrored. The parts with no muscle name are ones the lifts here aren't for. */
const ARM = "M33 83q6 5 10 2q4 13 1 29q-6 4-9-2q-4-15-2-29z", LIMBS = ["M35 118q6 4 11-1q6 17 4 37l-6 1q-8-18-9-37z", "M44 157l7-1q3 8 0 15q-4 3-7-2z"], LEG = ["M13 233q10-5 19 0q4 20-2 43l-3 20h-9q0-24-5-43q-2-12 0-20z", "M17 299h11q6 7 5 11H16z"];
const DELT = "M24 54q16-2 19 14q1 9-3 15q-8-5-12-15z";
const FRONT = { biceps: [ARM], calves: [LEG[0]], shoulders: [DELT], chest: ["M1.5 57L23 56q5 12 7 20q-5 14-19 13q-8-1-9.5-5z"], core: ["M1.5 92h11.5v12H1.5z", "M1.5 106.5h12v12h-12z", "M1.5 121h12q0 12-4 19h-8z", "M16 91q9-1 12-7q0 20-3 34q0 12 3 22l-12 2q-1-26 0-51z"],
  thighs: ["M30 146q10 24 6 59q-3 17-9 21q-5-16-5-36q-2-25 8-44z", "M6 165q13-6 20-14q-8 22-6 46q1 17 3 29q-9 0-11-14q-6-22-6-47z"], "": ["M0 34h6.5v9L0 47z", "M0 48l7-4q5 7 16 9l-23 1z", ...LIMBS, "M1.5 143l15 1l10 3q-8 11-21 16l-4-5z", LEG[1]] };
const BACK = { back: ["M1.5 46l6-1q5 7 16 10q6 15 5 29q-2 18-8 33l-19 4z"], calves: [LEG[0]], shoulders: [DELT], triceps: [ARM], core: ["M1.5 124l19-4q1 12 6 19l-25 3z"], glutes: ["M1.5 145l26-3q8 14 5 28q-14 9-31 3z"], hamstrings: ["M4 178q14 4 29-3q4 25-2 51q-10 4-18-2q-8-23-9-46z"], "": ["M0 34h6.5v9.5L0 44.5z", ...LIMBS, LEG[1]] };
export const GREENS = [["#5b7180", "Not yet"], ["#a8dcbf", "A little"], ["#4fbf86", "2 sets or more"], ["#1f9d5f", "5 sets or more"]];
export const UNRANKED = "#43d68a";

/* `colours` paints by rank instead of by sets, and `lately` puts a white line round what was trained this week. */
export function bodyMap(sum, when = "this week", colours = null, lately = null) {
  const shade = m => !MUSCLES[m] && !colours?.[m] ? "#36495a" : colours ? colours[m]?.colour || (sum[m] ? UNRANKED : GREENS[0][0]) : GREENS[sum[m] <= 0 ? 0 : sum[m] < 2 ? 1 : sum[m] < 5 ? 2 : 3][0];
  const words = colours ? Object.keys(MUSCLES).filter(m => sum[m]).map(m => `${MUSCLES[m].toLowerCase()} ${colours[m]?.name || "trained, no rank yet"}`).join(", ") : Object.entries(sum).filter(([, n]) => n > 0).map(([m]) => MUSCLES[m].toLowerCase()).join(", ");
  const half = parts => Object.entries(parts).map(([m, paths]) => `<g fill="${m ? shade(m) : "#36495a"}"${m && lately?.[m] ? ' stroke="#fff" stroke-width="1.8"' : ""}>${paths.map(d => `<path d="${d}"/>`).join("")}</g>`).join("");
  const body = (x, parts) => `<g transform="translate(${x} 6)"><ellipse cy="20" rx="12.5" ry="16" fill="#36495a"/>${half(parts)}<g transform="scale(-1 1)">${half(parts)}</g></g>`;
  return `<svg viewBox="0 0 264 344" role="img" aria-label="${colours ? "Strength rank" : `Trained ${when}`}: ${words || "nothing yet"}">${body(64, FRONT)}${body(200, BACK)}<g font-family="Hind" font-size="15" fill="#c3ced5" text-anchor="middle"><text x="64" y="338">Front</text><text x="200" y="338">Back</text></g></svg>`;
}
/* What a machine works: yellow for the main muscles, dimmer for the ones that help. */
export const workMap = (main, helpers) => bodyMap({}, "", Object.fromEntries([...main.map(m => [m, { colour: "#f3b90c", name: "main" }]), ...helpers.map(m => [m, { colour: "#8f7a33", name: "helps" }])]))
  .replace(/aria-label="[^"]*"/, `aria-label="Main muscles: ${main.join(", ")}.${helpers.length ? ` Helping: ${helpers.join(", ")}.` : ""}"`);

const PLATE = ["#f3b90c", "#f3b90c", "#1c4e9d", "#c22f25"];
export function badgeArt(b) {
  const c = b.earned ? PLATE[b.level] : "#dfe5e8", ink = b.earned && b.level > 1 ? "#fff" : b.earned ? "#14212b" : "#4a5b67";
  return `<svg viewBox="0 0 80 80" aria-hidden="true"><circle cx="40" cy="40" r="38" fill="${c}"/><circle cx="40" cy="40" r="30" fill="none" stroke="${ink}" stroke-opacity=".35" stroke-width="2"/><text x="40" y="${b.face.length > 2 || b.face > 99 ? 49 : 50}" text-anchor="middle" font-family="Khand" font-weight="700" font-size="${String(b.face).length > 2 ? 25 : 30}" fill="${ink}">${b.face}</text></svg>`;
}
