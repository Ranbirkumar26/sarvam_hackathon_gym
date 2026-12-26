import { preload, say, silence, wake } from "./sound.js";
import { before, forget, remember, sets } from "./history.js";

const $ = id => document.getElementById(id);
const video = $("video"), overlay = $("overlay"), pen = overlay.getContext("2d");
// MediaPipe's numbers for the twelve joints, in the order the server expects.
const JOINTS = [11, 12, 23, 24, 25, 26, 27, 28, 13, 14, 15, 16];
const [LS, RS, LH, RH, LK, RK, LA, RA, LE, RE, LW, RW] = JOINTS.keys();
const TORSO = [[LS, RS], [LH, RH], [LS, LH], [RS, RH]];
const LEGS = [[LH, LK], [RH, RK], [LK, LA], [RK, RA]];
const ARMS = [[LS, LE], [RS, RE], [LE, LW], [RE, RW]];
const LIFTS = {
  squat: {
    pick: "Choose a squat video", film: "Film from the side to check depth and back. Film from the front, feet in frame, to check knees.",
    lost: "I can't see your shoulders, hips and knees. Step back so they're all in frame.",
    none: ["No squats found.", "Use a video where shoulders, hips and knees stay in frame, and you stand up fully between reps."],
    gauge: { top: "Standing", bottom: "Deep", from: 1.05, to: -.6, good: [.18, -.6], line: 0, name: ["Knee", "height"] },
  },
  press: {
    pick: "Choose a shoulder press video", film: "Film from the front to check both arms. Film from the side to check your back.",
    lost: "I can't see your shoulders, elbows and hands. Keep them in frame, even at the top.",
    none: ["No shoulder presses found.", "Use a video where shoulders, elbows and hands stay in frame, and start with your hands at your shoulders."],
    gauge: { top: "Overhead", bottom: "Shoulders", from: 1.1, to: -.1, good: [1.1, .8], line: .53, name: ["Elbows", "level"] },
  },
  bench: {
    pick: "Choose a bench press video", film: "Film from your feet, at bench height, to check both arms. From the side works only if no plate hides your arms.",
    lost: "I can't see your shoulders, elbows and hands. Film from your feet or your side, not from behind your head.",
    none: ["No bench presses found.", "Film from your feet or your side at bench height, with elbows and hands in frame at the top and the bottom."],
    gauge: { top: "Arms straight", bottom: "Chest", from: 1.1, to: -.1, good: [.53, -.1], line: .53, name: ["Elbows", "level"] },
  },
};
const COLOUR = { fix: "#c22f25", good: "#17794a", blue: "#1c4e9d", yellow: "#f3b90c" };

let info, lift = "squat", lang = "en-IN", pose, latest = null, socket, reps = [], url = null;
let run = 0;            // goes up on every restart, so late answers from the last run are ignored
let held = false, stopped = false, tracked = 0;   // held: the page paused the video. stopped: the person did.
let busy = false, waiting = 0, ended = false, flash = null, unseenSince = null, viewShown = "", lookedAgain = 0, relook = false;
let hiddenNote = false, verdict = null, effort = null, opened = null;
let source = "";         // tells one video from another, so replaying a set isn't a new one

const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage is off */ } } };
const note = (text = "", bad = false) => { $("note").textContent = text; $("note").classList.toggle("bad", bad); };

function call(say, why, mood = "", words = "en") {
  $("call").className = `call ${mood}${say.length > 42 ? " long" : ""}`;
  void $("call").offsetWidth; $("call").classList.add("now");   // restarts the shout
  $("ask").hidden = true; $("effort").hidden = true;
  $("say").textContent = say; $("why").textContent = why;
  $("say").lang = $("why").lang = words;
}

