/* The four tools above the camera: today's plan, a meal check, progress, and "Show me how". One is open at a time. */
import { MISTAKES, shows } from "./poses.js";
import { all, card, daysIn, monday, records, streak } from "./progress.js";

const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
const one = (n, word) => `${n} ${n === 1 ? word : `${word}s`}`;
let app;          // what app.js lends: info, the current lift, the microphone, the voice, the notebook

export function open(name) {
  for (const b of $("tools").children) {
    const on = b.dataset.open === name;
    b.setAttribute("aria-expanded", on); $(`tool-${b.dataset.open}`).hidden = !on;
  }
  if (name !== "form") theStage?.play(false);
  if (name === "progress") showProgress();
  if (name === "form") showForm();
}
export const close = () => open("");

async function send(address, body, json = true) {
  let r, got;
  try {
    r = await fetch(address, { method: "POST", signal: AbortSignal.timeout(90000), body: json ? JSON.stringify(body) : body, ...(json ? { headers: { "Content-Type": "application/json" } } : {}) });
    got = await r.json();
  } catch { throw new Error("I couldn't reach the coach. Check the connection and try again."); }
  if (!r.ok) throw new Error(got.error);
  return got;
}

/* A safety rule answered instead: chest pain in the meal box gets the same reply as anywhere else. */
function rule(got) {
  if (!got.key) return false;
  close(); app.serious(got);
  return true;
}

/* One job at a time for each tool, and its button can't be pressed twice. */
async function working(form, status, text, job) {
  const parts = [...form.querySelectorAll("button, input")];
  parts.forEach(b => { b.disabled = true; }); $(status).textContent = text;
  try { await job(); } catch (e) { $(status).textContent = e.message || "That didn't work. Try again."; }
  finally { parts.forEach(b => { b.disabled = false; }); }
}

async function speakInto(input, status, button, then) {
  if (app.listening()) return app.stopListening();
  const old = button.textContent;
  button.textContent = "Stop"; button.classList.add("on");
  const text = await app.listen(t => { $(status).textContent = t; });
  button.textContent = old; button.classList.remove("on");
  if (text) { $(input).value = text; then(); }
}

/* Today's plan. */
let session = null, resting = null;
async function planToday() {
  const text = $("wish").value.trim();
  if (!text) return $("wish").focus();
  await working($("wishForm"), "wishNote", "Working out your sets…", async () => {
    const got = await send("api/session", { text, coach: app.lang(), sets: all().map(({ source: _, marks: __, ...s }) => s) });
    if (rule(got)) return;
    $("wishNote").textContent = got.why;
    session = got.steps.length ? { ...got, at: 0 } : null;
    showSession();
  });
}

function showSession() {
  const box = $("sessionBox"), bar = $("sessionBar");
  box.hidden = bar.hidden = !session; clearInterval(resting);
  if (!session) return;
  const lifts = [...new Set(session.steps.map(s => s.lift))];
  box.replaceChildren(make("h3", `About ${session.minutes} minutes`), Object.assign(make("ul"), { className: "rows" }));
  for (const lift of lifts) {
    const mine = session.steps.filter(s => s.lift === lift), li = make("li");
    li.append(make("strong", app.info.exercises[lift]), make("span", `${one(mine.length, "set")} of ${mine[0].reps}${mine[0].weight ? ` at ${mine[0].weight} kg` : ""}`));
    box.lastChild.append(li);
  }
  box.append(make("button", session.at ? "Carry on" : "Start this workout", { className: "main", type: "button", onclick: () => { ready(); close(); $("sessionBar").scrollIntoView({ block: "nearest" }); } }));
  showBar();
}

const step = () => session?.steps[session.at];
const label = s => `${app.info.exercises[s.lift]}, set ${s.set} of ${s.of}: ${one(s.reps, "rep")}${s.weight ? ` at ${s.weight} kg` : ""}`;
function ready() { const s = step(); if (s) app.setUp(s); }

