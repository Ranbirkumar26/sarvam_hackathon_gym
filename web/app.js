import { loadBar, showLift } from "./lifter.js";
import { address, pickedVoice, preload, say, sayLine, silence, speakAs, speaking, wake } from "./sound.js";
import { Ears, understand } from "./ears.js";
import { active, check, line, okay, outcome, prepare, ring, setUp, tell } from "./alarm.js";
import { before, forget, remember, sets } from "./history.js";
import * as tools from "./tools.js";
import { STARTERS } from "./starters.js";
import { face } from "./coaches.js";
import * as tour from "./tour.js";
import * as big from "./big.js";
import { dress, load as loadOwn } from "./own.js";
import { Guide, Steady, brightness, judge, lost } from "./place.js";
import { Clips } from "./clips.js";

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
  curl: {
    pick: "Choose a bicep curl video", film: "Film from the side to check your elbow and back. From the front works too, with your hands in frame.",
    lost: "I can't see your shoulder, elbow and hand. Step back so your arms fit, even when they hang down.",
    none: ["No curls found.", "Use a video where shoulder, elbow and hand stay in frame, and start with your arms hanging down."],
    gauge: { top: "Shoulder", bottom: "Arm straight", from: 1.05, to: -1.1, good: [1.05, .35], line: 0, name: ["Elbow", "height"] },
  },
};
const COLOUR = { fix: "#c22f25", good: "#17794a", blue: "#1c4e9d", yellow: "#f3b90c" };

let info, lift = "squat", lang = "en-IN", pose, latest = null, socket, reps = [], url = null;
let run = 0;            // goes up on every restart, so late answers from the last run are ignored
let held = false, stopped = false, tracked = 0;   // held: the page paused the video. stopped: the person did.
let busy = false, waiting = 0, ended = false, flash = null, unseenSince = null, viewShown = "", lookedAgain = 0, relook = false;
let hiddenNote = false, verdict = null, effort = null, opened = null;
let source = "";         // tells one video from another, so replaying a set isn't a new one

/* The camera session, or null when a video is being watched. */
let cam = null, facing = "user", ears = null, micOn = false, phase = "finding";
let lastSet = null, asking = false, offering = false;
const history_ = [];     // the conversation so far

const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage is off */ } } };
const note = (text = "", bad = false) => { $("note").textContent = text; $("note").classList.toggle("bad", bad); };

function call(say, why, mood = "", words = "en") {
  $("call").className = `call ${mood}${say.length > 42 ? " long" : ""}`;
  void $("call").offsetWidth; $("call").classList.add("now");   // restarts the shout
  $("ask").hidden = true; $("effort").hidden = true;
  $("say").textContent = say; $("why").textContent = why; big.words(say, mood, words);
  $("say").lang = $("why").lang = words;
}

let coach = "coach";
const who = () => info.people[coach];
const own = key => who().own.includes(key) ? `${coach}.${key}` : key;

/* Every line this set can need is fetched before it starts, so speaking is instant. */
async function loadVoice() {
  if (!info.voice) return "Using this browser's voice. Add a Sarvam key to .env for the real coach.";
  const problem = await preload(info, lang, info.clips[lift][$("level").value].map(([key, tone]) => [own(key), tone]),
    (n, all) => { if ($("go").disabled && !$("go").hidden) $("why").textContent = `Preparing the coach's voice: ${n} of ${all}. This is quick next time.`; });
  return problem && `${problem} Using this browser's voice for missing lines.`;
}
// Rep calls stay quiet while someone is talking to the coach, or during an emergency.
const speak = (cue, after = false) => { lastCue = cue; return micOn || active() ? Promise.resolve() : say(info, lang, cue.clips, after); };

function showEffort(cue) {
  effort = cue.rpe;
  $("effort").hidden = false; $("effort").className = `effort ${cue.zone}`;
  $("rpe").textContent = `Effort about ${cue.rpe} of 10`;
  $("rpebar").style.width = `${cue.rpe * 10}%`;
}

/* Body tracking runs here, in the browser. */
/* The full model places joints much better than the light one. The camera starts on it too, and only a device that can't keep up gets the light one. */
async function loadPose(easy = false) {
  if (pose) return tune(easy);
  const p = new Pose({ locateFile: f => `vendor/pose/${f}` });
  p.setOptions({ modelComplexity: easy ? 0 : 1, smoothLandmarks: true, minDetectionConfidence: .5, minTrackingConfidence: .5 });
  p.onResults(r => { latest = r.poseLandmarks || null; });
  await p.initialize();
  pose = p; light = easy;
}
let light = false;
async function tune(easy) {
  if (easy === light) return;
  pose.setOptions({ modelComplexity: easy ? 0 : 1 });
  await pose.initialize();
  light = easy;
}
const SLOW = 55, WEEK = 7 * 86400000;       // milliseconds for a frame. Slower than this loses the turn of a quick rep
const wasSlow = () => Date.now() - (+store.get("slow device") || 0) < WEEK;
async function goEasy() { store.set("slow device", Date.now()); await tune(true); }
async function tryOut() {
  const took = [];
  for (let i = 0; i < 7; i++) { const began = performance.now(); await pose.send({ image: video }); if (i > 1) took.push(performance.now() - began); }
  if (!light && took.sort((a, b) => a - b)[2] > SLOW) { await goEasy(); await pose.send({ image: video }); }
}

const steady = new Steady();
/* Where to stand, said out loud: before a set starts, and in the middle of one only when reps would be missed. */
const WHERE = {
  closer: "You're too small in the picture for me to follow your joints.", back: "Part of you is outside the picture.", middle: "You're at the edge of the picture.",
  up: "The top of you is cut off, and there's room at the bottom.", down: "Your legs or hands are cut off, and there's room at the top.",
  none: "If you're far away, come closer. If you're very close, step back.", dark: "I can't tell you from the background.",
};
function position(p, t) {
  if (t - lookedAt > 2) { lookedAt = t; if (!p) { lightNow = brightness(video); relook = true; } }
  answerNow = judge(p, lift, video.videoWidth / video.videoHeight, answerNow.key, lightNow);
  if (answerNow.size) sizeNow = answerNow.size;
  answerNow = lost(answerNow, sizeNow);
  const inSet = cam.on, waits = inSet ? ["standing", "ready", "finding"].includes(phase) : !$("go").hidden && !$("go").disabled && !reps.length;
  const free = waits && !micOn && !speaking() && !active() && !document.hidden;
  const say = guide.next(answerNow, t, { free, inSet }), key = guide.now.key, sign = $("stand");
  sign.hidden = !key || key === "good" && inSet || !inSet && !!reps.length;
  if (key && sign.dataset.key !== key + lang) { sign.dataset.key = key + lang; sign.className = `place ${key === "good" ? "good" : "off"}`; sign.lang = lang.slice(0, 2); sign.textContent = info.lines[`place_${key}`][lang]; }
  if (!say) return;
  const line = info.lines[`place_${say}`][lang];
  speak({ clips: [{ key: `place_${say}`, tone: info.place.find(([k]) => k === `place_${say}`)[1], strain: 0 }] });
  call(line, say === "good" ? inSet ? "" : LIFTS[lift].film : WHERE[say === "more" ? key : say], say === "good" ? "" : "fix", lang.slice(0, 2));
}

