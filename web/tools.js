/* The tools above the camera: today's plan, a meal check, progress, and "Show me how". One is open at a time. */
import { MISTAKES, shows } from "./poses.js";
import { all, card, daysIn, monday, records, streak } from "./progress.js";
import { LESSONS } from "./lessons.js";
import { GREENS, MUSCLES, UNRANKED, WORKS, badgeArt, badges, bodyMap, fresh, rested, strong, trained } from "./badges.js";
import { TIERS, clean, known, medal, next, ranks, risen } from "./ranks.js";
import { face } from "./coaches.js";
import * as kit from "./kit.js";
import * as elders from "./parents.js";
import * as own from "./own.js";
import * as clipview from "./clipview.js";

const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
const one = (n, word) => `${n} ${n === 1 ? word : `${word}s`}`;
let app;          // what app.js lends: info, the current lift, the microphone, the voice, the notebook

export function open(name) {
  for (const b of $("tools").children) {
    const on = b.dataset.open === name;
    b.setAttribute("aria-expanded", on); $(`tool-${b.dataset.open}`).hidden = !on;
  }
  if (name && $(`tool-${name}`).getBoundingClientRect().top < 0) $(`tool-${name}`).scrollIntoView();      // on a phone the buttons are at the bottom of the screen
  if (name !== "form") theStage?.play(false);
  if (name === "progress") { showProgress(); clipview.show(); }
  if (name === "form") showForm(); else walk(false);
  if (name === "coach") { showCoaches(); fillOwn(); }
  if (name === "kit") showKit(all().filter(s => s.weight).at(-1));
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

/* Gym machines, the plate calculator and the made-up coach. Set up below. */
let showKit = () => {}, fillOwn = () => {};
async function explain(body, json) {
  await working($("machineForm"), "machineNote", json ? "Looking it up…" : "Looking at your photo…", async () => {
    const got = await send(`api/machine?${new URLSearchParams({ coach: app.lang() })}`, body, json);
    if (rule(got)) return;
    $("machineNote").textContent = ""; kit.showMachine(got);
    app.speak(got.sound, got.tip, got.language);
  });
}

/* An order said out loud: skip this set. */
export function skip() { if (!step()) return false; session.at++; if (step() && step().lift === app.lift()) ready(); showBar(); return true; }

/* Today's plan. */
let session = null, resting = null;
async function planToday() {
  const text = $("wish").value.trim();
  if (!text) return $("wish").focus();
  await working($("wishForm"), "wishNote", "Working out your sets…", async () => {
    const got = await send("api/session", { text, coach: app.lang(), sets: plain() });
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
  box.append(make("button", session.at ? "Carry on" : "Start this workout", { className: "main", type: "button", onclick: () => { ready(); close(); $("sessionBar").scrollIntoView({ block: "nearest" }); } }),
    make("button", "Start on the big screen", { className: "plain", type: "button", onclick: async () => { app.big.enter(); close(); await ready(); app.camera(); } }));
  showBar();
}

const plain = () => all().map(({ source: _, marks: __, felt: ___, ...s }) => s);
const clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const step = () => session?.steps[session.at];
const label = s => `${app.info.exercises[s.lift]}, set ${s.set} of ${s.of}: ${one(s.reps, "rep")}${s.weight ? ` at ${s.weight} kg` : ""}`;
const ready = async () => { const s = step(); if (s) await app.setUp(s); };

function showBar(rest = 0) {
  const bar = $("sessionBar"), s = step();
  clearInterval(resting); app.big.rest(""); app.big.next(s ? label(s) : "Workout done");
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
  bar.append(make("button", "Skip this set", { type: "button", onclick: skip }),
    make("button", "Stop the workout", { type: "button", onclick: () => { session = null; showSession(); } }));
  if (rest) {
    const end = Date.now() + rest * 1000;
    const tick = () => { const left = Math.max(0, Math.round((end - Date.now()) / 1000)); time.textContent = left ? `. Rest ${clock(left)}` : ". Rest over, go when you're ready."; app.big.rest(left ? `Rest ${clock(left)}` : "Go when you're ready"); if (!left) clearInterval(resting); };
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
  const past = all(), days = goal(), old = past.slice(0, -1), won = fresh(badges(old, days, undefined, me()), badges(past, days, undefined, me()));
  const mistake = fault && shows(set.lift, fault);
  const toRank = () => { open("progress"); $("strength").scrollIntoView({ block: "center" }); };
  $("after").replaceChildren(...risen(old, past, me()).map(r => make("button", `New rank: ${app.info.exercises[r.lift]} ${r.tier.name}, ${r.score}`, { type: "button", className: "plain won", onclick: toRank })),
    ...(!known(me()) && set.weight ? [make("button", "Get your strength rank for this set", { type: "button", className: "plain won", onclick: () => { toRank(); $("myKg").focus(); } })] : []),
    ...won.map(b => make("button", `New badge: ${b.name}${b.level ? ` ${b.face}` : ""}`, { type: "button", className: "plain won", onclick: () => { open("progress"); $("badges").scrollIntoView({ block: "center" }); } })),
    make("button", "Share this set", { type: "button", className: "plain", onclick: () => { open("progress"); $("cardBox").scrollIntoView({ block: "nearest" }); } }),
    ...(mistake ? [make("button", `Show me how to fix it: ${MISTAKES[set.lift][mistake].name.toLowerCase()}`, { type: "button", className: "plain", onclick: () => { picked = mistake; open("form"); $("tool-form").scrollIntoView({ block: "nearest" }); } })] : []));
  mine();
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
async function photo(file, note = "mealNote", then = checkMeal) {
  if (!file) return;
  let small;
  try {
    const picture = await createImageBitmap(file), k = Math.min(1, 1024 / Math.max(picture.width, picture.height));
    const c = make("canvas"); c.width = Math.round(picture.width * k); c.height = Math.round(picture.height * k);
    c.getContext("2d").drawImage(picture, 0, 0, c.width, c.height);
    small = await new Promise(done => c.toBlob(done, "image/jpeg", .85));
  } catch { $(note).textContent = "This browser can't open that photo. Try a JPG or PNG."; return; }
  await then(small, false);
}

/* 1.5 servings of "2 pieces" are "3 pieces". */
const served = ({ amount, serving }) => { const [, n, what] = /^(\d+) (.+)$/.exec(serving), many = Math.round(n * amount * 10) / 10; return `${many} ${/^(bowl|glass|cup|scoop|slice|egg|white|piece|plate|packet|can|teaspoon|tablespoon|serving|burger)$/.test(what) && many > 1 ? what.replace(/s$/, "se") + "s" : what}`; };
const sum = k => Math.round(meal.items.reduce((n, i) => n + i[k] * i.amount, 0));
function showMeal() {
  const box = $("mealBox");
  box.hidden = !meal;
  if (!meal) return;
  const big = make("p", "", { className: "big" });
  const whole = make("ul", "", { className: "nutrients" }), split = make("div", "", { className: "split" }), key = make("p", "", { className: "fine" });
  const count = () => {
    big.replaceChildren(make("strong", `${sum("protein")} g`), " protein in this meal");
    whole.replaceChildren(...[["kcal", "Energy", " kcal"], ["protein", "Protein", " g"], ["carbs", "Carbs", " g"], ["fat", "Fat", " g"], ["fibre", "Fibre", " g"]].map(([k, name, unit]) => { const li = make("li", "", { className: k }); li.append(make("span", name), make("strong", `${sum(k)}${unit}`)); return li; }));
    const from = { protein: sum("protein") * 4, carbs: sum("carbs") * 4, fat: sum("fat") * 9 }, energy = from.protein + from.carbs + from.fat;      // kcal in a gram of each
    split.hidden = key.hidden = !energy;
    const share = Object.entries(from).map(([k, v]) => [k, Math.round(v / (energy || 1) * 100)]);
    if (energy) { const most = share.reduce((a, b) => b[1] > a[1] ? b : a); most[1] += 100 - share.reduce((n, s) => n + s[1], 0); }      // rounding must not make it 101%
    split.replaceChildren(...share.map(([k, n]) => { const part = make("i", "", { className: k }); part.style.flexGrow = n; return part; }));
    key.textContent = `Where the energy comes from: ${share.map(([k, n]) => `${n}% ${k}`).join(", ")}.`;
  };
  const list = make("ul", "", { className: "rows" });
  for (const i of meal.items) {
    const li = make("li"), much = make("span"), grams = make("span"), rest = make("small");
    const say = () => { much.textContent = served(i); grams.textContent = `${Math.round(i.protein * i.amount * 10) / 10} g`; const of = k => Math.round(i[k] * i.amount); rest.textContent = `${of("kcal")} kcal, ${of("carbs")} g carbs, ${of("fat")} g fat, ${of("fibre")} g fibre`; };
    const change = by => { i.amount = Math.max(0, Math.round((i.amount + by) * 2) / 2); say(); count(); $("mealTip").hidden = true; };
    const button = (text, by, what) => { const b = make("button", text, { type: "button", onclick: () => change(by) }); b.setAttribute("aria-label", `${what} ${i.name}`); return b; };
    say();
    const name = make("strong", i.name[0].toUpperCase() + i.name.slice(1)); if (i.guess) name.append(make("small", " AI's guess"));
    const amount = make("span", "", { className: "amount" }); amount.append(button("−", -.5, "Less"), much, button("+", .5, "More"));
    name.append(rest); li.append(name, amount, grams); list.append(li);
  }
  count();
  const tip = make("p", meal.tip, { id: "mealTip", lang: meal.language.slice(0, 2) });
  split.setAttribute("aria-hidden", "true");
  box.replaceChildren(big, whole, split, key, tip, make("h3", "Each food, with its protein"), list, make("small", "Typical home servings. A real plate can be 20% more or less. Use − and + to match yours."));
}

/* Progress. */
let latest = null;
const me = () => ({ kg: +app.keep.get("my kg") || 0, with: app.keep.get("my group") || "" });
const ago = n => n === undefined ? "" : n === 0 ? "today" : n === 1 ? "yesterday" : `${n} days ago`;
const lower = lift => app.info.exercises[lift].toLowerCase();
/* The ranks as plain numbers, for the coach to talk about. */
export const strength = () => Object.fromEntries(Object.entries(ranks(all(), me()).lifts).map(([l, r]) => [l, { score: r.score, weight: r.set.weight || 0, reps: r.reps }]));

/* Every tier with its colour. The ones on the body stand out. */
function tierKey(box, by, ever) {
  const have = new Set(Object.values(by)), bit = (colour, text, on) => { const s = make("span", "", { className: on ? "on" : "" }), dot = make("i"); dot.style.background = colour; s.append(dot, text); return s; };
  box.replaceChildren(...TIERS.map(t => bit(t.colour, t.name, have.has(t))), ...(Object.keys(MUSCLES).some(m => ever[m] && !by[m]) ? [bit(UNRANKED, "Trained, no rank yet", true)] : []));
}

/* The panel under the camera. */
export function mine() {
  const past = all(), sum = trained(past), done = Object.keys(sum).filter(m => sum[m] >= 1).map(m => MUSCLES[m].toLowerCase()), r = ranks(past, me());
  const ever = trained(past, undefined, true), by = strong(r.lifts);
  $("mineMap").innerHTML = bodyMap(ever, "", by, sum);
  tierKey($("mineKey"), by, ever);
  $("mineText").textContent = done.length ? `Trained this week: ${done.join(", ")}.` : past.length ? `Nothing yet since Monday. Your last set was ${ago(Math.min(...Object.values(rested(past))))}.` : "Train, and each muscle lights up in the colour of its rank.";
  const bare = past.length && !known(me()); $("mineOpen").textContent = bare ? "Add my body weight to get ranks" : "See muscles, ranks and badges"; $("mineHint").hidden = !done.length;
  $("mineRanks").replaceChildren(...(r.tier ? [["Overall", r], ...Object.entries(r.lifts).map(([l, x]) => [app.info.exercises[l], x])] : []).map(([name, x]) => { const li = make("li"); li.innerHTML = medal(x.tier); li.append(make("strong", x.tier.name), make("small", name)); return li; }));
}

let map = "rank";
function showMuscles(past, r) {
  const ever = map === "ever", sum = trained(past, undefined, ever), days = rested(past), by = strong(r.lifts), week = trained(past);
  for (const b of $("mapViews").children) b.setAttribute("aria-pressed", b.dataset.map === map);
  $("bodyMap").innerHTML = map === "rank" ? bodyMap(trained(past, undefined, true), "", by, week) : bodyMap(sum, ever ? "since you started" : "this week");
  $("muscles").replaceChildren(...Object.entries(MUSCLES).map(([m, name]) => {
    const on = map === "rank" ? by[m] : sum[m], li = make("li", "", { className: on ? "" : "none" }), words = make("strong", name);
    if (days[m] !== undefined) words.append(make("small", ` ${ago(days[m])}`));
    li.append(words, make("span", map === "rank" ? by[m]?.name || "no rank yet" : !sum[m] ? "not yet" : sum[m] < 1 ? "helped" : one(sum[m], "set")));
    return li;
  }));
  $("mapHint").hidden = map !== "rank" || !Object.values(week).some(Boolean);
  if (map === "rank") tierKey($("mapKey"), by, trained(past, undefined, true));
  else $("mapKey").replaceChildren(...GREENS.map(([c, text]) => { const s = make("span", "", { className: "on" }), dot = make("i"); dot.style.background = c; s.append(dot, text); return s; }));
  // The first lift whose main muscles have had nothing this week, if they've also had two days off.
  const lift = Object.keys(WORKS).find(l => Object.entries(WORKS[l]).every(([m, k]) => k < 1 || !week[m] && (days[m] ?? 9) >= 2));
  const names = lift && Object.keys(WORKS[lift]).filter(m => WORKS[lift][m] === 1).map(m => MUSCLES[m].toLowerCase()).join(" and "), last = lift && past.findLast(s => s.lift === lift);
  $("mapNext").replaceChildren(...(lift ? [`Not trained this week: ${names}. `, make("button", `Set up ${lower(lift)}`, { type: "button", className: "link", onclick: () => { app.setUp({ lift, reps: last?.target || 8, weight: last?.weight || 0 }); close(); $("setup").scrollIntoView({ block: "nearest" }); } })] : [past.length ? "Every main muscle group has had work this week, or is still resting." : ""]));
}

function showRanks(r) {
  const mine = me(), ready = known(mine);
  if (document.activeElement !== $("myKg")) $("myKg").value = mine.kg || "";
  $("myWith").value = mine.with;
  const box = $("overall");
  box.innerHTML = medal(r.tier);
  const words = make("div"), up = r.tier && TIERS[r.tier.n];
  words.append(make("strong", r.tier ? r.tier.name : "No rank yet"), make("p", !ready ? "Add your body weight and who to compare with. Your past sets are then ranked." : !r.tier ? "Do a set on camera with the weight filled in." : `${r.score} of 1000 overall. ${up ? `${up.from - r.score} to ${up.name}.` : ""}${Object.keys(r.lifts).length < 3 ? " Ranking three lifts raises it." : ""}`));
  if (r.tier) { const bar = make("progress", "", { max: 1, value: up ? (r.score - r.tier.from) / (up.from - r.tier.from) : 1 }); bar.setAttribute("aria-label", up ? `Progress to ${up.name}` : "Top rank"); words.append(bar); }
  box.append(words);
  $("ranks").replaceChildren(...(ready ? Object.keys(WORKS) : []).map(l => {
    const x = r.lifts[l], li = make("li"), text = make("div");
    li.innerHTML = medal(x?.tier);
    text.append(make("strong", app.info.exercises[l]), make("p", x ? `${x.tier.name}, ${x.score}. ${x.set.weight ? `${x.set.weight} kg, ${one(clean(x.set), "clean rep")}${x.reps > clean(x.set) ? ` and ${x.reps - clean(x.set)} left` : ""}. Best single about ${Math.round(x.single)} kg.` : `${one(x.reps, "clean rep")} with no weight.`}` : l === "squat" ? "Not ranked yet." : `Not ranked yet. Fill in the weight before your set.${l === "curl" ? " With dumbbells, add both together." : ""}`));
    if (x) text.append(make("small", next(l, x, mine)));
    li.append(text); return li;
  }));
  $("ladder").replaceChildren(...TIERS.map((t, i) => { const on = r.tier === t, li = make("li", "", { className: on ? "on" : "" }); li.innerHTML = medal(t); li.append(make("strong", t.name), make("small", TIERS[i + 1] ? `${t.from}–${TIERS[i + 1].from - 1}` : `${t.from}+`)); if (on) li.setAttribute("aria-current", "true"); return li; }));
}
const goal = () => +app.keep.get("days goal") || 3;
function showProgress() {
  const past = all(), aim = goal(), week = monday(Date.now()), days = daysIn(past, week), weeks = streak(past, aim);
  $("days").replaceChildren(..."Mon Tue Wed Thu Fri Sat Sun".split(" ").map((d, i) => { const li = make("li", d, { className: days.has(i) ? "on" : "" }); if (days.has(i)) li.append(make("span", " trained", { className: "unseen" })); return li; }));
  $("daysText").textContent = `${days.size} of ${aim} days this week. ${weeks ? `${one(weeks, "week")} in a row on target.` : days.size ? `${one(aim - days.size, "more day")} to reach your goal.` : "Your first set starts it."}`;
  $("daysGoal").value = aim;
  const r = ranks(past, me());
  showMuscles(past, r); showRanks(r);
  $("badges").replaceChildren(...badges(past, aim, undefined, me()).map(b => { const li = make("li", "", { className: b.earned ? "won" : "" }); li.innerHTML = badgeArt(b); li.append(make("strong", b.name), make("small", b.how), make("span", b.earned ? "Earned" : "Not earned yet", { className: "unseen" })); return li; }));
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
  const name = app.info.exercises[set.lift], mark = ranks(past, me()).lifts[set.lift];
  picture = await card($("card"), set, name, [record ? "My best so far" : "", mark?.set.source === set.source ? `Strength rank: ${mark.tier.name}, ${mark.score}` : ""].filter(Boolean).join(". "));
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
  showLesson(lift);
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
  if (!walking) theStage.play($("turnPlay").textContent === "Pause");
}

/* The lesson beside the figures. Tapping a step holds both figures at that moment. */
let walking = null, taught = "";
function showLesson(lift) {
  if (taught === lift && $("lesson").firstChild) return;
  walk(false); taught = lift;
  const l = LESSONS[lift], list = (items, tag = "ul") => { const e = make(tag); e.append(...items); return e; };
  $("lesson").replaceChildren(make("h2", `How to ${{ squat: "squat", press: "shoulder press", bench: "bench press", curl: "bicep curl" }[lift]}`), make("p", l.muscles), make("h3", "Get ready"), list(l.ready.map(t => make("li", t))),
    make("h3", "Do one rep"), list(l.steps.map((s, i) => { const li = make("li"); li.append(make("button", s.text, { type: "button", onclick: () => { walk(false); hold(i); } })); return li; }), "ol"),
    make("button", "Walk me through it", { type: "button", className: "main", id: "walk", onclick: () => walk(!walking) }), make("p", l.stop, { className: "fine" }));
}
function hold(i) {
  $("lesson").querySelectorAll("ol button").forEach((b, n) => b.setAttribute("aria-pressed", n === i));
  if (i === null) return;
  theStage?.hold(LESSONS[taught].steps[i].at); $("turnPlay").textContent = "Play";
}
function walk(on) {
  clearInterval(walking); walking = null;
  if ($("walk")) $("walk").textContent = on ? "Stop" : "Walk me through it";
  if (!on) return taught && hold(null);
  let i = 0;
  hold(0);
  walking = setInterval(() => { i++; if (i < LESSONS[taught].steps.length) return hold(i); walk(false); $("turnPlay").textContent = "Pause"; theStage?.play(true); }, 3500);
}

/* Who the coach is. */
function showCoaches() {
  const l = ["hi-IN", "en-IN"].includes(app.lang()) || app.coach() === "own" ? app.lang() : "hi-IN";
  $("coachNote").textContent = l === app.lang() ? "What to fix and every safety line stay the same, whoever you pick." : "These characters speak in Hindi and English. In your language, each of them uses the usual lines.";
  $("people").replaceChildren(...Object.entries(app.info.people).map(([id, p]) => {
    const li = make("li", "", { className: id === app.coach() ? "on" : "" }), words = make("div"), row = make("div", "", { className: "row" });
    li.innerHTML = face(id);
    words.append(make("strong", p.name), make("p", p.about));
    const pick = make("button", id === app.coach() ? "Your coach" : "Choose", { type: "button", onclick: () => { app.pickCoach(id); showCoaches(); $("people").querySelector("[aria-pressed=true]").focus(); } });
    pick.setAttribute("aria-pressed", id === app.coach());
    const hear = make("button", "Hear me", { type: "button", onclick: async () => { hear.disabled = true; try { await app.hear(id, id === "own" ? app.lang() : l); } finally { hear.disabled = false; } } });
    hear.setAttribute("aria-label", `Hear ${p.name}`);
    row.append(pick, hear); words.append(row); li.append(words);
    return li;
  }));
}
export const lifted = () => { if (!$("tool-form").hidden) showForm(); if (session) showBar(); };

export function setUp(lent) {
  clipview.setUp(lent);
  app = lent;
  for (const b of $("tools").children) b.onclick = () => open(b.getAttribute("aria-expanded") === "true" ? "" : b.dataset.open);
  $("wishForm").onsubmit = e => { e.preventDefault(); planToday(); };
  $("wishMic").onclick = () => speakInto("wish", "wishNote", $("wishMic"), planToday);
  for (const b of $("wishes").children) b.onclick = () => { $("wish").value = b.textContent; planToday(); };
  const eat = () => { const text = $("ate").value.trim(); if (text) checkMeal({ text }, true); else $("ate").focus(); };
  $("mealForm").onsubmit = e => { e.preventDefault(); eat(); };
  $("mealMic").onclick = () => speakInto("ate", "mealNote", $("mealMic"), eat);
  $("mealPhoto").onchange = e => { const f = e.target.files[0]; e.target.value = ""; photo(f); };
  const machine = () => { const text = $("machine").value.trim(); if (text) explain({ text }, true); else $("machine").focus(); };
  $("machineForm").onsubmit = e => { e.preventDefault(); machine(); };
  $("machineMic").onclick = () => speakInto("machine", "machineNote", $("machineMic"), machine);
  $("machinePhoto").onchange = e => { const f = e.target.files[0]; e.target.value = ""; photo(f, "machineNote", explain); };
  for (const b of $("machineIdeas").children) b.onclick = () => { $("machine").value = b.textContent; machine(); };
  showKit = kit.setUpPlates(kg => { $("weight").value = kg; $("weight").dispatchEvent(new Event("change")); close(); $("setup").scrollIntoView({ block: "nearest" }); });
  elders.setUp(app); fillOwn = own.setUp(showCoaches);
  $("hearWeek").onclick = async () => {
    const b = $("hearWeek"); b.disabled = true;
    try { const got = await send("api/hear-week", { coach: app.lang(), sets: plain() }); $("weekText").textContent = got.text; $("weekText").lang = got.language.slice(0, 2); await app.speak(got.sound, got.text, got.language); }
    catch (e) { $("weekText").textContent = e.message; } finally { b.disabled = false; }
  };
  $("daysGoal").onchange = () => { app.keep.set("days goal", $("daysGoal").value); showProgress(); };
  const size = () => { const kg = +$("myKg").value; app.keep.set("my kg", kg >= 30 && kg <= 250 ? kg : ""); app.keep.set("my group", $("myWith").value); showProgress(); mine(); };
  $("myKg").onchange = $("myWith").onchange = size;
  for (const b of $("mapViews").children) b.onclick = () => { map = b.dataset.map; showProgress(); };
  $("mineOpen").onclick = () => { open("progress"); const bare = !known(me()) && all().length; $(bare ? "strength" : "musclesBox").scrollIntoView({ block: "start" }); if (bare) $("myKg").focus(); };
  $("share").onclick = () => share(false); $("download").onclick = () => share(true);
  for (const b of $("views").querySelectorAll("[data-view]")) b.onclick = () => theStage?.view(b.dataset.view);
  $("turnPlay").onclick = () => { walk(false); const on = $("turnPlay").textContent === "Play"; $("turnPlay").textContent = on ? "Pause" : "Play"; theStage?.play(on); };
}