/* Every line this set can need is fetched before it starts, so speaking is instant. */
async function loadVoice() {
  if (!info.voice) return "Using this browser's voice. Add a Sarvam key to .env for the real coach.";
  const problem = await preload(info, lang, info.clips[lift][$("level").value],
    (n, all) => { if ($("go").disabled && !$("go").hidden) $("why").textContent = `Preparing the coach's voice: ${n} of ${all}. This is quick next time.`; });
  return problem && `${problem} Using this browser's voice for missing lines.`;
}
const speak = (cue, after = false) => say(info, lang, cue.clips, after);

function showEffort(cue) {
  effort = cue.rpe;
  $("effort").hidden = false; $("effort").className = `effort ${cue.zone}`;
  $("rpe").textContent = `Effort about ${cue.rpe} of 10`;
  $("rpebar").style.width = `${cue.rpe * 10}%`;
}

/* Body tracking runs here, in the browser. */
async function loadPose() {
  if (pose) return;
  const p = new Pose({ locateFile: f => `vendor/pose/${f}` });
  p.setOptions({ modelComplexity: 1, smoothLandmarks: true, minDetectionConfidence: .5, minTrackingConfidence: .5 });
  p.onResults(r => { latest = r.poseLandmarks || null; });
  await p.initialize();
  pose = p;
}

const weight = () => +$("weight").value || 0;

/* Suggests a target from the last set of this exercise at this weight. */
async function suggest() {
  const past = before(lift, weight(), source);
  $("forget").hidden = !sets().length;
  try {
    const { target: t, why } = await (await fetch(`api/plan?${new URLSearchParams({ past })}`)).json();
    $("plan").textContent = why || "";
    if (past && !$("target").disabled) $("target").value = t;
  } catch { $("plan").textContent = ""; }
}

async function choose(file, name) {
  stop();
  if (url) URL.revokeObjectURL(url);
  url = file instanceof Blob ? URL.createObjectURL(file) : null;
  source = file instanceof Blob ? `${file.name} ${file.size} ${file.lastModified}` : file;
  suggest();
  $("drop").hidden = true; $("sample").hidden = true;
  video.hidden = false; overlay.hidden = false; $("go").hidden = false; $("controls").hidden = true;
  $("go").disabled = true; $("go").textContent = "Getting ready…";
  call(name, "Loading the body tracker and the coach's voice.");
  note();
  try {
    const ready = new Promise((yes, no) => {
      video.onloadeddata = yes;
      video.onerror = () => no(new Error("This browser can't play that video. Export it as MP4 (H.264) and try again."));
    });
    video.src = url || file;
    await ready;
    if (!video.videoWidth) throw new Error("That file has no picture. Choose a video.");
    wake();
    const [, voice] = await Promise.all([loadPose(), loadVoice()]);
    latest = null; pose.reset();
    await pose.send({ image: video });   // the first frame is slow, so get it over with now
    draw(joints());
    if (voice) note(voice);
    call("Ready.", "Turn your sound on. The coach speaks at the end of every rep.");
    $("go").disabled = false; $("go").textContent = "Start the set"; $("go").focus();
  } catch (e) {
    note(e.message || "The body tracker didn't load. Reload the page.", true);
    reset();
  }
}

function reset() {
  stop();
  video.removeAttribute("src"); video.load();
  video.hidden = overlay.hidden = $("go").hidden = $("controls").hidden = true;
  $("drop").hidden = false; $("pick").textContent = LIFTS[lift].pick; $("sample").hidden = !info.sample || lift !== "squat"; $("file").value = "";
  reps = []; $("reps").replaceChildren(); $("checks").replaceChildren(); viewShown = ""; gauge(null);
  call("Every rep gets a call before the next one starts.",
       LIFTS[lift].film);
}

function stop(keepTalking = false) {
  run++;
  video.pause();
  if (socket) { socket.onclose = null; socket.close(); socket = null; }
  if (!keepTalking) silence();
  $("target").disabled = $("level").disabled = $("weight").disabled = false;
}