/* Clips, kept on this device only. */
function keepClips(on) { cam?.clips.watch(on); }
let ticking = null;
function showTaping(on) {
  clearInterval(ticking); $("taping").hidden = !on;
  $("rec").setAttribute("aria-pressed", on); $("rec").textContent = on ? "Stop recording" : "Record me";
  if (!on) return;
  const began = Date.now(), show = () => { const s = Math.floor((Date.now() - began) / 1000); $("taping").textContent = `Recording ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; if (!cam?.clips.asked) showTaping(false); };
  show(); ticking = setInterval(show, 500);
}
const tellClip = key => speaking() ? null : speak({ clips: [{ key, tone: "steady", strain: 0 }] });
async function record(on) {
  if (!cam?.clips.works) return note("This browser can't record video.", true);
  if (!on) {
    showTaping(false);
    if (await cam.clips.stop()) { tellClip("rec_off"); note("Clip saved on this device. It's under Progress, in Clips for your doctor or trainer."); }
    return;
  }
  if (cam.clips.asked) return;
  if (!cam.clips.start()) return note("Recording didn't start. Close other apps that use the camera and try again.", true);
  showTaping(true); tellClip("rec_on"); note("Recording, with sound, for up to a minute. It stays on this device.");
}
/* They said something hurts: keep the rep before it. */
let painKept = "";
async function keepPain(text) {
  if (text === painKept) return;
  painKept = text;
  const kept = await cam?.clips.pain(text || "").catch(() => false);
  if (kept) note("I kept a clip of your last rep, in case you want to show a doctor. It's under Progress, on this device only.");
}

const weight = () => +$("weight").value || 0;

/* Suggests a target from the last set of this exercise at this weight. */
let asked = 0;      // only the newest question may change the target
async function suggest() {
  const past = before(lift, weight(), source), mine = ++asked;
  $("forget").hidden = !sets().length;
  try {
    const { target: t, why } = await (await fetch(`api/plan?${new URLSearchParams({ past })}`)).json();
    if (mine !== asked) return;
    $("plan").textContent = why || "";
    if (past && !$("target").disabled) { $("target").value = t; if (!reps.length) rack(); }
  } catch { $("plan").textContent = ""; }
}

/* Sets the page up for a set from a plan. */
async function setUpSet({ lift: next, reps: n, weight: kg }) {
  if (next !== lift) document.querySelector(`#lifts input[value="${next}"]`).click();
  $("weight").value = kg || ""; store.set(`weight ${lift}`, kg || "");
  await suggest();
  $("target").value = n; rack();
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
  closeCamera();
  video.removeAttribute("src"); video.load();
  video.hidden = overlay.hidden = $("go").hidden = $("controls").hidden = true;
  $("hands").hidden = $("setBtn").hidden = $("flip").hidden = $("sos").hidden = true; big.leave();
  $("pause").hidden = $("again").hidden = $("progress").hidden = false; $("other").textContent = "Other video";
  $("drop").hidden = false; $("pick").textContent = LIFTS[lift].pick; $("sample").hidden = !info.sample || lift !== "squat"; $("file").value = "";
  reps = []; $("reps").replaceChildren(); $("checks").replaceChildren(); $("after").replaceChildren(); viewShown = ""; gauge(null); rack(); showLift(lift);
  call("Every rep gets a call before the next one starts.",
       LIFTS[lift].film);
}

function stop(keepTalking = false) {
  run++;
  if (cam) { cam.on = false; $("setBtn").hidden = true; } else video.pause();
  if (socket) { socket.onclose = null; socket.close(); socket = null; }
  if (!keepTalking) silence();
  $("target").disabled = $("level").disabled = $("weight").disabled = false;
}

async function start() {
  stop();
  const mine = run;
  tour.end(); tools.close(); $("after").replaceChildren(); big.count(0, target()); big.rest("");
  reps = []; ended = false; waiting = 0; flash = null; unseenSince = null; viewShown = ""; lookedAgain = 0; relook = false;
  verdict = null; effort = null; hiddenNote = false;
  $("reps").replaceChildren(); $("checks").replaceChildren(); gauge(null); rack();
  $("target").disabled = $("level").disabled = $("weight").disabled = true;
  asking = offering = false; ears?.stop();
  $("go").hidden = true; $("controls").hidden = false; $("pause").textContent = "Pause"; $("pause").disabled = false;
  call("Watching.", "The first call comes when you finish your first rep.");
  wake();
  if (cam) { source = `camera ${Date.now()}`; cam.clips.newSet(); cam.saved = 0; painKept = ""; } else video.currentTime = 0;
  pace.t = null;
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/live?${new URLSearchParams({ exercise: lift, target: target(), level: $("level").value, who: coach === "own" ? "coach" : coach, adjust: store.get(`effort ${lift}`) || 0,
    past: before(lift, weight(), source) })}`);
  socket = ws;
  const greeting = new Promise(done => { opened = done; });
  ws.onmessage = m => { if (mine === run) answer(JSON.parse(m.data)); };
  ws.onclose = () => { if (mine === run) { stop(); $("pause").disabled = true; note("Lost the connection to the coach. Check that the app is still running, then start over.", true); } };
  await new Promise(open => { ws.onopen = open; });
  if (mine !== run) return;
  if (cam) {
    const { opening } = await greeting;
    if (mine !== run) return;
    call(opening.say[lang], "", opening.mood, lang.slice(0, 2));
    await Promise.race([speak(opening), new Promise(done => setTimeout(done, 9000))]);
    if (mine !== run || !cam) return;
    cam.on = true; cam.moved = now(); $("setBtn").hidden = false;
    return;
  }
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
  if (m.opening) return opened({ opening: dress(m.opening, lang) });
  if (m.grind) m.grind = dress(m.grind, lang);
  if (m.rep) m.rep.cue = dress(m.rep.cue, lang);
  if (m.verdict) m.verdict = dress(m.verdict, lang);
  waiting--; phase = m.phase;
  if (m.phase === "finding" && !ended) {
    unseenSince ??= m.t;
    if (m.t - unseenSince > 2 && !cam) note(LIFTS[lift].lost, true);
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
  if (cam) {
    cam.moved = now();
    cam.clips.rep(cue.issue || "", { rep: rep.number, say: cue.say[lang], why: cue.why?.[lang] || "", english: cue.why?.["en-IN"] || "", lang: lang.slice(0, 2) }).catch(() => {});
  }
  rep.lag = cam ? Math.max(0, now() - rep.end) : Math.max(0, video.currentTime - rep.end) / video.playbackRate;
  reps.push(rep); rack();
  if (rep.counted) big.count(rep.number, target());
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
    : lift === "curl" ? [["Range", true, on], ["Speed", true, on], ["Straight arms", true, on], ["Elbow", c.elbow, c.elbow ? on : "film from the side"], ["Back", c.back, c.back ? on : "film from the side"]]
    : [["Range", true, on], ["Speed", true, on], ["Straight arms", true, on],
      ["Both arms", c.even, c.even ? on : lift === "bench" ? "film from your feet" : "film from the front"],
      ...(lift === "press" ? [["Back", c.back, c.back ? on : "film from the side"]] : [])];
  $("checks").replaceChildren(...items.map(([name, on, text]) => {
    const li = document.createElement("li"), b = document.createElement("b");
    b.textContent = name; li.append(b, ` ${text}`); li.className = on ? "" : "off";
    return li;
  }));
}

/* One plate for every counted rep. */
const marksOf = list => list.filter(r => r.counted).map(r => r.cue.issue ? "b" : r.sure ? "g" : "u").join("");
const rack = () => loadBar(marksOf(reps), target());
const target = () => Math.max(1, Math.min(50, Math.round(+$("target").value) || 8));

function summary() {
  ended = false;
  stop(true);
  $("pause").disabled = true; $("progress").value = 1;
  if (cam) { $("go").hidden = false; $("go").textContent = "Start the next set"; }
  if (!reps.length || !verdict) return cam ? call("No reps seen.", LIFTS[lift].film) : call(...LIFTS[lift].none);
  const count = {};
  for (const r of reps) if (r.cue.issue) count[r.cue.issue] = (count[r.cue.issue] || 0) + 1;
  const [worst] = Object.entries(count).sort((a, b) => b[1] - a[1]);
  const last = worst && reps.findLast(r => r.cue.issue === worst[0]);
  const clean = reps.filter(r => r.counted && r.sure && !r.cue.issue).length;
  const marks = marksOf(reps);
  const set = { lift, weight: weight(), source, done: verdict.done, bad: verdict.bad, target: target(), rpe: verdict.rpe, marks };
  remember(set); showWeek();
  lastSet = { lift, done: verdict.done, target: target(), rpe: verdict.rpe, faults: count };
  const spoken = verdict.silent ? Promise.resolve() : speak(verdict, true);
  if (cam) afterSet(spoken);
  call(verdict.say[lang], verdict.why[lang], verdict.mood, lang.slice(0, 2));
  showEffort(verdict);
  note(`${clean} clean.${last ? ` Most common fault: ${last.cue.why[lang]} (${worst[1]} ${worst[1] === 1 ? "time" : "times"})` : ""}`);
  $("asked").textContent = "How hard did that feel? 10 means you had no rep left.";
  $("feel").hidden = false; $("ask").hidden = false;
  if (set.done) tools.setDone({ ...set, at: Date.now() }, worst?.[0]);
  if (cam?.saved) $("after").append(Object.assign(document.createElement("button"), { type: "button", className: "plain", textContent: `Watch the ${cam.saved === 1 ? "clip" : `${cam.saved} clips`} I kept`, onclick: () => { tools.open("progress"); $("clipsBox").scrollIntoView(); } }));
}

/* The lifter's own answer corrects the estimate, a bit at a time, for this exercise. */
function felt(n) {
  const old = +store.get(`effort ${lift}`) || 0, off = n - effort;
  const now = Math.max(-3, Math.min(3, old + off / 2));
  store.set(`effort ${lift}`, now.toFixed(2));
  remember({ lift, weight: weight(), source, rpe: n, felt: n }); tools.mine();
  if (lastSet) lastSet.rpe = n;
  asking = false;
  $("feel").hidden = true;
  $("asked").textContent = Math.abs(off) < 1 ? `Got it. I had ${effort}, so I'm reading you well.`
    : `Got it. I had ${effort}. I'll read your effort ${off > 0 ? "higher" : "lower"} from now on.`;
}

/* The skeleton, and a line to reach: knee height for the hips, shoulder height for the elbows. */
function draw(p) {
  // As many pixels as the screen shows, so the lines aren't blurry on a phone or a large window.
  const k = Math.min(3, Math.max(1, Math.ceil($("screen").clientWidth * devicePixelRatio / (video.videoWidth || 1))));
  const w = video.videoWidth * k, h = video.videoHeight * k;
  if (overlay.width !== w || overlay.height !== h) { overlay.width = w; overlay.height = h; } else pen.clearRect(0, 0, w, h);
  if (!p) return;
  const ok = i => p[i].v > .5 && p[i].y < .99, at = i => [p[i].x * w, p[i].y * h];
  const size = Math.max(2, h / 160);
  const hot = flash && performance.now() < flash.until ? flash.issue : null;
  pen.lineCap = "round";
  const lines = (pairs, bad) => {
    for (const [wide, colour] of [[size * (bad ? 3 : 2.2), "rgba(20,33,43,.75)"], [size * (bad ? 1.8 : 1.1), bad ? "#ff4a3d" : "#fff"]]) {      // a dark edge, so it shows on a white shirt
      pen.lineWidth = wide; pen.strokeStyle = colour;
      for (const [a, b] of pairs) if (ok(a) && ok(b)) { pen.beginPath(); pen.moveTo(...at(a)); pen.lineTo(...at(b)); pen.stroke(); }
    }
  };
  lines(TORSO, ["lean", "hips", "arch"].includes(hot));
  lines(lift === "squat" ? ARMS : LEGS, false);
  lines(lift === "squat" ? LEGS : ARMS, ["knees", "uneven", "lockout", "elbow"].includes(hot));
  for (const i of p.keys()) if (ok(i)) {
    pen.beginPath(); pen.arc(...at(i), size * 1.5, 0, 7); pen.fillStyle = "#fff"; pen.fill(); pen.lineWidth = size * .8; pen.strokeStyle = COLOUR.blue; pen.stroke();
  }
  const [left, right] = lift === "squat" ? [[LK, LH], [RK, RH]] : lift === "curl" ? [[LE, LW], [RE, RW]] : [[LS, LE], [RS, RE]];
  const [knee, hip] = p[left[0]].v > p[right[0]].v ? left : right;   // or shoulder and elbow, or elbow and hand
  if (p[knee].v < .4) return;
  const [, ky] = at(knee), [hx, hy] = at(hip), reach = h * .22;
  const deep = lift === "curl" ? hy <= ky : hy >= ky;
  pen.lineWidth = size; pen.setLineDash([size * 3, size * 2.5]);
  pen.strokeStyle = ["shallow", "partial"].includes(hot) ? "#ff4a3d" : deep ? "#43d68a" : COLOUR.yellow;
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
  add("rect", { x: 44, y: 40, width: 32, height: 520, fill: "#fff" });
  add("rect", { x: 44, y: yOf(g.good[0]), width: 32, height: yOf(g.good[1]) - yOf(g.good[0]), fill: "#bfe0cf" });
  add("text", { x: 60, y: 28, "text-anchor": "middle" }, g.top);
  add("text", { x: 60, y: 580, "text-anchor": "middle" }, g.bottom);
  add("line", { x1: 36, x2: 84, y1: yOf(g.line), y2: yOf(g.line), stroke: "#f3b90c", "stroke-width": 3 });
  add("text", { x: 38, y: yOf(g.line) - 6, "text-anchor": "end" }, g.name[0]); add("text", { x: 38, y: yOf(g.line) + 16, "text-anchor": "end" }, g.name[1]);
  for (const [i, r] of reps.entries()) {
    const now = i === reps.length - 1, y = yOf(r.depth), c = r.cue.issue ? COLOUR.fix : COLOUR.good;
    add("line", { x1: 46, x2: now ? 88 : 74, y1: y, y2: y, stroke: c, "stroke-width": now ? 4 : 2, opacity: now ? 1 : .45 });
    if (now) add("text", { x: 92, y: y + 5, style: "font-size:16px" }, r.counted ? r.number : "–");
  }
  if (depth !== null) add("rect", { x: 40, y: yOf(depth) - 5, width: 40, height: 10, rx: 2, fill: COLOUR.blue });
  $("gauge").replaceChildren(...parts);
}

/* The camera. The picture stays here: only joint positions go to the coach. */
let guide = new Guide(), answerNow = { key: "" }, lightNow = 255, lookedAt = 0, sizeNow = 0;
const now = () => (performance.now() - (cam?.began ?? 0)) / 1000;

async function openCamera() {
  hangUp(""); wake(); stop();
  const media = navigator.mediaDevices;
  if (!media?.getUserMedia) return note("The camera only works on a secure page: https, or localhost on this computer.", true);
  $("cam").disabled = true;
  const picture = { facingMode: facing, width: { ideal: 1280 }, height: { ideal: 720 } };
  const sound = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  let stream, silent = "";
  try {
    try { stream = await media.getUserMedia({ video: picture, audio: sound }); }
    catch (e) {
      if (e.name === "NotFoundError" || e.name === "NotAllowedError") { stream = await media.getUserMedia({ video: picture }); silent = "The microphone is off, so the coach can't hear you. You can type, and use the buttons."; }
      else throw e;
    }
    if (url) { URL.revokeObjectURL(url); url = null; }
    video.removeAttribute("src"); video.onerror = null; video.srcObject = stream;
    await video.play();
    guide = new Guide(); answerNow = { key: "" }; steady.next(null); lightNow = 255; lookedAt = sizeNow = 0;
    cam = { stream, began: performance.now(), on: false, moved: 0, watch: null, mute: silent, took: [] };
    cam.clips = new Clips(stream, { about: () => ({ lift, weight: weight() }), saved: () => { if (cam) cam.saved = (cam.saved || 0) + 1; },
      failed: () => note("Clips can't be kept in this browser. Private windows and full storage both stop them.", true) });
    for (const e of [video, overlay]) { e.hidden = false; e.classList.toggle("mirror", facing === "user"); }
    $("drop").hidden = $("sample").hidden = true; $("controls").hidden = false;
    $("pause").hidden = $("again").hidden = $("progress").hidden = true; $("flip").hidden = $("sos").hidden = false; $("hands").hidden = !stream.getAudioTracks().length || !info.voice; $("rec").hidden = !cam.clips.works; $("other").textContent = "Close the camera";
    $("go").hidden = false; $("go").disabled = true; $("go").textContent = "Getting ready…";
    call("Getting ready.", "Loading the body tracker and the coach's voice.");
    const mine = cam;
    if (stream.getAudioTracks().length) { ears?.close(); ears = new Ears(stream); await ears.open(); }
    const [, trouble] = await Promise.all([loadPose(wasSlow()), loadVoice(), prepare(lang), preload(info, lang, info.place).catch(() => {})]);
    if (cam !== mine) return;
    latest = null; pose.reset(); await tryOut();
    if (cam !== mine) return;
    keepClips(store.get("keep clips") !== "off");
    lookOut(); see(mine); stayAwake(); handsFree(mine);
    const first = !store.get("told clips") && cam.clips.auto; if (first) store.set("told clips", "yes");
    note([silent, trouble, first && "I keep short clips of wrong reps on this device only. You can turn that off under Progress."].filter(Boolean).join(" "));
    call("Ready.", LIFTS[lift].film);
    $("go").disabled = false; $("go").textContent = "Start the set"; $("go").focus();
  } catch (e) {
    stream?.getTracks().forEach(t => t.stop());
    note(e.name === "NotAllowedError" ? "The camera is blocked. Allow it in the browser's address bar, then try again."
      : e.name === "NotFoundError" ? "No camera was found. You can still choose a video." : `The camera didn't start. ${e.message || ""}`, true);
    reset();
  } finally { $("cam").disabled = false; }
}

function closeCamera() {
  if (!cam) return;
  const old = cam;
  cam = null;
  old.clips.close().catch(() => {}); showTaping(false); $("rec").hidden = $("stand").hidden = true;
  old.watch?.close(); ears?.close(); ears = null;
  old.lock?.release().catch(() => {});
  old.stream.getTracks().forEach(t => t.stop());
  video.srcObject = null;
  for (const e of [video, overlay]) e.classList.remove("mirror");
  hearing(false);
}

/* Follows the body the whole time the camera is on, so a fall between sets is seen too. */
function see(mine) {
  onFrame(async () => {
    if (cam !== mine) return;
    see(mine);
    if (busy) return;
    busy = true;
    try {
      if (relook) { relook = false; pose.reset(); }
      const t = now(), began = performance.now();
      await pose.send({ image: video });
      if (cam !== mine) return;
      mine.took.push(performance.now() - began);
      const p = joints();
      draw(steady.next(p, t)); position(p, t);
      const rests = !mine.on || ["standing", "ready", "finding"].includes(phase);
      mine.clips.tick(rests);
      if (mine.took.length >= 45) {      // the phone may have got hot since it was tried out
        const usual = mine.took.sort((a, b) => a - b)[22]; mine.took = [];
        if (!light && !mine.on && usual > SLOW * 1.4) await goEasy();
      }
      const frame = JSON.stringify({ t, p: p && p.flatMap(j => [j.x * video.videoWidth / video.videoHeight, j.y, j.v]).map(n => +n.toFixed(4)) });
      if (mine.watch?.readyState === 1) mine.watch.send(frame);
      if (mine.on && socket?.readyState === 1) { waiting++; socket.send(frame); setOver(t); }
    } finally { busy = false; }
  });
}

/* The set is over when the weight has been still for a while after a rep. */
function setOver(t) {
  if (!reps.length || !["standing", "ready", "finding"].includes(phase)) return;
  const enough = reps.filter(r => r.counted).length >= target() || reps.at(-1).failed;
  if (t - cam.moved > (enough ? 4 : 10)) endSet();
}

function endSet() {
  if (!cam?.on) return;
  cam.on = false; $("setBtn").hidden = true;
  if (socket?.readyState === 1) { waiting++; socket.send(JSON.stringify({ t: now(), p: null, end: true })); }
  ended = true; setTimeout(() => ended && summary(), 800);
}


function lookOut() {
  const mine = cam;
  if (!mine) return;
  const old = mine.watch;
  const ws = mine.watch = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/watch?exercise=${lift}`);
  old?.close();
  ws.onmessage = m => check(JSON.parse(m.data).trouble, lang);
  ws.onopen = () => { if ($("note").dataset.lost) { delete $("note").dataset.lost; note(); } };
  ws.onclose = () => {
    if (cam !== mine || mine.watch !== ws) return;
    note("Lost the connection, so nobody is watching for accidents right now. Trying again.", true); $("note").dataset.lost = 1;
    setTimeout(() => cam === mine && mine.watch === ws && lookOut(), 2000);
  };
}

async function stayAwake() { try { if (cam) cam.lock = await navigator.wakeLock?.request("screen"); } catch { /* not allowed: the screen may dim */ } }
document.addEventListener("visibilitychange", () => {
  if (!cam) return;
  if (document.hidden) cam.away = true;
  else if (cam.away) { cam.away = false; stayAwake(); note("The coach can't watch while this page is hidden. Keep it open.", true); }
});

/* The conversation. */
function hearing(on, text = "") {
  micOn = on;
  $("mic").classList.toggle("on", on); $("mic").textContent = on ? "Listening. Tap to stop" : "Talk to the coach";
  if (text) $("hearing").textContent = text;
}

function bubble(who, text, level = "", language = "en") {
  const li = document.createElement("li");
  li.className = who === "me" ? "me" : level; li.lang = language.slice(0, 2); li.textContent = text;
  $("chat").append(li); $("chat").scrollTop = 1e6;
  $("starters").hidden = true;
  history_.push({ who, text }); if (history_.length > 12) history_.shift();
  return li;
}

/* Shown at once, so nobody wonders whether the coach heard them. It isn't part of the conversation. */
function thinking() {
  const li = Object.assign(document.createElement("li"), { className: "thinking", textContent: "…" });
  li.setAttribute("aria-label", "The coach is thinking");
  $("chat").append(li); $("chat").scrollTop = 1e6;
  return li;
}

const withVoice = (address, language) => `${address}?${new URLSearchParams({ voice: pickedVoice(info, language) })}`;
const sayFixed = key => { const l = line(key, lang); bubble("coach", l.text, "", l.language); history_.at(-1).english = info.safety[key]["en-IN"]; return sayLine(withVoice(l.url, l.language), l.text, l.language, true); };

async function afterSet(spoken) {
  const mine = cam, turn = run;
  await spoken;
  if (cam !== mine || turn !== run || active() || mine.on) return;
  if (mine.hurt) { const text = mine.hurt; mine.hurt = ""; return heard(text, { level: "care" }, true).catch(e => { $("hearing").textContent = e.message; }); }
  asking = true;
  await sayFixed("ask_effort");
  if (cam === mine && turn === run) listenNow();
}

async function openEars() {
  if (ears || !navigator.mediaDevices?.getUserMedia) return ears;
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  ears = new Ears(stream); await ears.open();
  return ears;
}

async function listenNow(wait = 8) {
  if (active() || micOn || cam?.on) return;
  await hear(wait);
}

async function hear(wait) {
  if (!info.voice) return $("hearing").textContent = "Talking needs a Sarvam key. You can still type about pain or injuries.";
  try { if (!await openEars()) throw 0; } catch { return $("hearing").textContent = "The microphone is blocked. Allow it in the address bar, or type."; }
  silence();
  hearing(true, "Listening…");
  const sound = await ears.listen(wait, () => { $("hearing").textContent = "I can hear you…"; });
  hearing(false, sound ? "Thinking…" : "Tap the button when you want to talk.");
  if (!sound || active()) return;
  try {
    const said = await understand(sound);
    if (!said.text) return $("hearing").textContent = "I didn't catch that. Tap to try again.";
    await heard(said.text, said, true);
  } catch (e) { $("hearing").textContent = e.message || "That didn't work. Tap to try again."; }
}

/* One sentence for the tools above the camera, as text. "" if nothing was said, or an emergency took over. */
async function listenOnce(tell) {
  if (!info.voice) return tell("Talking needs a Sarvam key. Type it instead."), "";
  if (micOn || cam?.on) return tell("The microphone is busy. Type it instead."), "";
  try { wake(); if (!await openEars()) throw 0; } catch { return tell("The microphone is blocked. Allow it in the address bar, or type."), ""; }
  silence(); hearing(true); tell("Listening…");
  const sound = await ears.listen(8);
  hearing(false); tell(sound ? "Writing it down…" : "I didn't hear anything. Try again, or type it.");
  if (!sound || active()) return "";
  try {
    const said = await understand(sound);
    if (said.level === "sos") return ring("asked"), "";
    tell(said.text ? "" : "I didn't catch that. Try again.");
    return said.text;
  } catch (e) { tell(e.message || "That didn't work. Try again."); return ""; }
}

/* One short order while a routine is running, as { command, level }. null when nobody spoke or something else took the microphone. */
async function listenForOrder(wait) {
  if (!info.voice || micOn || active()) return null;
  try { wake(); if (!await openEars()) return null; } catch { return null; }
  const sound = await ears.listen(wait, () => {}, .8);
  if (!sound || active()) return null;
  try { return await understand(sound); } catch { return { command: "", level: "none" }; }
}

/* Hands-free: while the camera is on, short orders work without touching anything, and a call for help rings the alarm mid-set. */
const LONG = 44 + 4 * 32000, MOST_ORDERS = 60;       // an order is short. Four seconds of talk is somebody else, and isn't sent anywhere
let hands = store.get("hands free") === "on";
function showHands() { $("hands").setAttribute("aria-pressed", hands); $("hands").textContent = hands ? "Hands-free is on" : "Hands-free"; }
async function handsFree(mine) {
  showHands();
  if (mine.hands || !ears) return;
  mine.hands = true;
  for (let sent = 0; hands && cam === mine && sent < MOST_ORDERS;) {
    if (micOn || active() || !ears) { await new Promise(done => setTimeout(done, 400)); continue; }
    const sound = await ears.listen(30, () => {}, .7);
    if (!sound || sound.size > LONG || micOn || active() || cam !== mine || !hands) { await new Promise(done => setTimeout(done, 100)); continue; }
    sent++;
    try { obey(await understand(sound), mine); } catch { /* the next one may work */ }
  }
  mine.hands = false;
  if (hands && cam === mine) { hands = false; showHands(); note("Hands-free is off after a lot of listening. Press it to turn it on again."); }
}
let lastCue = null;
function obey({ command, level, text }, mine) {
  if (cam !== mine || active()) return;
  if (level === "sos" || level === "red") return ring("asked");
  if (level === "care") {
    keepPain(text);
    if (!cam.on || !reps.length) { if (cam.on) endSet(); return heard(text, { level }, true).catch(() => {}); }
    cam.hurt = text; return endSet();        // the set is closed first, then the coach answers
  }
  const n = reps.filter(r => r.counted).length;
  if (command === "start" && !cam.on && !$("go").hidden && !$("go").disabled) return start();
  if (command === "record") return record(true);
  if (command === "cut" || command === "stop" && !cam.on && cam.clips.asked) return record(false);
  if (["stop", "done"].includes(command) && cam.on) return endSet();
  if (command === "stop") return silence();
  if (command === "skip") return cam.on ? endSet() : tools.skip();
  if (command === "repeat" && lastCue) return speak(lastCue);
  if (command === "count" && cam.on) { note(`${n} done, ${Math.max(0, target() - n)} to go.`); if (n && n <= 20) speak({ clips: [{ key: `count_${n}`, tone: "count", strain: 0 }] }); }
}

/* A set said out loud, for when the camera wasn't on. Sarvam Dictate turns it into numbers. */
async function logSet() {
  if (micOn) return ears.stop();
  if (!info.voice) return $("hearing").textContent = "Logging by voice needs a Sarvam key.";
  try { wake(); if (!await openEars()) throw 0; } catch { return $("hearing").textContent = "The microphone is blocked. Allow it in the address bar."; }
  silence(); hearing(true, "Say it like: bench, 60 kilos, 8 reps, felt like an 8.");
  const sound = await ears.listen(8);
  hearing(false, sound ? "Writing it down…" : "I didn't hear anything. Tap to try again.");
  if (!sound || active()) return;
  try {
    const r = await fetch("api/log", { method: "POST", body: sound }), got = await r.json();
    if (!r.ok) throw new Error(got.error);
    if (!got.lift || !got.reps) return $("hearing").textContent = `I heard "${got.said}". Say the exercise (squat, shoulder press, bench press or bicep curl) and the reps.`;
    const rpe = got.effort ?? 7;
    remember({ lift: got.lift, weight: got.weight || 0, source: `said ${Date.now()}`, done: got.reps, target: got.reps, bad: 0, rpe });
    lastSet = { lift: got.lift, done: got.reps, target: got.reps, rpe, faults: {} };
    $("hearing").textContent = `Logged: ${info.exercises[got.lift]}, ${got.weight ? `${got.weight} kg, ` : ""}${got.reps} reps${got.effort ? `, effort ${got.effort}` : ""}.`;
    suggest(); showWeek();
  } catch (e) { $("hearing").textContent = e.message || "That didn't work. Tap to try again."; }
}

/* A photo of a training plan or diet chart, read by Sarvam Document AI. Kept in this browser only. */
let myPlan = null;
try { myPlan = JSON.parse(store.get("my plan") || "null"); } catch { /* not readable: start without one */ }

async function readPlan(file) {
  if (!file) return;
  $("hearing").textContent = "Reading your plan. This can take up to a minute.";
  try {
    const r = await fetch("api/read-plan", { method: "POST", body: file }), got = await r.json();
    if (!r.ok) throw new Error(got.error);
    if (!got.exercises.length && !got.meals.length) throw new Error("I couldn't find exercises or meals in that. Try a sharper photo.");
    myPlan = got; store.set("my plan", JSON.stringify(got));
    $("hearing").textContent = "Got your plan. Check it, then ask me about it.";
    showPlan();
  } catch (e) { $("hearing").textContent = e.message || "That didn't work. Try again."; }
}

function showPlan() {
  const box = $("planBox");
  box.hidden = !myPlan; box.textContent = "";
  if (!myPlan) return;
  const make = (tag, text, more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
  const list = document.createElement("ul");
  for (const e of myPlan.exercises) {
    const li = document.createElement("li");
    li.append(make("span", [e.day, e.name, e.sets && e.reps ? `${e.sets} × ${e.reps}` : e.reps ? `${e.reps} reps` : "", e.weight ? `${e.weight} kg` : ""].filter(Boolean).join(", ")));
    if (e.lift && e.reps) li.append(make("button", "Use for my next set", { onclick: () => {
      setUpSet(e);
      $("hearing").textContent = `Set up: ${info.exercises[e.lift]}, ${e.reps} reps.`;
    } }));
    list.append(li);
  }
  for (const m of myPlan.meals) { const li = document.createElement("li"); li.append(make("span", [m.meal, m.food].filter(Boolean).join(": "))); list.append(li); }
  box.append(make("strong", "Your plan"), list, make("button", "Remove it", { onclick: () => { myPlan = null; store.set("my plan", "null"); showPlan(); } }));
}

const START = /^\W*(?:(?:ok(?:ay)?|let'?s|haan|chalo|yes)\W+)?(?:start|begin|go|next set|ready|shuru)(?:\s+(?:the\s+)?(?:next\s+)?(?:set|karo|karte hain))?\W*$|^\s*(?:चलो\s+)?(?:स्टार्ट|शुरू|अगला सेट)(?:\s+(?:करो|करते हैं|कर|करा|करूया))?[\s।.!]*$|^\W*(?:স্টার্ট|শুরু|સ્ટાર્ટ|શરૂ|ಸ್ಟಾರ್ಟ್|ಶುರು|സ്റ്റാർട്ട്|തുടങ്ങാം|ଷ୍ଟାର୍ଟ|ଆରମ୍ଭ|ਸਟਾਰਟ|ਸ਼ੁਰੂ|ஸ்டார்ட்|ஆரம்பிக்கலாம்|స్టార్ట్|మొదలుపెట్టండి|మొదలు)\S*(?:\s+\S+)?\W*$/i;
const YES = /\b(?:yes|yeah|yep|please|haa?n|ok(?:ay)?|sure)\b|हाँ|हां|होय|হ্যাঁ|હા(?![\u0a80-\u0aff])|ಹೌದು|അതെ|ହଁ|ਹਾਂ|ஆமா|అవును/i;

async function heard(text, said, aloud) {
  bubble("me", text);
  const mine = history_.at(-1);
  if (said?.level === "sos") return ring("asked");
  if (offering && YES.test(text)) { offering = false; return message(); }
  offering = false;
  if (asking && said?.effort) { felt(said.effort); await sayFixed("got_it"); $("hearing").textContent = "Tap the button when you want to talk."; return aloud && listenNow(); }
  if (cam && !cam.on && START.test(text) && !$("go").hidden) return start();
  if (cam && ["record", "cut"].includes(said?.command)) { $("hearing").textContent = "Tap the button when you want to talk."; return record(said.command === "record"); }
  asking = false;
  $("hearing").textContent = "Thinking…";
  const dots = thinking();
  let answer;
  try {
    const r = await fetch("api/talk", { method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(90000), body: JSON.stringify({
      text, history: history_.slice(0, -1).map(h => ({ who: h.who, text: h.english || h.text })), goal: $("goal").value, food: $("food").value, last: lastSet, plan: myPlan, coach: lang, strength: tools.strength() }) });
    answer = await r.json();
    if (!r.ok) throw new Error(answer.error);
    if (answer.heard_as) mine.english = answer.heard_as;
  } catch (e) {
    throw e.name === "TimeoutError" || e instanceof TypeError || e instanceof SyntaxError ? new Error("I couldn't reach the coach. Check the connection and ask again.") : e;
  } finally { dots.remove(); }
  if (cam && ["care", "red"].includes(answer.level)) keepPain(text);
  await replied(answer, aloud);
  if (aloud && answer.level !== "sos" && !active()) await listenNow();
}

/* Shows and says an answer, and takes the serious ones further. */
async function replied(answer, aloud) {
  if (answer.level === "sos") return ring("asked");
  if (active()) return;
  const li = bubble("coach", answer.reply, answer.level === "none" ? "" : answer.level, answer.language);
  if (answer.said_as) history_.at(-1).english = answer.said_as;
  if (answer.also) li.append(Object.assign(document.createElement("p"), { textContent: answer.also, lang: answer.also_language.slice(0, 2) }));
  if (answer.level === "red") {
    offering = true;
    const b = Object.assign(document.createElement("button"), { className: "act", textContent: "Alert my contact", onclick: message });
    li.append(b);
    if (cam?.on) endSet();
  }
  $("hearing").textContent = "Tap the button when you want to talk.";
  if (!aloud && !cam) return;
  await sayLine(withVoice(answer.sound, answer.language), answer.reply, answer.language);
  if (answer.also_sound && !active()) await sayLine(withVoice(answer.also_sound, answer.also_language), answer.also, answer.also_language);
}

/* The week so far, counted by the server from the sets kept in this browser. */
let week = null;
async function showWeek() {
  const all = sets();
  tools.mine();
  $("forget").hidden = !all.length;
  try {
    const r = await fetch("api/my-week", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sets: all.map(({ source: _, marks: __, felt: ___, ...s }) => s) }) });
    if (!r.ok) return;
    week = await r.json();
  } catch { return; }
  const w = week.this_week;
  $("weekText").textContent = !w.sets ? sets().length ? "No sets in the last 7 days." : "Your week shows up here after your first set." : `Last 7 days: ${w.sets} ${w.sets === 1 ? "set" : "sets"} on ${w.training_days} ${w.training_days === 1 ? "day" : "days"}, ${w.reps} reps, ${w.clean_percent}% clean. ${week.next_step}`;
  $("checkin").hidden = !info.checkin; $("hearWeek").hidden = !w.sets || !info.voice;
  $("week").hidden = false;
  if (info.report && $("pin").value) fetch("api/week", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: $("pin").value, sets: all }) }).catch(() => {});
}

/* The weekly check-in: a real conversation, run by Sarvam Voice Agents. */
let talking = null;
async function hangUp(text = "Check-in over.") {
  const old = talking;
  if (!old) return;
  talking = null; clearTimeout(old.limit);
  $("checkin").textContent = "Start my weekly check-in"; $("mic").disabled = $("log").disabled = false;
  $("hearing").textContent = text;
  try { await old.agent?.stop(); } catch { /* already closed */ }
}

async function checkIn() {
  if (talking) return hangUp();
  if (active() || cam?.on) return;
  wake(); silence(); ears?.stop();
  const mine = talking = { limit: setTimeout(() => mine === talking && hangUp("That's all the time for this check-in."), info.checkin * 1000) };
  $("checkin").textContent = "End the check-in"; $("mic").disabled = $("log").disabled = true;
  $("hearing").textContent = "Calling the coach…";
  try {
    await showWeek();
    const { ConversationAgent, BrowserAudioInterface, InteractionType } = await import("./vendor/agents/agents.js");
    if (mine !== talking) return;
    mine.agent = new ConversationAgent({
      apiKey: "kept-on-the-server", baseUrl: new URL("api/agent/", location.href).href, platform: "browser", audioInterface: new BrowserAudioInterface(),
      config: { org_id: "-", workspace_id: "-", app_id: "-", user_identifier_type: "custom", user_identifier: "visitor", interaction_type: InteractionType.CALL,
        input_sample_rate: 16000, output_sample_rate: 16000, agent_variables: { week: week?.spoken || "No sets recorded this week." } },
      transcriptCallback: async m => {
        const text = (m.content ?? m.text ?? "").trim();
        if (!text || mine !== talking) return;
        if (m.role !== "user") return void bubble("coach", text);
        bubble("me", text);
        const r = await fetch("api/level", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
        const { level } = await r.json();
        if (["sos", "red", "care"].includes(level) && mine === talking) {     // the fixed rules take over from the agent
          await hangUp(""); $("chat").lastElementChild?.remove(); history_.pop();
          await heard(text, { level }, true);
        }
      },
      endCallback: async () => { if (mine === talking) hangUp(); },
    });
    await mine.agent.start();
    if (!await mine.agent.waitForConnect(12)) throw new Error("The check-in didn't connect. Try again.");
    if (mine === talking) $("hearing").textContent = "You're talking to the coach. Just speak.";
  } catch (e) {
    let text = e.message || "";
    try { text = JSON.parse(text.slice(text.indexOf("{"))).error || text; } catch { /* plain words */ }
    if (mine === talking) hangUp(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it in the address bar." : text || "The check-in didn't start. Try again.");
  }
}

function showHow() {
  $("how").hidden = !info.how.length;
  if (!info.how.length) return;
  $("howLang").replaceChildren(...info.how.map(code => new Option(info.languages[code], code)));
  const pick = () => { $("howVideo").src = `how/${$("howLang").value}.mp4`; };
  $("howLang").value = info.how.includes(lang) ? lang : info.how[0]; pick(); $("howLang").onchange = pick;
}

async function message() { offering = false; $("hearing").textContent = "Telling your contact…"; $("hearing").textContent = outcome(await tell("symptoms")); }

$("cam").onclick = openCamera;
$("hands").onclick = () => { hands = !hands; store.set("hands free", hands ? "on" : "off"); showHands(); note(hands ? "Say start, stop, skip, repeat, how many or record me. Short words only, in any of the 11 languages." : ""); if (hands && cam) handsFree(cam); else ears?.stop(); };
$("rec").onclick = () => record(!cam?.clips.asked);
$("flip").onclick = () => { facing = facing === "user" ? "environment" : "user"; closeCamera(); openCamera(); };
$("setBtn").onclick = endSet;
$("sos").onclick = () => ring("asked");
$("big").onclick = big.toggle;
$("mic").onclick = () => micOn ? ears.stop() : hear(8);
$("type").onsubmit = async e => {
  e.preventDefault();
  const text = $("typed").value.trim();
  if (!text) return;
  $("typed").value = "";
  ask(text);
};
async function ask(text) {
  wake();
  try { await heard(text, null, false); } catch (x) { $("hearing").textContent = x.message || "That didn't work. Try again."; $("typed").value ||= text; }
}
const suggestions = () => $("starters").replaceChildren(...STARTERS[lang].map(text => Object.assign(document.createElement("button"), { type: "button", textContent: text, lang: lang.slice(0, 2), onclick: () => ask(text) })));
$("log").onclick = logSet;
$("checkin").onclick = checkIn;
$("planFile").onchange = e => { readPlan(e.target.files[0]); e.target.value = ""; };
$("alarmOkay").onclick = okay;
$("alarmHelp").onclick = () => ring();
$("you").onsubmit = e => { e.preventDefault(); save(); };

/* Every field also keeps itself. This says so, and finds out whether the PIN is right before an emergency does. */
async function save() {
  for (const id of ["goal", "food"]) store.set(`my ${id}`, $(id).value);
  store.set("alert place", $("place").value.trim()); store.set("alert pin", $("pin").value);
  const said = t => { $("saved").textContent = t; };
  if (store.get("alert place") !== $("place").value.trim()) return said("This browser is blocking storage, so nothing could be saved. Turn off private browsing and try again.");
  if ($("pinRow").hidden) return said("Saved on this device. No contact is set up on this copy of the app, so only the siren will sound.");
  if (!$("pin").value) return said("Saved on this device. Without a PIN the siren still sounds, but no message is sent.");
  said("Saved. Checking the PIN…"); $("save").disabled = true;
  try {
    const r = await fetch("api/pin", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin: $("pin").value }), signal: AbortSignal.timeout(20000) }), got = await r.json();
    if (!r.ok) throw 0;
    said(got.right ? `Saved on this device, and the PIN is right.${info.alerts.length ? ` Your contact will be told by ${info.alerts.join(" and ")}.` : " No contact is linked yet, so only the siren will sound."}`
      : "Saved on this device, but that PIN isn't right. The siren still sounds, but no message is sent.");
    if (got.right) showWeek();
  } catch { said("Saved on this device. The PIN couldn't be checked, so try again when you're online."); }
  finally { $("save").disabled = false; }
}

$("file").onchange = e => e.target.files[0] && choose(e.target.files[0], e.target.files[0].name);
$("sample").onclick = () => choose("sample", "Sample video");
$("go").onclick = () => start(); $("again").onclick = () => start(); $("other").onclick = () => { note(); reset(); };
$("pause").onclick = () => {
  stopped = !stopped;
  if (stopped) video.pause(); else if (!held) video.play();
  $("pause").textContent = stopped ? "Continue" : "Pause";
};
video.onended = () => {
  if (cam) return;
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
  store.set("language", lang); meet();
  if (!$("go").hidden || !$("controls").hidden) note(await loadVoice());
};

/* Without the settings nothing works, so say so and offer another try. */
async function getInfo() {
  for (let n = 0; ; n++) {
    try {
      const r = await fetch("api/info", { signal: AbortSignal.timeout(70000) });   // a sleeping free host can take a minute
      if (r.ok) return await r.json();
    } catch { /* try again below */ }
    if (n < 2) { await new Promise(done => setTimeout(done, 1000 * (n + 1))); continue; }
    const box = Object.assign(document.createElement("p"), { className: "broken", textContent: "Can't reach the coach. Check your connection." });
    const again = Object.assign(document.createElement("button"), { className: "plain", textContent: "Try again" });
    box.setAttribute("role", "alert"); again.style.pointerEvents = "auto";
    box.append(again); document.querySelector("header").after(box);
    await new Promise(done => { again.onclick = done; });
    box.remove(); n = -1;
  }
}
info = await getInfo();
$("lang").replaceChildren(...Object.entries(info.languages).map(([code, name]) => new Option(name, code)));
for (const [key, name] of Object.entries(info.exercises)) {
  const label = document.createElement("label"), input = document.createElement("input");
  Object.assign(input, { type: "radio", name: "lift", value: key, checked: key === lift });
  input.onchange = () => {
    lift = key; note();
    if (cam) { stop(); lookOut(); $("go").hidden = false; $("go").textContent = "Start the set"; call("Ready.", LIFTS[lift].film); loadVoice(); } else reset(); $("weight").value = store.get(`weight ${lift}`) || ""; suggest(); tools.lifted();
  };
  label.append(input, name); $("lifts").append(label);
}
$("level").replaceChildren(...Object.entries(info.levels).map(([key, name]) => new Option(name.toLowerCase(), key)));
$("level").value = store.get("level") in info.levels ? store.get("level") : "strict";
$("level").onchange = async () => { store.set("level", $("level").value); if (!$("go").hidden) note(await loadVoice()); };
loadOwn({ info, keep: store, lang: () => lang, coach: () => coach, pickCoach: id => pickCoach(id) });
if (store.get("who") in info.people) coach = store.get("who");
const meet = () => { speakAs(who()); suggestions(); $("whomFace").innerHTML = face(coach); $("whomName").textContent = who().name; $("whomTongue").textContent = `Speaks ${info.languages[lang]}`; $("who").textContent = coach === "coach" ? "the coach" : who().name; };
async function pickCoach(id) { coach = id; store.set("who", id); meet(); if (!$("go").hidden) note(await loadVoice()); }
$("who").onclick = $("whomChange").onclick = () => { tools.open("coach"); $("tool-coach").scrollIntoView({ block: "nearest" }); };
$("target").value = store.get("target") || 8;
$("target").onchange = () => { $("target").value = target(); store.set("target", target()); if (!reps.length) rack(); };
$("weight").value = store.get(`weight ${lift}`) || "";
$("weight").onchange = () => { store.set(`weight ${lift}`, weight() || ""); suggest(); };
let typing;
$("weight").oninput = () => { clearTimeout(typing); typing = setTimeout(suggest, 350); };     // once they pause, not on every key
$("forget").onclick = () => { forget(); suggest(); showWeek(); };
$("setup").onsubmit = e => e.preventDefault();
$("feel").append(...[5, 6, 7, 8, 9, 10].map(n => Object.assign(document.createElement("button"), { textContent: n, onclick: () => felt(n) })));
const kept = store.get("language"); if (info.languages[kept]) $("lang").value = lang = kept;
meet();
setUp(info.safety, () => { hangUp(""); return ears; }, () => { if (cam && !cam.on) $("hearing").textContent = "Tap the button when you want to talk."; });
for (const id of ["goal", "food"]) { $(id).value = store.get(`my ${id}`) || ""; $(id).onchange = () => store.set(`my ${id}`, $(id).value); }
$("place").value = store.get("alert place") || ""; $("place").onchange = () => store.set("alert place", $("place").value.trim());
$("pin").value = store.get("alert pin") || ""; $("pin").onchange = () => store.set("alert pin", $("pin").value);
$("pinRow").hidden = !info.alerts.length && !info.report; $("testAlert").hidden = !info.alerts.length;
$("contact").textContent = info.alerts.length ? `Alerts go to one contact by ${info.alerts.join(" and ")}. Enter the PIN to link this device. Without it, the siren still sounds but no message is sent.`
  : "No contact is set up on this copy of the app. The siren still sounds, and you'll see the message a contact would get.";
$("testAlert").onclick = async () => { $("contact").textContent = "Sending…"; $("contact").textContent = outcome(await tell("test")); };
const lent = { info, keep: store, open: tools.open, coach: () => coach, pickCoach, camera: openCamera, big,
  hear: async (id, l) => {
    if (cam?.on || active()) return;
    wake(); silence(); speakAs(info.people[id]);
    try { for (const [key, tone] of [["open_ready", "steady"], ["last_one", "hype"]]) { const k = info.people[id].own.includes(key) ? `${id}.${key}` : key; await sayLine(address(info, l, k, tone), info.lines[k][l], l); } }
    finally { speakAs(who()); }
  },
  keepClips, lang: () => lang, lift: () => lift, eats: () => $("food").value, setUp: setUpSet,
  listen: listenOnce, listening: () => micOn, stopListening: () => ears?.stop(),
  speak: (sound, text, language) => { if (!cam?.on && !active()) { wake(); return sayLine(withVoice(sound, language), text, language); } },
  line: (sound, text, language) => active() ? Promise.resolve() : (wake(), sayLine(sound, text, language)), quiet: () => { silence(); ears?.stop(); }, order: listenForOrder,
  alert: async () => outcome(await tell("symptoms")),
  serious: answer => { $("talk").scrollIntoView({ block: "nearest" }); wake(); replied(answer, true); } };
tools.setUp(lent);
document.body.classList.remove("loading");
showPlan();
/* Installing it as an app. iPhones have no button for this, so they get the steps. */
navigator.serviceWorker?.register("sw.js").catch(() => { /* it works without */ });
let offer = null;
const installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone, apple = /iphone|ipad/i.test(navigator.userAgent);
addEventListener("beforeinstallprompt", e => { e.preventDefault(); offer = e; $("install").hidden = false; });
$("install").hidden = installed || !apple;
$("install").onclick = async () => { if (!offer) return void ($("installHow").textContent = "Tap Share, then Add to Home Screen."); offer.prompt(); if ((await offer.userChoice).outcome === "accepted") $("install").hidden = true; offer = null; };
showHow();
reset();
suggest();
showWeek();
tour.setUp(lent, !sets().length);

/* The body tracker is about 12 MB. Fetch it while the visitor reads, so the camera starts sooner. Not on a slow or metered connection. */
const line_ = navigator.connection;
if (!line_?.saveData && line_?.type !== "cellular" && !/2g|3g/.test(line_?.effectiveType || ""))
  setTimeout(() => { for (const f of ["pose_solution_packed_assets.data", wasSlow() ? "pose_landmark_lite.tflite" : "pose_landmark_full.tflite", "pose_solution_simd_wasm_bin.wasm"])
    fetch(`vendor/pose/${f}`, { priority: "low" }).then(r => r.blob()).catch(() => {}); }, 2500);
