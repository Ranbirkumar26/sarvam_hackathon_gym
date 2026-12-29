/* For parents: a gentle routine at home, one big step at a time, spoken in their language. It listens for "done". */
const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
let app, run = 0, plan = null, at = 0, drawing = 0;

/* Each move is two poses, seen from the side. Points: head, neck, hip, knee, foot, other knee, other foot, elbow, hand. */
const SIT = [[62, 30], [62, 46], [58, 92], [92, 94], [92, 134], [92, 94], [92, 134], [70, 70], [84, 84]], STAND = [[62, 14], [62, 30], [62, 78], [63, 106], [62, 134], [63, 106], [62, 134], [68, 54], [70, 78]];
const but = (pose, more) => pose.map((p, i) => more[i] || p);
const POSES = {
  march: [SIT, but(SIT, { 3: [88, 72], 4: [90, 112] })], shoulders: [SIT, but(SIT, { 7: [52, 64], 8: [70, 80] })],
  stand: [but(SIT, { 0: [78, 34], 1: [72, 48], 7: [84, 66], 8: [98, 78] }), but(STAND, { 0: [80, 14], 1: [80, 30], 2: [80, 78], 3: [86, 106], 4: [86, 134], 5: [86, 106], 6: [86, 134], 7: [88, 52], 8: [94, 74] })],
  legs: [SIT, but(SIT, { 3: [92, 92], 4: [130, 88] })], wall: [but(STAND, { 7: [92, 36], 8: [122, 38] }), but(STAND, { 0: [86, 20], 1: [82, 35], 2: [70, 80], 7: [96, 58], 8: [122, 40] })],
  heels: [but(STAND, { 7: [80, 52], 8: [98, 62] }), but(STAND, { 0: [62, 6], 1: [62, 22], 2: [62, 70], 3: [63, 98], 4: [64, 126], 5: [63, 98], 6: [64, 126], 7: [80, 46], 8: [98, 62] })],
  arms: [SIT, but(SIT, { 7: [72, 24], 8: [70, 2] })], breathe: [SIT, but(SIT, { 0: [61, 26], 1: [61, 43], 7: [71, 68], 8: [84, 84] })],
};
function draw(key) {
  cancelAnimationFrame(drawing);
  const [a, b] = POSES[key], chair = { stand: 1, heels: 2, wall: 0 }[key] ?? 1, still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const furniture = chair === 1 ? "M34 44V136M34 98H78M76 98V136" : chair === 2 ? "M98 60V136M98 98H136M134 98V136" : "M124 4V136";
  $("elderFigure").innerHTML = `<path d="M10 138H150" stroke="#b4c0c7" stroke-width="3"/><path d="${furniture}" stroke="#8d9aa3" stroke-width="6" fill="none" stroke-linecap="round"/><g fill="none" stroke="#14212b" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"><polyline opacity=".45"/><polyline/><polyline stroke="#1c4e9d"/><circle r="9" fill="#fff" stroke-width="6"/></g>`;
  const [far, near, arm] = $("elderFigure").querySelectorAll("polyline"), head = $("elderFigure").querySelector("circle");
  const frame = t => {
    if ($("elder").hidden) return;
    const u = still ? 1 : (1 - Math.cos(t / 1700 * Math.PI)) / 2, p = a.map((q, i) => q.map((v, k) => v + (b[i][k] - v) * u)), line = is => is.map(i => p[i].map(v => v.toFixed(1)).join()).join(" ");
    near.setAttribute("points", line([1, 2, 3, 4])); far.setAttribute("points", line([2, 5, 6])); arm.setAttribute("points", line([1, 7, 8])); head.setAttribute("cx", p[0][0]); head.setAttribute("cy", p[0][1]);
    if (!still) drawing = requestAnimationFrame(frame);
  };
  frame(0);
}

async function begin(e) {
  e.preventDefault();
  if ($("elderSerious").checked) return void ($("elderNote").textContent = "Please ask their doctor before any exercise. This routine is only for someone who is well.");
  const button = $("elderGo"); button.disabled = true; $("elderNote").textContent = "Getting the routine ready in their language. The first time can take half a minute.";
  try {
    const careful = [...$("elderForm").querySelectorAll("[name=careful]:checked")].map(b => b.value);
    const r = await fetch("api/parents", { method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(90000), body: JSON.stringify({ language: $("elderLang").value, careful, note: $("elderMessage").value.trim() }) });
    const got = await r.json();
    if (!r.ok) throw new Error(got.error);
    plan = got; $("elderNote").textContent = "";
    show();
  } catch (x) { $("elderNote").textContent = x instanceof TypeError || x.name === "TimeoutError" ? "I couldn't reach the coach. Check the connection and try again." : x.message; }
  finally { button.disabled = false; }
}