async function start() {
  stop();
  const mine = run;
  reps = []; ended = false; waiting = 0; flash = null; unseenSince = null; viewShown = ""; lookedAgain = 0; relook = false;
  verdict = null; effort = null; hiddenNote = false;
  $("reps").replaceChildren(); $("checks").replaceChildren(); gauge(null);
  $("target").disabled = $("level").disabled = $("weight").disabled = true;
  $("go").hidden = true; $("controls").hidden = false; $("pause").textContent = "Pause"; $("pause").disabled = false;
  call("Watching.", "The first call comes when you finish your first rep.");
  wake();
  video.currentTime = 0; pace.t = null;
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/live?${new URLSearchParams({ exercise: lift, target: target(), level: $("level").value, adjust: store.get(`effort ${lift}`) || 0,
    past: before(lift, weight(), source) })}`);
  socket = ws;
  const greeting = new Promise(done => { opened = done; });
  ws.onmessage = m => { if (mine === run) answer(JSON.parse(m.data)); };
  ws.onclose = () => { if (mine === run) { stop(); $("pause").disabled = true; note("Lost the connection to the coach. Check that the app is still running, then start over.", true); } };
  await new Promise(open => { ws.onopen = open; });
  if (mine !== run) return;
  // Finding the body takes much longer than following it. Do that before the video moves, then time a few frames
  // to choose a speed this computer can keep up with from the first rep.
  if (video.seeking) await new Promise(done => video.addEventListener("seeked", done, { once: true }));
  pose.reset(); latest = null;
  let took = 0;
  for (let i = 0; i < 4; i++) {
    const began = performance.now();
    await pose.send({ image: video });
    if (mine !== run) return;
    if (i) took = Math.max(took, performance.now() - began);
  }
  video.playbackRate = Math.max(.1, Math.min(1, 1000 / took / 18));
  // The coach speaks first, then the set starts.
  const { opening } = await greeting;
  if (mine !== run) return;
  call(opening.say[lang], "", opening.mood, lang.slice(0, 2));
  await Promise.race([speak(opening), new Promise(done => setTimeout(done, 9000))]);
  if (mine !== run) return;
  held = stopped = false; tracked = 0;
  await video.play();
  next(mine);
}

const onFrame = video.requestVideoFrameCallback
  ? f => video.requestVideoFrameCallback((_, meta) => f(meta.mediaTime))
  : f => requestAnimationFrame(() => f(video.currentTime));

function next(mine) {
  onFrame(async t => {
    if (mine !== run) return;
    next(mine);
    if (busy) {          // still on the last frame: skip this one, but never let the video run far ahead
      if (t - tracked > .15 && !video.paused) { held = true; video.pause(); }
      return;
    }
    busy = true; tracked = t;
    try {
      if (relook) { relook = false; held = true; video.pause(); pose.reset(); }
      await pose.send({ image: video });
      if (mine !== run) return;
      const p = joints();
      draw(p);
      if (socket?.readyState === 1) {
        waiting++;
        socket.send(JSON.stringify({ t, p: p && p.flatMap(j => [j.x * video.videoWidth / video.videoHeight, j.y, j.v]).map(n => +n.toFixed(4)) }));
      }
      keepUp(t);
    } finally {
      busy = false;
      if (held && mine === run) { held = false; if (!stopped && !video.ended) video.play().catch(() => {}); }
    }
  });
}

/* A slow computer would miss parts of a rep, so slow the video instead. */
const pace = { t: null, n: 0 };
function keepUp(t) {
  $("progress").value = t / video.duration || 0;
  if (pace.t === null || t < pace.t) { pace.t = t; pace.n = 0; return; }
  pace.n++;
  if (t - pace.t < .8) return;
  const perSecond = pace.n / (t - pace.t);
  if (perSecond < 14 && video.playbackRate > .1) {
    video.playbackRate = Math.max(.1, video.playbackRate * Math.max(.3, perSecond / 18));
    note(`Playing at ${video.playbackRate.toFixed(1)}× so this computer can track every rep.`);
  }
  pace.t = t; pace.n = 0;
}

const joints = () => latest && JOINTS.map(i => ({ x: latest[i].x, y: latest[i].y, v: latest[i].visibility }));

function answer(m) {
  if (m.opening) return opened(m);
  waiting--;
  if (m.phase === "finding" && !ended) {
    unseenSince ??= m.t;
    if (m.t - unseenSince > 2) note(LIFTS[lift].lost, true);
    // The tracker can lock on to something that isn't a body and stay there. Make it look again.
    if (m.t - lookedAgain > 2) { lookedAgain = m.t; if (m.t - unseenSince > 2) relook = true; }
  } else if (unseenSince !== null) { unseenSince = null; if ($("note").classList.contains("bad")) note(); }
  if (m.hidden && !hiddenNote) { hiddenNote = true; note("Plates are hiding your arms, so some reps can't be read. Film from your feet or a front corner.", true); }
  if (m.view) checks(m);
  gauge(m.depth);
  if (m.grind) { speak(m.grind); call(m.grind.say[lang], "", "hype", lang.slice(0, 2)); showEffort(m.grind); }
  if (m.rep) finish(m.rep);
  if ("verdict" in m) verdict = m.verdict;
  if (ended && !waiting) summary();
}

function finish(rep) {
  const { cue } = rep;
  speak(cue);
  rep.lag = Math.max(0, video.currentTime - rep.end) / video.playbackRate;
  reps.push(rep);
  call(cue.say[lang], cue.why[lang], cue.mood, lang.slice(0, 2));
  showEffort(cue);
  flash = cue.issue && { issue: cue.issue, until: performance.now() + 1200 };
  const li = document.createElement("li");
  li.className = cue.issue ? "bad" : "";
  const n = document.createElement("span"), what = document.createElement("strong"), why = document.createElement("small");
  n.className = "n"; n.textContent = rep.counted ? rep.number : "–";
  what.textContent = cue.mood === "count" && rep.sure ? info.lines.clean[lang] : cue.say[lang];
  what.lang = why.lang = lang.slice(0, 2);
  why.textContent = `${cue.why[lang]} Effort ${cue.rpe}. Called after ${rep.lag.toFixed(1)} s.`;
  li.append(n, what, why);
  $("reps").prepend(li);
}

function checks({ view, checks: c }) {
  const key = view + JSON.stringify(c);
  if (key === viewShown) return;
  viewShown = key;
  const on = "checking";
  const items = lift === "squat"
    ? [["Depth", true, on], ["Speed", true, on],
      ["Back", c.back, c.back ? on : "film from the side"],
      ["Knees", c.knees, c.knees ? on : view === "front" ? "get your feet in frame" : "film from the front"]]
    : [["Range", true, on], ["Speed", true, on], ["Straight arms", true, on],
      ["Both arms", c.even, c.even ? on : lift === "bench" ? "film from your feet" : "film from the front"],
      ...(lift === "press" ? [["Back", c.back, c.back ? on : "film from the side"]] : [])];
  $("checks").replaceChildren(...items.map(([name, on, text]) => {
    const li = document.createElement("li"), b = document.createElement("b");
    b.textContent = name; li.append(b, ` ${text}`); li.className = on ? "" : "off";
    return li;
  }));
}

const target = () => Math.max(1, Math.min(50, Math.round(+$("target").value) || 8));

function summary() {
  ended = false;
  stop(true);
  $("pause").disabled = true; $("progress").value = 1;
  if (!reps.length || !verdict) return call(...LIFTS[lift].none);
  const count = {};
  for (const r of reps) if (r.cue.issue) count[r.cue.issue] = (count[r.cue.issue] || 0) + 1;
  const [worst] = Object.entries(count).sort((a, b) => b[1] - a[1]);
  const last = worst && reps.findLast(r => r.cue.issue === worst[0]);
  const clean = reps.filter(r => r.counted && r.sure && !r.cue.issue).length;
  remember({ lift, weight: weight(), source, done: verdict.done, bad: verdict.bad, target: target(), rpe: verdict.rpe });
  if (!verdict.silent) speak(verdict, true);
  call(verdict.say[lang], verdict.why[lang], verdict.mood, lang.slice(0, 2));
  showEffort(verdict);
  note(`${clean} clean.${last ? ` Most common fault: ${last.cue.why[lang]} (${worst[1]} ${worst[1] === 1 ? "time" : "times"})` : ""}`);
  $("asked").textContent = "How hard did that feel? 10 means you had no rep left.";
  $("feel").hidden = false; $("ask").hidden = false;
}

/* The lifter's own answer corrects the estimate, a bit at a time, for this exercise. */
function felt(n) {
  const old = +store.get(`effort ${lift}`) || 0, off = n - effort;
  const now = Math.max(-3, Math.min(3, old + off / 2));
  store.set(`effort ${lift}`, now.toFixed(2));
  remember({ lift, weight: weight(), source, rpe: n });
  $("feel").hidden = true;
  $("asked").textContent = Math.abs(off) < 1 ? `Got it. I had ${effort}, so I'm reading you well.`
    : `Got it. I had ${effort}. I'll read your effort ${off > 0 ? "higher" : "lower"} from now on.`;
}