function showBar(rest = 0) {
  const bar = $("sessionBar"), s = step();
  clearInterval(resting);
  const words = make("p"), done = make("progress", "", { max: session.steps.length, value: session.at });
  done.setAttribute("aria-label", "Sets done");
  bar.replaceChildren(words, done);
  if (!s) {
    words.append(make("strong", "Workout done."), ` ${one(session.steps.length, "set")}. Drink some water.`);
    bar.append(make("button", "See my progress", { type: "button", onclick: () => { session = null; showSession(); open("progress"); } }));
    return;
  }
  const time = make("span");
  words.append(make("strong", session.at ? "Next: " : "First: "), label(s), time);
  const other = s.lift !== app.lift();
  if (other) bar.append(make("button", `Switch to ${app.info.exercises[s.lift].toLowerCase()}`, { type: "button", onclick: () => { ready(); showBar(); } }));
  bar.append(make("button", "Skip this set", { type: "button", onclick: () => { session.at++; if (step() && step().lift === app.lift()) ready(); showBar(); } }),
    make("button", "Stop the workout", { type: "button", onclick: () => { session = null; showSession(); } }));
  if (rest) {
    const end = Date.now() + rest * 1000;
    const tick = () => { const left = Math.max(0, Math.round((end - Date.now()) / 1000)); time.textContent = left ? `. Rest ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : ". Rest over, go when you're ready."; if (!left) clearInterval(resting); };
    tick(); resting = setInterval(tick, 1000);
  }
}

/* Called after every set the coach has judged. */
export function setDone(set, fault) {
  if (session && step()?.lift === set.lift) {
    session.at++;
    if (step()?.lift === set.lift) app.setUp(step());
    showBar(session.rest);
  }
  latest = set;
  const mistake = fault && shows(set.lift, fault);
  $("after").replaceChildren(make("button", "Share this set", { type: "button", className: "plain", onclick: () => { open("progress"); $("cardBox").scrollIntoView({ block: "nearest" }); } }),
    ...(mistake ? [make("button", `Show me how to fix it: ${MISTAKES[set.lift][mistake].name.toLowerCase()}`, { type: "button", className: "plain", onclick: () => { picked = mistake; open("form"); $("tool-form").scrollIntoView({ block: "nearest" }); } })] : []));
  if (!$("tool-progress").hidden) showProgress();
}

/* The meal check. */
let meal = null;
async function checkMeal(body, json) {
  await working($("mealForm"), "mealNote", json ? "Adding it up…" : "Looking at your plate…", async () => {
    const got = await send(`api/meal?${new URLSearchParams({ eats: app.eats(), coach: app.lang() })}`, body, json);
    if (rule(got)) return;
    $("mealNote").textContent = got.missed.length ? `Not counted: ${got.missed.join(", ")}.` : ""; meal = got; showMeal();
    app.speak(got.sound, got.tip, got.language);
  });
}

/* Phone photos are several megabytes. This makes them smaller, and drops the place they were taken. */
async function photo(file) {
  if (!file) return;
  let small;
  try {
    const picture = await createImageBitmap(file), k = Math.min(1, 1024 / Math.max(picture.width, picture.height));
    const c = make("canvas"); c.width = Math.round(picture.width * k); c.height = Math.round(picture.height * k);
    c.getContext("2d").drawImage(picture, 0, 0, c.width, c.height);
    small = await new Promise(done => c.toBlob(done, "image/jpeg", .85));
  } catch { $("mealNote").textContent = "This browser can't open that photo. Try a JPG or PNG."; return; }
  await checkMeal(small, false);
}

/* 1.5 servings of "2 pieces" are "3 pieces". */
const served = ({ amount, serving }) => { const [, n, what] = /^(\d+) (.+)$/.exec(serving), many = Math.round(n * amount * 10) / 10; return `${many} ${/^(bowl|glass|cup|scoop|slice|egg|white|piece|plate|packet|can|teaspoon|tablespoon|serving|burger)$/.test(what) && many > 1 ? what.replace(/s$/, "se") + "s" : what}`; };
const sum = k => Math.round(meal.items.reduce((n, i) => n + i[k] * i.amount, 0));
function showMeal() {
  const box = $("mealBox");
  box.hidden = !meal;
  if (!meal) return;
  const big = make("p", "", { className: "big" });
  const count = () => { big.replaceChildren(make("strong", `${sum("protein")} g`), ` protein. ${sum("kcal")} kcal, ${sum("carbs")} g carbs, ${sum("fat")} g fat.`); };
  const list = make("ul", "", { className: "rows" });
  for (const i of meal.items) {
    const li = make("li"), much = make("span"), grams = make("span");
    const say = () => { much.textContent = served(i); grams.textContent = `${Math.round(i.protein * i.amount * 10) / 10} g`; };
    const change = by => { i.amount = Math.max(0, Math.round((i.amount + by) * 2) / 2); say(); count(); $("mealTip").hidden = true; };
    const button = (text, by, what) => { const b = make("button", text, { type: "button", onclick: () => change(by) }); b.setAttribute("aria-label", `${what} ${i.name}`); return b; };
    say();
    const name = make("strong", i.name[0].toUpperCase() + i.name.slice(1)); if (i.guess) name.append(make("small", " AI's guess"));
    const amount = make("span", "", { className: "amount" }); amount.append(button("−", -.5, "Less"), much, button("+", .5, "More"));
    li.append(name, amount, grams); list.append(li);
  }
  count();
  const tip = make("p", meal.tip, { id: "mealTip", lang: meal.language.slice(0, 2) });
  box.replaceChildren(big, tip, list, make("small", "Typical home servings. A real plate can be 20% more or less. Use − and + to match yours."));
}

/* Progress. */
let latest = null;
function showProgress() {
  const past = all(), goal = +app.keep.get("days goal") || 3, week = monday(Date.now()), days = daysIn(past, week), weeks = streak(past, goal);
  $("days").replaceChildren(..."Mon Tue Wed Thu Fri Sat Sun".split(" ").map((d, i) => { const li = make("li", d, { className: days.has(i) ? "on" : "" }); if (days.has(i)) li.append(make("span", " trained", { className: "unseen" })); return li; }));
  $("daysText").textContent = `${days.size} of ${goal} days this week. ${weeks ? `${one(weeks, "week")} in a row on target.` : days.size ? `${one(goal - days.size, "more day")} to reach your goal.` : "Your first set starts it."}`;
  $("daysGoal").value = goal;
  const best = Object.entries(records(past));
  $("best").replaceChildren(...best.map(([lift, s]) => { const li = make("li"); li.append(make("strong", app.info.exercises[lift]), make("span", s.weight ? `${s.weight} kg × ${s.done}` : one(s.done, "rep"))); return li; }));
  $("bestBox").hidden = !best.length;
  const set = latest || past.at(-1);
  $("cardBox").hidden = !set;
  if (set) drawCard(set, past);
}
let picture = null;
async function drawCard(set, past) {
  const top = records(past)[set.lift], record = top && top.done === set.done && top.weight === set.weight && past.filter(s => s.lift === set.lift).length > 1;
  const name = app.info.exercises[set.lift];
  picture = await card($("card"), set, name, record ? "My best so far" : "");
  $("card").setAttribute("aria-label", `${name}, ${set.weight ? `${set.weight} kg, ` : ""}${one(set.done, "rep")}, effort ${set.rpe} of 10`);
}
async function share(download) {
  if (!picture) return;
  const file = new File([picture], "agla-rep-set.png", { type: "image/png" });
  if (!download && navigator.canShare?.({ files: [file] })) { try { await navigator.share({ files: [file], text: "My set, coached by Agla Rep. https://agla-rep.onrender.com" }); } catch { /* they closed the menu */ } return; }
  const a = make("a", "", { href: URL.createObjectURL(picture), download: file.name });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* Show me how. */
let theStage = null, picked = "", loading = false;
async function showForm() {
  const lift = app.lift(), mistakes = MISTAKES[lift];
  if (!mistakes[picked]) picked = Object.keys(mistakes)[0];
  $("mistakes").replaceChildren(...Object.entries(mistakes).map(([k, m]) => { const b = make("button", m.name, { type: "button", onclick: () => { picked = k; showForm(); $("mistakes").querySelector("[aria-pressed=true]").focus(); } }); b.setAttribute("aria-pressed", k === picked); return b; }));
  $("rightText").textContent = mistakes[picked].right; $("wrongText").textContent = mistakes[picked].wrong;
  if (!theStage && !loading) {
    loading = true; $("formNote").textContent = "Loading the 3D figures…";
    try { theStage = (await import("./form3d.js")).stage($("figures")); $("formNote").textContent = ""; $("figures").parentElement.classList.add("up"); }
    catch { $("formNote").textContent = "This browser can't show 3D, but the two lines above still tell you what to change."; }
    finally { loading = false; }
    if (theStage && matchMedia("(prefers-reduced-motion: reduce)").matches) $("turnPlay").textContent = "Play";
  }
  if (!theStage || $("tool-form").hidden) return;
  theStage.show(app.lift(), picked);
  theStage.play($("turnPlay").textContent === "Pause");
}
export const lifted = () => { if (!$("tool-form").hidden) showForm(); if (session) showBar(); };

export function setUp(lent) {
  app = lent;
  for (const b of $("tools").children) b.onclick = () => open(b.getAttribute("aria-expanded") === "true" ? "" : b.dataset.open);
  $("wishForm").onsubmit = e => { e.preventDefault(); planToday(); };
  $("wishMic").onclick = () => speakInto("wish", "wishNote", $("wishMic"), planToday);
  for (const b of $("wishes").children) b.onclick = () => { $("wish").value = b.textContent; planToday(); };
  const eat = () => { const text = $("ate").value.trim(); if (text) checkMeal({ text }, true); else $("ate").focus(); };
  $("mealForm").onsubmit = e => { e.preventDefault(); eat(); };
  $("mealMic").onclick = () => speakInto("ate", "mealNote", $("mealMic"), eat);
  $("mealPhoto").onchange = e => { const f = e.target.files[0]; e.target.value = ""; photo(f); };
  $("daysGoal").onchange = () => { app.keep.set("days goal", $("daysGoal").value); showProgress(); };
  $("share").onclick = () => share(false); $("download").onclick = () => share(true);
  for (const b of $("views").querySelectorAll("[data-view]")) b.onclick = () => theStage?.view(b.dataset.view);
  $("turnPlay").onclick = () => { const on = $("turnPlay").textContent === "Play"; $("turnPlay").textContent = on ? "Pause" : "Play"; theStage?.play(on); };
}
