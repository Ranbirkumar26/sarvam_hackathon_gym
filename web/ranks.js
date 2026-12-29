/* Strength ranks, 1 to 1000, from the weight, the clean reps and the lifter's own size. All of it is worked out in this browser.
   The steps are Epley's estimate of a best single, then body size, then a table for each lift. The tables are this app's own,
   drawn from common gym strength levels. They are a yardstick, not a standard from any federation. */
export const TIERS = [["Wood", 1, "#94694a"], ["Bronze", 200, "#d67f3c"], ["Silver", 300, "#aebbc4"], ["Gold", 400, "#f3b90c"], ["Platinum", 500, "#2fa69d"],
  ["Diamond", 600, "#3b93e6"], ["Champion", 700, "#dc3b30"], ["Titan", 800, "#8a63d8"], ["Olympian", 900, "#e250a4"]].map(([name, from, colour], i) => ({ name, from, colour, n: i + 1 }));
const SIZE = { men: 75, women: 60 };       // the body weight each table was written for
/* Best single, as a multiple of body weight, for a score of 200, 300 and so on to 1000. */
const TABLE = {
  men: { squat: [.75, 1, 1.3, 1.6, 1.95, 2.3, 2.65, 3, 3.5], press: [.35, .5, .65, .8, .95, 1.1, 1.25, 1.4, 1.6], bench: [.5, .75, 1, 1.25, 1.5, 1.75, 1.95, 2.15, 2.5], curl: [.2, .3, .42, .55, .68, .8, .92, 1.05, 1.2] },
  women: { squat: [.5, .75, 1, 1.3, 1.6, 1.9, 2.25, 2.55, 3], press: [.2, .3, .42, .55, .68, .8, .95, 1.1, 1.25], bench: [.25, .4, .55, .75, .95, 1.1, 1.3, 1.5, 1.75], curl: [.1, .17, .26, .36, .46, .56, .66, .76, .9] },
};
const MOST = 30, NO_WEIGHT = 199;          // over 30 reps is endurance; a squat with no weight stays in Wood

export const seen = s => !String(s.source).startsWith("said");
export const clean = s => !seen(s) ? 0 : s.marks ? [...s.marks].filter(m => m === "g").length : Math.max(0, s.done - (s.bad || 0));
export const tier = score => TIERS.findLast(t => score >= t.from) || null;
export const known = me => me && me.kg >= 30 && me.kg <= 250 && me.with in TABLE;

/* Reps left in the tank count, but only when the lifter said how it felt and every rep was clean. */
export function reps(s) {
  const n = clean(s), left = s.felt && n && n === s.done ? Math.min(4, Math.max(0, 10 - s.felt)) : 0;
  return Math.min(MOST, n + left);
}
export const single = (kg, n) => !kg || !n ? 0 : n === 1 ? kg : kg * (1 + n / 30);

/* Heavier bodies lift more, but not in step with their weight, so body weight counts to the power of two thirds. */
const base = me => me.kg ** (2 / 3) * SIZE[me.with] ** (1 / 3);
export function score(lift, best, me) {
  const x = best / base(me), row = TABLE[me.with][lift];
  if (x <= 0) return 0;
  if (x < row[0]) return Math.max(1, Math.floor(x / row[0] * 200));
  const i = row.findLastIndex(r => x >= r);
  return i === row.length - 1 ? 1000 : Math.floor(200 + 100 * (i + (x - row[i]) / (row[i + 1] - row[i])) + 1e-9);
}
/* The best single that a score needs. */
const needs = (lift, points, me) => TABLE[me.with][lift][points / 100 - 2] * base(me);

export function rate(s, me) {
  const n = reps(s);
  if (!n) return 0;
  return s.weight ? score(s.lift, single(s.weight, n), me) : s.lift === "squat" ? Math.min(NO_WEIGHT, n * 5) : 0;
}

/* The best set of each lift, with its score, and one score over the best three. The strongest lift counts for half. */
export function ranks(all, me) {
  const lifts = {};
  if (!known(me)) return { lifts, score: 0, tier: null };
  for (const s of all) {
    const points = rate(s, me);
    if (points > (lifts[s.lift]?.score || 0)) lifts[s.lift] = { score: points, tier: tier(points), set: s, reps: reps(s), single: single(s.weight, reps(s)) };
  }
  const total = Math.round(Object.values(lifts).map(l => l.score).sort((a, b) => b - a).slice(0, 3).reduce((n, p, i) => n + p * [.5, .3, .2][i], 0));
  return { lifts, score: total, tier: tier(total) };
}

/* The nearest way up: a few more clean reps at the same weight, or the next plate. */
export function next(lift, r, me) {
  const up = TIERS[r.tier.n];
  if (!up) return "That's the top rank.";
  if (!r.set.weight) return `Add weight to reach ${up.name}.`;
  const goal = needs(lift, up.from, me), kg = r.set.weight, more = Math.ceil(30 * (goal / kg - 1) - 1e-9) - r.reps;
  if (more > 0 && more <= 3 && r.reps + more <= 12) return `${more} more clean ${more === 1 ? "rep" : "reps"} at ${kg} kg makes ${up.name}.`;
  const n = Math.min(Math.max(r.reps, 5), 10), heavy = Math.ceil(goal / (1 + n / 30) / 2.5 - 1e-9) * 2.5;
  return `${up.name} is about ${heavy} kg for ${n} clean reps.`;
}

/* Ranks that the last set brought. */
export function risen(before, after, me) {
  const old = ranks(before, me).lifts;
  return Object.entries(ranks(after, me).lifts).filter(([lift, r]) => r.tier.n > (old[lift]?.tier.n || 0)).map(([lift, r]) => ({ lift, ...r }));
}

/* A six-sided medal with the tier's number, 1 to 9. */
export function medal(t) {
  const c = t?.colour || "#dfe5e8", ink = !t ? "#4a5b67" : ["Bronze", "Silver", "Gold", "Platinum"].includes(t.name) ? "#14212b" : "#fff";
  return `<svg viewBox="0 0 80 88" aria-hidden="true"><path d="M40 2l36 21v42L40 86 4 65V23z" fill="${c}"/><path d="M40 11l28 16.500v33L40 77 12 60.500v-33z" fill="none" stroke="${ink}" stroke-opacity=".5" stroke-width="2"/><text x="40" y="57" text-anchor="middle" font-family="Khand" font-weight="700" font-size="38" fill="${ink}">${t?.n || "?"}</text></svg>`;
}