const address = key => `parents/${plan.language}/${key}.wav`;
const say = (key, text) => app.line(address(key), text, plan.language);

async function show() {
  const mine = ++run;
  at = -1; app.quiet();
  $("elder").hidden = false; $("elder").lang = plan.language.slice(0, 2); document.body.classList.add("covered");
  for (const [id, key] of [["elderDone", "b_done"], ["elderAgain", "b_again"], ["elderUnwell", "b_unwell"]]) $(id).textContent = plan.labels[key];
  $("elderHelp").hidden = true; $("elderButtons").hidden = false; $("elderShare").hidden = true;
  $("elderName").textContent = plan.labels.b_ready; $("elderHow").textContent = plan.note?.text || plan.say.hello; $("elderStep").textContent = "";
  draw("breathe"); $("elderDone").focus();
  if (plan.note) await app.line(plan.note.sound, plan.note.text, plan.language);
  if (mine !== run) return;
  if (plan.note) $("elderHow").textContent = plan.say.hello;
  await say("hello", plan.say.hello);
  if (mine === run) wait(mine);
}

async function step(praise = false) {
  const mine = ++run, s = plan.steps[at];
  app.quiet();
  if (!s) return finish(mine);
  $("elderName").textContent = s.name; $("elderHow").textContent = s.how; $("elderStep").textContent = `${at + 1} / ${plan.steps.length}`; draw(s.key);
  if (praise) await say("next", plan.say.next);
  if (mine !== run) return;
  await say(s.key, `${s.name}. ${s.how}`);
  if (mine === run) wait(mine);
}
const onward = () => { at++; step(at > 0); };
const again = () => at < 0 ? show() : step();

/* Listens until they say done, again or stop. The buttons work the whole time. */
async function wait(mine) {
  while (mine === run && $("elderListen").checked && !$("elder").hidden) {
    const said = await app.order(45);
    if (mine !== run || !said) return;
    if (["sos", "red", "doctor"].includes(said.level) || said.command === "stop") return unwell();
    if (["done", "skip", "start"].includes(said.command)) return onward();
    if (said.command === "repeat") return again();
  }
}
async function finish(mine) {
  $("elderName").textContent = plan.labels.b_finished; $("elderHow").textContent = plan.say.done; $("elderStep").textContent = ""; $("elderButtons").hidden = true; draw("arms");
  $("elderShare").hidden = false;
  $("elderShare").href = `https://wa.me/?text=${encodeURIComponent(`${plan.steps.length} easy exercises done today with Agla Rep. https://agla-rep.onrender.com`)}`;
  await say("done", plan.say.done);
  if (mine === run) $("elderClose").focus();
}
function unwell() { run++; app.quiet(); $("elderHelp").hidden = false; $("elderButtons").hidden = true; $("elderName").textContent = plan.labels.b_unwell; $("elderHow").textContent = plan.say.stop; $("elderSent").textContent = ""; say("stop", plan.say.stop); }
export function shut() { if ($("elder").hidden) return; run++; app.quiet(); $("elder").hidden = true; document.body.classList.remove("covered"); }

export function setUp(lent) {
  app = lent;
  $("elderLang").replaceChildren(...Object.entries(app.info.languages).map(([code, name]) => new Option(name, code)));
  $("elderLang").value = app.keep.get("parent language") || (app.lang() === "en-IN" ? "hi-IN" : app.lang());
  $("elderLang").onchange = () => app.keep.set("parent language", $("elderLang").value);
  $("elderForm").onsubmit = begin;
  $("elderDone").onclick = onward; $("elderAgain").onclick = again; $("elderUnwell").onclick = unwell; $("elderClose").onclick = shut;
  $("elderAlert").onclick = async () => { $("elderSent").textContent = "…"; $("elderSent").textContent = await app.alert(); };
  addEventListener("keydown", e => e.key === "Escape" && shut());
}