/* The skeleton, and a line to reach: knee height for the hips, shoulder height for the elbows. */
function draw(p) {
  const w = overlay.width = video.videoWidth, h = overlay.height = video.videoHeight;
  if (!p) return;
  const ok = i => p[i].v > .5 && p[i].y < .99, at = i => [p[i].x * w, p[i].y * h];
  const size = Math.max(2, h / 160);
  const hot = flash && performance.now() < flash.until ? flash.issue : null;
  pen.lineCap = "round";
  const lines = (pairs, bad) => {
    pen.lineWidth = bad ? size * 1.8 : size; pen.strokeStyle = bad ? "#ff4a3d" : "#fff";
    for (const [a, b] of pairs) if (ok(a) && ok(b)) { pen.beginPath(); pen.moveTo(...at(a)); pen.lineTo(...at(b)); pen.stroke(); }
  };
  lines(TORSO, hot === "lean" || hot === "hips");
  lines(lift === "squat" ? LEGS : ARMS, ["knees", "uneven", "lockout"].includes(hot));
  const [left, right] = lift === "squat" ? [[LK, LH], [RK, RH]] : [[LS, LE], [RS, RE]];
  const [knee, hip] = p[left[0]].v > p[right[0]].v ? left : right;   // or shoulder and elbow
  if (p[knee].v < .4) return;
  const [, ky] = at(knee), [hx, hy] = at(hip), reach = h * .22;
  const deep = hy >= ky;
  pen.lineWidth = size; pen.setLineDash([size * 3, size * 2.5]);
  pen.strokeStyle = hot === "shallow" || hot === "partial" ? "#ff4a3d" : deep ? "#43d68a" : COLOUR.yellow;
  pen.beginPath(); pen.moveTo(hx - reach, ky); pen.lineTo(hx + reach, ky); pen.stroke(); pen.setLineDash([]);
  pen.fillStyle = deep ? "#43d68a" : COLOUR.yellow;
  pen.beginPath(); pen.arc(hx, hy, size * 2.4, 0, 7); pen.fill();
}

