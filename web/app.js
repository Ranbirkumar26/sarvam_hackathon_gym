const $ = id => document.getElementById(id);
const video = $("video"), overlay = $("overlay"), pen = overlay.getContext("2d");
// MediaPipe's numbers for the eight joints, in the order the server expects.
const JOINTS = [11, 12, 23, 24, 25, 26, 27, 28];
const [LS, RS, LH, RH, LK, RK, LA, RA] = JOINTS.keys();
const TORSO = [[LS, RS], [LH, RH], [LS, LH], [RS, RH]];
const LEGS = [[LH, LK], [RH, RK], [LK, LA], [RK, RA]];
const COLOUR = { fix: "#c22f25", good: "#17794a", blue: "#1c4e9d", yellow: "#f3b90c" };

let info, lang = "en-IN", pose, latest = null, socket, reps = [], url = null;
let run = 0;            // goes up on every restart, so late answers from the last run are ignored
let busy = false, waiting = 0, ended = false, flash = null, unseenSince = null, viewShown = "";
const sounds = new Map();
let audio, playing;

const note = (text = "", bad = false) => { $("note").textContent = text; $("note").classList.toggle("bad", bad); };

function call(say, why, mood = "") {
  $("call").className = `call ${mood}`;
  $("say").textContent = say; $("why").textContent = why;
  $("say").lang = $("why").lang = lang.slice(0, 2);
}

/* Voice: every line is fetched before the set starts, so speaking is instant. */
async function loadVoice() {
  if (!info.voice) return "Using this browser's voice. Add a Sarvam key to .env for the real coach.";
  let problem = "";
  const wanted = lang;
  await Promise.all(Object.keys(info.lines).filter(k => !sounds.has(wanted + k)).map(async key => {
    try {
      const r = await fetch(`voice/${wanted}/${key}.wav`);
      if (!r.ok) throw new Error((await r.json()).error);
      sounds.set(wanted + key, await audio.decodeAudioData(await r.arrayBuffer()));
    } catch (e) { problem = e.message; }
  }));
  return problem && `${problem} Using this browser's voice for missing lines.`;
}

