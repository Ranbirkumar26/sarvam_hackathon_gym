/* The two drawings on the main page: the lifter in the empty camera view, seen the way the coach sees you,
   and the bar that gets one plate for every rep. */
import { bench, curl, press, squat } from "./poses.js";

const $ = id => document.getElementById(id), NS = "http://www.w3.org/2000/svg";
const POSE = { squat, press, bench, curl }, LINE = { squat: .52, press: 1.45, bench: .56, curl: 1.16 };      // the height each rep is judged against
const still = matchMedia("(prefers-reduced-motion: reduce)");
const at = p => `${(p[0] * 100).toFixed(1)},${(210 - p[1] * 100).toFixed(1)}`;
let lift = "squat", loop = 0;

const el = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
const floor = el("path", { d: "M-105 210H75", class: "ground" }), line = el("path", { class: "aim" }), plate = el("circle", { r: 22, class: "iron" }), hub = el("circle", { r: 4, class: "hub" });
const body = el("polyline", { class: "bone" }), arm = el("polyline", { class: "bone" }), head = el("circle", { r: 10, class: "skull" }), mark = el("circle", { r: 6, class: "joint" });

function pose(u) {
  const j = POSE[lift](u), [x, y] = at(j.bar).split(",");
  for (const c of [plate, hub]) { c.setAttribute("cx", x); c.setAttribute("cy", y); }
  body.setAttribute("points", [j.ankleL, j.kneeL, j.hipL, j.shoulderL].map(at).join(" "));
  arm.setAttribute("points", [j.shoulderL, j.elbowL, j.handL].map(at).join(" "));
  const [hx, hy] = at(j.head).split(","), watched = lift === "squat" ? j.hipL : lift === "curl" ? j.handL : j.elbowL, [mx, my] = at(watched).split(",");
  head.setAttribute("cx", hx); head.setAttribute("cy", hy); mark.setAttribute("cx", mx); mark.setAttribute("cy", my);
  mark.classList.toggle("there", lift === "press" || lift === "curl" ? watched[1] >= LINE[lift] : watched[1] <= LINE[lift] + .015);
}

function move(t) {
  loop = 0;
  if ($("drop").hidden || still.matches) return pose(1);
  const s = t / 3600 % 1;
  pose(s < .75 ? (1 - Math.cos(s / .75 * 2 * Math.PI)) / 2 : 0);
  loop = requestAnimationFrame(move);      // the browser stops this by itself in a hidden tab
}

export function showLift(name) {
  lift = name;
  if (!body.isConnected) $("lifter").append(floor, line, plate, body, arm, head, mark, hub);
  $("lifter").setAttribute("viewBox", { squat: "-75 12 140 202", press: "-70 -14 140 228", curl: "-70 12 140 202", bench: "-108 62 158 152" }[lift]);
  line.setAttribute("d", `M-105 ${210 - LINE[lift] * 100}H75`);
  if (!loop) loop = requestAnimationFrame(move);
}

/* `reps` is what the coach judged: g clean, b with a fault, u not seen well enough to judge. */
export function loadBar(reps, target) {
  const bar = $("bar"), n = Math.max(target, reps.length), old = bar.dataset.reps || "";
  bar.style.setProperty("--n", n); bar.classList.toggle("many", n > 24);
  $("plates").replaceChildren(...Array.from({ length: n }, (_, i) => {
    const slot = document.createElement("i");
    if (i < reps.length) { slot.className = { g: "clean", b: "fault", u: "unsure" }[reps[i]]; slot.textContent = i + 1; if (i >= old.length) slot.classList.add("new"); }
    return slot;
  }));
  bar.dataset.reps = reps;
  const bad = [...reps].filter(r => r === "b").length;
  $("barText").textContent = !reps.length ? `${target} ${target === 1 ? "rep" : "reps"} to load. A clean rep goes on tall and green, a fault goes on short and red.`
    : `${reps.length} of ${target} on the bar${bad ? `, ${bad} with a fault` : ", no faults"}.`;
}
