/* The coach a visitor makes up. The server writes and signs the lines, and this browser keeps them. */
const $ = id => document.getElementById(id);
let app, info, mine = null;
export const IDEAS = [["Dada, the old wrestler", "A retired village wrestler who tells everyone how strong people were in his time"], ["Commentator Bittu", "An excited cricket commentator who calls every rep like the last over"],
  ["Mission Control", "A calm space centre controller counting down to launch"], ["Hostel senior", "A lazy college senior who acts tough but is secretly kind"]];

function put() {
  if (!mine) { delete info.people.own; return; }
  for (const [k, v] of Object.entries(mine.lines)) info.lines[`own.${k}`] = { [mine.language]: v.text };
  info.people.own = { name: mine.name, about: mine.about, voices: { [mine.language]: mine.voice }, get own() { return app.lang() === mine.language ? Object.keys(mine.lines) : []; } };
}
/* Where a line's sound comes from. */
export function address(key, lang, tone, voice) {
  const l = mine.lines[key.slice(4)];
  return `own/${lang}.wav?${new URLSearchParams({ text: l.text, sign: l.sign, tone, voice, speed: mine.speed })}`;
}
export const stamp = () => mine?.at || "";
/* The server sends the usual words. These are swapped for the made-up coach's own. */
export function dress(cue, lang) {
  if (!cue || !mine || app.coach() !== "own" || lang !== mine.language) return cue;
  let say = cue.say[lang];
  const clips = cue.clips.map(c => { const l = mine.lines[c.key]; if (!l) return c; say = say.replace(info.lines[c.key][lang], () => l.text); return { ...c, key: `own.${c.key}` }; });
  return { ...cue, clips, say: { ...cue.say, [lang]: say } };
}

function fill() {
  const lang = app.lang();
  $("ownVoice").replaceChildren(...info.voices[lang].map(v => new Option(v, v)));
  $("ownName").value ||= mine?.name || ""; $("ownAbout").value ||= mine?.about || "";
  if (mine?.language === lang) $("ownVoice").value = mine.voice;
  if (mine) $("ownSpeed").value = mine.speed;
  $("ownIn").textContent = info.languages[lang];
  $("ownRemove").hidden = !mine; $("ownGo").textContent = mine ? "Write new lines" : "Make my coach";
}
async function create(e, redraw) {
  e.preventDefault();
  const parts = [...$("ownForm").querySelectorAll("button, input, select")]; parts.forEach(p => { p.disabled = true; });
  $("ownNote").textContent = "Writing their lines and checking them. This takes about 20 seconds.";
  try {
    const r = await fetch("api/own-coach", { method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(90000), body: JSON.stringify({ name: $("ownName").value, about: $("ownAbout").value, language: app.lang() }) });
    const got = await r.json();
    if (!r.ok) throw new Error(got.error);
    mine = { ...got, voice: $("ownVoice").value, speed: $("ownSpeed").value, at: Date.now() };
    app.keep.set("my coach", JSON.stringify(mine)); put(); app.pickCoach("own"); redraw();
    $("ownNote").textContent = `${mine.name} is your coach now. Some lines: ${["open_ready", "last_one", "target_high"].map(k => mine.lines[k]?.text).filter(Boolean).map(t => `“${t}”`).join(" ")}`;
  } catch (x) { $("ownNote").textContent = x instanceof TypeError || x.name === "TimeoutError" ? "I couldn't reach the coach. Check the connection and try again." : x.message; }
  finally { parts.forEach(p => { p.disabled = false; }); fill(); }
}
/* A different voice or speed needs no new words. */
function tune() { if (!mine || mine.language !== app.lang()) return; mine = { ...mine, voice: $("ownVoice").value, speed: $("ownSpeed").value, at: Date.now() }; app.keep.set("my coach", JSON.stringify(mine)); put(); if (app.coach() === "own") app.pickCoach("own"); }

export function load(lent) {
  app = lent; info = lent.info;
  try { const kept = JSON.parse(app.keep.get("my coach") || "null"); if (kept?.lines && info.voices[kept.language]?.includes(kept.voice)) mine = kept; } catch { /* not readable: start without one */ }
  put();
}
export function setUp(redraw) {
  $("ownIdeas").replaceChildren(...IDEAS.map(([name, about]) => Object.assign(document.createElement("button"), { type: "button", textContent: name, onclick: () => { $("ownName").value = name; $("ownAbout").value = about; } })));
  $("ownForm").onsubmit = e => create(e, redraw);
  $("ownVoice").onchange = $("ownSpeed").onchange = tune;
  $("ownRemove").onclick = () => { mine = null; app.keep.set("my coach", "null"); if (app.coach() === "own") app.pickCoach("coach"); put(); $("ownName").value = $("ownAbout").value = ""; $("ownNote").textContent = "Removed."; fill(); redraw(); };
  return fill;
}
