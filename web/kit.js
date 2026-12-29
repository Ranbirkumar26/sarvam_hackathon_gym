/* Gym tools: what a machine is for, which plates to load, and what a heavier or lighter set would look like. */
import { workMap } from "./badges.js";
import { single } from "./ranks.js";

const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
const NAMES = { chest: "chest", shoulders: "shoulders", triceps: "triceps", biceps: "biceps", back: "back", core: "core", thighs: "thighs", glutes: "glutes", hamstrings: "hamstrings", calves: "calves" };
export const PLATES = [25, 20, 15, 10, 5, 2.5, 1.25];

/* The plates for one side, biggest first, and what is left over that no pair of plates can make. */
export function plates(total, bar) {
  let side = Math.round((total - bar) / 2 * 1000) / 1000;
  if (side < 0) return null;
  const out = [];
  for (const p of PLATES) while (side >= p - 1e-9) { out.push(p); side -= p; }
  return { side: out, short: Math.round(side * 2 * 100) / 100 };
}
/* The weight for so many reps, from one set. The same Epley estimate as the strength ranks. */
export const forReps = (best, n) => Math.floor((n === 1 ? best : best / (1 + n / 30)) / 2.5 + 1e-9) * 2.5;

export function showMachine(got) {
  const box = $("machineBox"), words = make("div"), list = (items, tag) => { const e = make(tag); e.append(...items.map(t => make("li", t))); return e; };
  const lang = got.language.slice(0, 2), title = make("h2", got.name[0].toUpperCase() + got.name.slice(1));
  if (got.guess) title.append(make("small", " AI's answer"));
  words.append(title, make("p", `Works your ${got.main.map(m => NAMES[m]).join(" and ")}${got.helpers.length ? `. ${got.helpers.map(m => NAMES[m]).join(" and ").replace(/^./, c => c.toUpperCase())} help` : ""}.`));
  const how = list(got.how, "ol"), wrong = list(got.mistakes, "ul"), tip = make("p", got.tip, { className: "tip" });
  for (const e of [how, wrong, tip]) e.lang = lang;
  words.append(make("h3", "How to use it"), how, ...(got.mistakes.length ? [make("h3", "Common mistakes"), wrong] : []), make("h3", "If you're new to it"), tip);
  const map = make("div", "", { className: "mapBox" }); map.innerHTML = workMap(got.main, got.helpers);
  box.replaceChildren(map, words); box.hidden = false;
}

const COLOURS = { 25: "#c22f25", 20: "#1c4e9d", 15: "#f3b90c", 10: "#17794a", 5: "#f6f8f9", 2.5: "#3a4a55", 1.25: "#8d9aa3" };
export function setUpPlates(use) {
  const total = $("plateKg"), bar = $("plateBar"), reps = $("maxReps"), kg = $("maxKg");
  const load = () => {
    const goal = +total.value, got = plates(goal, +bar.value), box = $("plateBox");
    if (!goal || !got) { box.replaceChildren(make("p", goal ? `The bar alone is ${bar.value} kg.` : "Type the weight you want on the bar.")); return; }
    const count = got.side.reduce((m, p) => m.set(p, (m.get(p) || 0) + 1), new Map());
    const rod = make("div", "", { className: "rod" });
    rod.append(...got.side.map(p => { const i = make("i", p); i.style.cssText = `background:${COLOURS[p]};height:${38 + 62 * Math.sqrt(p / 25)}%;color:${[15, 5, 1.25].includes(p) ? "#14212b" : "#fff"}`; return i; }));
    rod.setAttribute("aria-hidden", "true");
    const near = Math.round((goal - got.short) * 100) / 100;
    box.replaceChildren(rod, make("p", got.side.length ? `Each side: ${[...count].map(([p, n]) => `${n > 1 ? `${n} × ` : ""}${p} kg`).join(", ")}.${got.short ? ` That makes ${near} kg, the closest you can load.` : ""}` : "Just the bar, no plates."),
      make("button", "Use this for my next set", { type: "button", className: "speak", onclick: () => use(near) }));
  };
  const table = () => {
    const best = single(+kg.value, Math.min(30, Math.max(0, Math.round(+reps.value))));
    $("maxText").textContent = best ? `Your best single is about ${Math.round(best * 2) / 2} kg. It's an estimate, and gets rough above ten reps.` : "Type a set you did, and see what it's worth.";
    $("maxRows").replaceChildren(...(best ? [1, 3, 5, 8, 10, 12] : []).map(n => { const li = make("li"); li.append(make("strong", n === 1 ? "1 rep" : `${n} reps`), make("span", `${forReps(best, n)} kg`)); return li; }));
  };
  total.oninput = bar.onchange = load; kg.oninput = reps.oninput = table;
  for (const b of $("plateSteps").children) b.onclick = () => { total.value = Math.max(+bar.value, (+total.value || +bar.value) + +b.dataset.by); load(); };
  return set => { if (set?.weight) { if (!total.value) total.value = set.weight; if (!kg.value) { kg.value = set.weight; reps.value = set.done; } } load(); table(); };
}