/* The gauge: how high the hips or the hands are. Every rep leaves a mark where it turned. */
const NS = "http://www.w3.org/2000/svg";
function yOf(d) {
  const { from, to } = LIFTS[lift].gauge;
  return 40 + (from - Math.max(to, Math.min(from, d))) / (from - to) * 520;
}
function gauge(depth) {
  const parts = [], g = LIFTS[lift].gauge;
  const add = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text) e.textContent = text;
    parts.push(e);
  };
  add("rect", { x: 44, y: 40, width: 32, height: 520, fill: "#f3f6f7", stroke: "#b4c0c7" });
  add("rect", { x: 44, y: yOf(g.good[0]), width: 32, height: yOf(g.good[1]) - yOf(g.good[0]), fill: "#bfe0cf" });
  add("text", { x: 60, y: 28, "text-anchor": "middle" }, g.top);
  add("text", { x: 60, y: 580, "text-anchor": "middle" }, g.bottom);
  add("line", { x1: 36, x2: 84, y1: yOf(g.line), y2: yOf(g.line), stroke: "#14212b", "stroke-width": 2 });
  add("text", { x: 0, y: yOf(g.line) - 6 }, g.name[0]); add("text", { x: 0, y: yOf(g.line) + 14 }, g.name[1]);
  for (const [i, r] of reps.entries()) {
    const now = i === reps.length - 1, y = yOf(r.depth), c = r.cue.issue ? COLOUR.fix : COLOUR.good;
    add("line", { x1: 46, x2: now ? 88 : 74, y1: y, y2: y, stroke: c, "stroke-width": now ? 4 : 2, opacity: now ? 1 : .45 });
    if (now) add("text", { x: 92, y: y + 5, style: `fill:${c};font-size:16px` }, r.counted ? r.number : "–");
  }
  if (depth !== null) add("rect", { x: 40, y: yOf(depth) - 5, width: 40, height: 10, rx: 2, fill: COLOUR.blue });
  $("gauge").replaceChildren(...parts);
}