function speak(key) {
  const sound = sounds.get(lang + key);
  playing?.stop(); playing = null;
  window.speechSynthesis?.cancel();
  if (sound) {
    playing = audio.createBufferSource();
    playing.buffer = sound; playing.connect(audio.destination); playing.start();
  } else if (window.speechSynthesis) {
    const u = new SpeechSynthesisUtterance(info.lines[key][lang]);
    u.lang = lang; u.rate = 1.1; speechSynthesis.speak(u);
  }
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

async function choose(source, name) {
  stop();
  if (url) URL.revokeObjectURL(url);
  url = source instanceof Blob ? URL.createObjectURL(source) : null;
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
    video.src = url || source;
    await ready;
    if (!video.videoWidth) throw new Error("That file has no picture. Choose a video.");
    audio ??= new AudioContext();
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
  $("drop").hidden = false; $("sample").hidden = !info.sample; $("file").value = "";
  reps = []; $("reps").replaceChildren(); $("checks").replaceChildren(); viewShown = ""; gauge(null);
  call("Every rep gets a call before the next one starts.",
       "Film from the side to check depth and back. Film from the front, feet in frame, to check knees.");
}

function stop() {
  run++;
  video.pause();
  if (socket) { socket.onclose = null; socket.close(); socket = null; }
  playing?.stop(); playing = null;
  window.speechSynthesis?.cancel();
}

async function start() {
  stop();
  const mine = run;
  reps = []; ended = false; waiting = 0; flash = null; unseenSince = null; viewShown = "";
  $("reps").replaceChildren(); $("checks").replaceChildren(); gauge(null);
  $("go").hidden = true; $("controls").hidden = false; $("pause").textContent = "Pause"; $("pause").disabled = false;
  call("Watching.", "The first call comes when you finish your first rep.");
  audio.resume();
  video.playbackRate = 1; video.currentTime = 0;
  pace.t = null;
  pose.reset(); latest = null;
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/live`);
  socket = ws;
  ws.onmessage = m => { if (mine === run) answer(JSON.parse(m.data)); };
  ws.onclose = () => { if (mine === run) { stop(); $("pause").disabled = true; note("Lost the connection to the coach. Check that the app is still running, then start over.", true); } };
  await new Promise(open => { ws.onopen = open; });
  if (mine !== run) return;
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
    if (busy) return;    // still on the last frame: skip this one and stay in step with the video
    busy = true;
    try {
      await pose.send({ image: video });
      if (mine !== run) return;
      const p = joints();
      draw(p);
      if (socket?.readyState === 1) {
        waiting++;
        socket.send(JSON.stringify({ t, p: p && p.flatMap(j => [j.x * video.videoWidth / video.videoHeight, j.y, j.v]).map(n => +n.toFixed(4)) }));
      }
      keepUp(t);
    } finally { busy = false; }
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
  waiting--;
  if (m.phase === "finding") {
    unseenSince ??= m.t;
    if (m.t - unseenSince > 2) note("I can't see your shoulders, hips and knees. Step back so they're all in frame.", true);
  } else if (unseenSince !== null) { unseenSince = null; if ($("note").classList.contains("bad")) note(); }
  if (m.view) checks(m);
  gauge(m.depth);
  if (m.rep) finish(m.rep);
  if (ended && !waiting) summary();
}

function finish(rep) {
  const { cue } = rep, mood = cue.issue ? "fix" : "good";
  speak(cue.key);
  rep.lag = Math.max(0, video.currentTime - rep.end) / video.playbackRate;
  reps.push(rep);
  call(cue.say[lang], cue.why[lang], mood);
  flash = cue.issue && { issue: cue.issue, until: performance.now() + 1200 };
  const li = document.createElement("li");
  li.className = mood;
  const n = document.createElement("span"), what = document.createElement("strong"), why = document.createElement("small");
  n.className = "n"; n.textContent = rep.counted ? rep.number : "–";
  what.textContent = cue.key.startsWith("count_") && rep.sure ? info.lines.clean[lang] : cue.say[lang];
  what.lang = why.lang = lang.slice(0, 2);
  why.textContent = `${cue.why[lang]} Called after ${rep.lag.toFixed(1)} s.`;
  li.append(n, what, why);
  $("reps").prepend(li);
}

function checks({ view, checks: c }) {
  const key = view + JSON.stringify(c);
  if (key === viewShown) return;
  viewShown = key;
  const items = [["Depth", true, "checking"], ["Speed", true, "checking"],
    ["Back", c.back, c.back ? "checking" : "film from the side"],
    ["Knees", c.knees, c.knees ? "checking" : view === "front" ? "get your feet in frame" : "film from the front"]];
  $("checks").replaceChildren(...items.map(([name, on, text]) => {
    const li = document.createElement("li"), b = document.createElement("b");
    b.textContent = name; li.append(b, ` ${text}`); li.className = on ? "" : "off";
    return li;
  }));
}

function summary() {
  ended = false;
  stop();
  $("pause").disabled = true; $("progress").value = 1;
  const done = reps.filter(r => r.counted), count = {};
  for (const r of reps) if (r.cue.issue) count[r.cue.issue] = (count[r.cue.issue] || 0) + 1;
  const [worst] = Object.entries(count).sort((a, b) => b[1] - a[1]);
  if (!reps.length) return call("No squats found.", "Use a video where shoulders, hips and knees stay in frame, and you stand up fully between reps.");
  const clean = done.filter(r => r.sure && !r.cue.issue).length;
  const last = worst && reps.findLast(r => r.cue.issue === worst[0]);
  call(`${done.length} ${done.length === 1 ? "rep" : "reps"}, ${clean} clean.`,
       last ? `Work on this next: ${last.cue.say[lang]} It came up ${worst[1]} ${worst[1] === 1 ? "time" : "times"}.`
            : "Nothing to fix in what this camera angle can show.");
}

/* The skeleton, and a line at knee height: get your hips down to it. */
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
  lines(LEGS, hot === "knees");
  const knee = p[LK].v > p[RK].v ? LK : RK, hip = knee === LK ? LH : RH;
  if (p[knee].v < .4) return;
  const [, ky] = at(knee), [hx, hy] = at(hip), reach = h * .22;
  const deep = hy >= ky;
  pen.lineWidth = size; pen.setLineDash([size * 3, size * 2.5]);
  pen.strokeStyle = hot === "shallow" || hot === "partial" ? "#ff4a3d" : deep ? "#43d68a" : COLOUR.yellow;
  pen.beginPath(); pen.moveTo(hx - reach, ky); pen.lineTo(hx + reach, ky); pen.stroke(); pen.setLineDash([]);
  pen.fillStyle = deep ? "#43d68a" : COLOUR.yellow;
  pen.beginPath(); pen.arc(hx, hy, size * 2.4, 0, 7); pen.fill();
}

/* Depth gauge: 1 is standing, 0 is hips level with knees. Every rep leaves a mark where it turned. */
const NS = "http://www.w3.org/2000/svg";
const yOf = d => 40 + (1.05 - Math.max(-.6, Math.min(1.05, d))) / 1.65 * 520;
function gauge(depth) {
  const parts = [];
  const add = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text) e.textContent = text;
    parts.push(e);
  };
  add("rect", { x: 44, y: 40, width: 32, height: 520, fill: "#f3f6f7", stroke: "#b4c0c7" });
  add("rect", { x: 44, y: yOf(.15), width: 32, height: 560 - yOf(.15), fill: "#bfe0cf" });
  add("text", { x: 60, y: 28, "text-anchor": "middle" }, "Standing");
  add("text", { x: 60, y: 580, "text-anchor": "middle" }, "Deep");
  add("line", { x1: 36, x2: 84, y1: yOf(0), y2: yOf(0), stroke: "#14212b", "stroke-width": 2 });
  add("text", { x: 0, y: yOf(0) - 6 }, "Knee"); add("text", { x: 0, y: yOf(0) + 12 }, "height");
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
  if (video.paused) { video.play(); $("pause").textContent = "Pause"; } else { video.pause(); $("pause").textContent = "Continue"; }
};
video.onended = () => { ended = true; setTimeout(() => ended && summary(), 800); };
for (const [name, on] of [["dragover", true], ["dragleave", false], ["drop", false]])
  $("drop").addEventListener(name, e => {
    e.preventDefault(); $("drop").classList.toggle("over", on);
    if (name === "drop" && e.dataTransfer.files[0]) choose(e.dataTransfer.files[0], e.dataTransfer.files[0].name);
  });
$("lang").onchange = async e => {
  lang = e.target.value;
  if (audio) note(await loadVoice());
};

info = await (await fetch("api/info")).json();
$("lang").replaceChildren(...Object.entries(info.languages).map(([code, name]) => new Option(name, code)));
$("sample").hidden = !info.sample;
gauge(null);
