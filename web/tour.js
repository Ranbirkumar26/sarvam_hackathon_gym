/* Four short steps for a first visit. It sits beside the page and never covers it, so people can try things as they go. */
const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
const PICTURE = `<svg viewBox="0 0 300 110" role="img" aria-label="Laptop on the floor or a table, you three big steps away, side on, with your whole body in the picture"><path d="M10 100h280" stroke="#b4c0c7" stroke-width="3"/><path d="M22 98h46l-6-30H30z" fill="#4a5b67"/><path d="M68 74L228 14v84z" fill="#f3b90c" opacity=".3"/><g fill="#14212b"><circle cx="212" cy="24" r="9"/><path d="M204 36h15l3 30-3 32h-7l-1-28-3 28h-7l1-32z"/></g><path d="M74 104h122" stroke="#1c4e9d" stroke-width="2" stroke-dasharray="6 5"/><text x="135" y="92" text-anchor="middle" font-family="Hind" font-size="15" fill="#14212b">about 3 big steps</text></svg>`;
let app, at = -1;

const STEPS = [
  { mark: "lifts", title: "Pick your lift", text: "Choose squat, shoulder press, bench press or bicep curl, then the reps you're going for. New to one? Watch it in 3D first.",
    more: () => make("button", "Show me a squat", { type: "button", onclick: () => app.open("form") }) },
  { mark: "screen", title: "Stand where the camera sees all of you", text: "Your head and your feet both need to be in the picture. If I can't see your knees, I'll say \"Step back\" instead of guessing.",
    more: () => { const d = make("div"); d.innerHTML = PICTURE; return d; } },
  { mark: "talk", title: "Talk to your coach", text: "Between sets, tap \"Talk to the coach\" and ask about training or food, in your language. Or pick who your coach is.",
    more: () => make("button", "Meet the coaches", { type: "button", onclick: () => app.open("coach") }) },
  { mark: "safetyBox", title: "If you get stuck or fall", text: "I ask if you're okay and count down from 10. Say yes and it stops. Say nothing and a siren goes off. Practise it here, without the noise.",
    more: practice },
];

function practice() {
  const box = make("div", "", { className: "practice" }), say = make("p", ""), button = make("button", "Try it", { type: "button" });
  let left = 0, timer;
  const rest = text => { clearInterval(timer); left = 0; say.textContent = text; button.textContent = "Try again"; };
  button.onclick = () => {
    if (left) return rest("Good. That's all it takes: a yes, or a tap.");
    left = 10; button.textContent = "I'm okay"; say.textContent = "Are you okay? 10";
    clearInterval(timer);
    timer = setInterval(() => { if (!box.isConnected) return clearInterval(timer); left--; if (left) say.textContent = `Are you okay? ${left}`; else rest("Now the siren would start, and a linked contact would get a message."); }, 1000);
  };
  box.append(say, button);
  return box;
}

function show(n) {
  document.querySelector(".toured")?.classList.remove("toured");
  at = n;
  const card = $("tour"), s = STEPS[n];
  if (!s) return end();
  const target = $(s.mark);
  target.classList.add("toured"); target.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  const box = target.getBoundingClientRect(); card.classList.toggle("left", box.left > innerWidth * .4);      // never on top of what it points at
  card.classList.toggle("up", n === STEPS.length - 1);      // the last one points near the end of the page, so on a phone the card moves to the top
  const title = make("h2", s.title, { tabIndex: -1 }), row = make("div", "", { className: "row" });
  const next = make("button", n === STEPS.length - 1 ? "Done" : "Next", { type: "button", className: "main", onclick: () => show(n + 1) });
  if (n) row.append(make("button", "Back", { type: "button", onclick: () => show(n - 1) }));
  row.append(next, make("button", "Skip the tour", { type: "button", className: "link", onclick: end }));
  if (n === STEPS.length - 1) row.lastChild.remove();
  card.replaceChildren(make("small", `Step ${n + 1} of ${STEPS.length}`), title, make("p", s.text), s.more(), row);
  card.hidden = false; title.focus({ preventScroll: true });
}

export function end() {
  if (at < 0) return;
  at = -1; $("tour").hidden = true; document.querySelector(".toured")?.classList.remove("toured");
  app.keep.set("toured", "1");
}
export const begin = () => show(0);
export function setUp(lent, isNew) {
  app = lent;
  $("replay").onclick = begin;
  $("tour").addEventListener("keydown", e => { if (e.key === "Escape") end(); });
  if (isNew && !app.keep.get("toured")) begin();
}