$("file").onchange = e => e.target.files[0] && choose(e.target.files[0], e.target.files[0].name);
$("sample").onclick = () => choose("sample", "Sample video");
$("go").onclick = start; $("again").onclick = start; $("other").onclick = () => { note(); reset(); };
$("pause").onclick = () => {
  stopped = !stopped;
  if (stopped) video.pause(); else if (!held) video.play();
  $("pause").textContent = stopped ? "Continue" : "Pause";
};
video.onended = () => {
  if (socket?.readyState === 1) { waiting++; socket.send(JSON.stringify({ t: video.duration, p: null, end: true })); }
  ended = true; setTimeout(() => ended && summary(), 800);
};
for (const [name, on] of [["dragover", true], ["dragleave", false], ["drop", false]])
  $("drop").addEventListener(name, e => {
    e.preventDefault(); $("drop").classList.toggle("over", on);
    if (name === "drop" && e.dataTransfer.files[0]) choose(e.dataTransfer.files[0], e.dataTransfer.files[0].name);
  });
$("lang").onchange = async e => {
  lang = e.target.value;
  store.set("language", lang);
  if (!$("go").hidden || !$("controls").hidden) note(await loadVoice());
};

info = await (await fetch("api/info")).json();
$("lang").replaceChildren(...Object.entries(info.languages).map(([code, name]) => new Option(name, code)));
for (const [key, name] of Object.entries(info.exercises)) {
  const label = document.createElement("label"), input = document.createElement("input");
  Object.assign(input, { type: "radio", name: "lift", value: key, checked: key === lift });
  input.onchange = () => { lift = key; note(); reset(); $("weight").value = store.get(`weight ${lift}`) || ""; suggest(); };
  label.append(input, name); $("lifts").append(label);
}
$("level").replaceChildren(...Object.entries(info.levels).map(([key, name]) => new Option(name.toLowerCase(), key)));
$("level").value = store.get("level") in info.levels ? store.get("level") : "strict";
$("level").onchange = async () => { store.set("level", $("level").value); if (!$("go").hidden) note(await loadVoice()); };
$("target").value = store.get("target") || 8;
$("target").onchange = () => { $("target").value = target(); store.set("target", target()); };
$("weight").value = store.get(`weight ${lift}`) || "";
$("weight").onchange = () => { store.set(`weight ${lift}`, weight() || ""); suggest(); };
$("forget").onclick = () => { forget(); suggest(); };
$("setup").onsubmit = e => e.preventDefault();
$("feel").append(...[5, 6, 7, 8, 9, 10].map(n => Object.assign(document.createElement("button"), { textContent: n, onclick: () => felt(n) })));
const kept = store.get("language"); if (info.languages[kept]) $("lang").value = lang = kept;
reset();
suggest();
