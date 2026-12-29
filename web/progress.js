/* Progress, counted from the sets kept in this browser. Rest days are part of training, so the streak counts weeks, not days. */
import { sets } from "./history.js";

const DAY = 86400000;
export const LINK = "agla-rep.onrender.com";
export const dayOf = t => { const d = new Date(t); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
export const monday = t => { const d = new Date(dayOf(t)); d.setDate(d.getDate() - (d.getDay() + 6) % 7); return d.getTime(); };
const before = (week, n) => { const d = new Date(week); d.setDate(d.getDate() - 7 * n); return d.getTime(); };

/* Days trained in the week that starts at `week`, as 0 (Monday) to 6. */
export const daysIn = (all, week) => new Set(all.filter(s => monday(s.at) === week).map(s => Math.round((dayOf(s.at) - week) / DAY)));

export function streak(all, goal, now = Date.now()) {
  const week = monday(now), kept = n => daysIn(all, before(week, n)).size >= goal;
  let weeks = kept(0) ? 1 : 0;
  for (let n = 1; kept(n); n++) weeks++;
  return weeks;       // this week can still be in progress: it adds to the streak, and never breaks it
}

/* The heaviest set of each lift, and the most reps at that weight. With no weight, the most reps. */
export function records(all) {
  const best = {};
  for (const s of all) {
    const b = best[s.lift];
    if (s.done && (!b || s.weight > b.weight || s.weight === b.weight && s.done > b.done)) best[s.lift] = s;
  }
  return best;
}

/* A picture of one set: a plate for every rep, green for clean and red for a fault. */
export async function card(canvas, set, name, words) {
  await Promise.all(["700 100px Khand", "400 40px Hind", "600 40px Hind"].map(f => document.fonts.load(f)));
  const W = canvas.width = 1080, H = canvas.height = 1350, c = canvas.getContext("2d");
  const marks = set.marks || "", clean = marks ? [...marks].filter(m => m === "g").length : null;
  c.fillStyle = "#14212b"; c.fillRect(0, 0, W, H);
  c.fillStyle = "#f3b90c"; c.fillRect(0, 0, W, 26);
  const text = (t, x, y, font, colour = "#fff", align = "left") => { c.font = font; c.fillStyle = colour; c.textAlign = align; c.fillText(t, x, y); };
  text("Agla Rep", 80, 150, "700 72px Khand"); text(new Date(set.at).toLocaleDateString("en-IN", { day: "numeric", month: "long" }), W - 80, 146, "400 38px Hind", "#c3ced5", "right");
  text(name, 80, 330, "700 132px Khand", "#f3b90c");
  text([set.weight ? `${set.weight} kg` : "", `${set.done} ${set.done === 1 ? "rep" : "reps"}`].filter(Boolean).join(", "), 80, 430, "700 84px Khand");
  // The reps, as plates on a bar. They shrink to fit a long set.
  const n = Math.max(marks.length || set.done, 1), step = Math.min(92, (W - 260) / n), y = 660, tall = 250;
  c.fillStyle = "#9aa7af"; c.fillRect(80, y - 9, W - 160, 18); c.fillRect(104, y - 46, 26, 92);
  for (let i = 0; i < n; i++) {
    c.fillStyle = marks ? marks[i] === "g" ? "#2a9d62" : marks[i] === "b" ? "#d8392d" : "#5b6f7d" : "#1c4e9d";
    c.beginPath(); c.roundRect(146 + i * step, y - tall / 2, step * .8, tall, Math.min(14, step * .25)); c.fill();
  }
  if (marks) text(clean === n ? "Every rep clean" : `${clean} of ${n} reps clean`, 80, 900, "700 72px Khand");
  else text("Logged by voice", 80, 900, "700 72px Khand");
  c.fillStyle = "#2b3d49"; c.fillRect(80, 960, W - 160, 26); c.fillStyle = set.rpe >= 8.5 ? "#d8392d" : "#f3b90c"; c.fillRect(80, 960, (W - 160) * set.rpe / 10, 26);
  text(`Effort ${set.rpe} of 10`, 80, 1045, "600 42px Hind");
  if (words) text(words, 80, 1130, "400 38px Hind", "#c3ced5");
  text(LINK, 80, H - 80, "600 42px Hind", "#fff"); text("#SarvamYearEndHackathon", W - 80, H - 80, "400 34px Hind", "#c3ced5", "right");
  return new Promise(done => canvas.toBlob(done, "image/png"));
}

export const all = () => sets().filter(s => s.at && s.done).sort((a, b) => a.at - b.at);
