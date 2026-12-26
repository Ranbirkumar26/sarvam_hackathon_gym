import { pickedVoice, preload, say, silence } from "./sound.js";

const $ = id => document.getElementById(id);
/* The situations a set can bring, roughly in the order they happen. */
const MOMENTS = level => [
  ["Easy rep", [["count_3", "count"]]],
  ["Medium effort, clean rep", [["count_6", "count"], ["steady_2", "steady"]]],
  ["High effort, clean rep", [["hype_2", "hype"]], 9],
  ["Stuck halfway up", [["push_1", "grind"]], 10],
  ["One rep to go, nearly spent", [["last_one", "hype"]], 10],
  ["Form slips once", [["shallow_1", "fix"]]],
  ["Same mistake again and again", [[`again_${level}`, `scold_${level}`], ["shallow_2", "again"]]],
  ["Form slips when the set is hard", [["lean_1", "strict"], ["then_push", "hype"]], 8.5],
  ["Mistake fixed", [["fixed", "praise"]]],
  ["Target hit after a hard set", [["target_high", "proud"]]],
  ["Target missed, but nothing left", [["missed_high", "proud"]]],
  ["Target missed, and it was easy", [[`missed_low_${level}`, `scold_${level}`]]],
  ["At the limit", [["spent_1", "rest"]]],
];
const MARKS = ["Rate it", "Good", "Not angry enough", "Too much", "Too slow", "Too fast", "Too flat", "Sounds distorted", "Wrong words", "Mispronounced"];
const marks = {};
const info = await (await fetch("api/info")).json();
let turn = 0;

const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage is off */ } } };
const problem = (text = "") => { $("note").textContent = text; $("note").classList.toggle("bad", !!text); };
const lang = () => $("lang").value;
/* The same rule as strain() in live/tones.py. */
const strain = (tone, rpe = 8.5) => {
  const base = info.strain[tone];
  return ["hype", "grind"].includes(tone) ? Math.min(1, base + (rpe - 8.5) / 1.5 * .3) : base;
};

function hush() {
  turn++; silence();
  document.querySelectorAll("tr.on").forEach(row => row.classList.remove("on"));
}

async function play(row, clips, rpe) {
  hush();
  const mine = turn;
  row.classList.add("on"); problem();
  const bad = await preload(info, lang(), clips);
  if (mine !== turn) return false;
  if (bad) { problem(bad); row.classList.remove("on"); return false; }
  await say(info, lang(), clips.map(([key, tone]) => ({ key, tone, strain: strain(tone, rpe) })));
  row.classList.remove("on");
  if (mine === turn && (await (await fetch("api/info")).json()).flat)
    problem("This Sarvam model ignores tone settings, so the lines sound flatter than they should. Set SARVAM_TTS_MODEL=bulbul:v4-flash in .env.");
  return mine === turn;
}

function rows() {
  hush();
  $("moments").replaceChildren(...MOMENTS($("level").value).map(([when, clips, rpe]) => {
    const row = document.createElement("tr"), id = `${lang()} ${$("voice").value}, ${when} (${clips.map(c => c[1]).join(" + ")})`;
    const cells = [0, 1, 2].map(() => row.insertCell());
    const button = Object.assign(document.createElement("button"), { className: "plain", textContent: "Play" });
    button.setAttribute("aria-label", `Play: ${when}`);
    button.onclick = () => play(row, clips, rpe);
    row.play = button.onclick;
    const about = Object.assign(document.createElement("small"), { textContent: when });
    const line = Object.assign(document.createElement("strong"), { textContent: clips.map(([key]) => info.lines[key][lang()]).join(" "), lang: lang().slice(0, 2) });
    const mark = document.createElement("select");
    mark.setAttribute("aria-label", `How it sounds: ${when}`);
    mark.append(...MARKS.map(m => new Option(m))); mark.value = marks[id] || MARKS[0];
    mark.onchange = () => { marks[id] = mark.value; };
    cells[0].append(button); cells[1].append(about, line); cells[2].append(mark);
    return row;
  }));
}

function voices() {
  $("voice").replaceChildren(...info.voices[lang()].map(v => new Option(v)));
  $("voice").value = pickedVoice(info, lang());
  rows();
}

$("lang").replaceChildren(...Object.entries(info.languages).map(([code, name]) => new Option(name, code)));
$("level").replaceChildren(...Object.entries(info.levels).map(([key, name]) => new Option(name, key)));
if (info.languages[store.get("language")]) $("lang").value = store.get("language");
$("level").value = store.get("level") in info.levels ? store.get("level") : "strict";
$("lang").onchange = () => { store.set("language", lang()); voices(); };
$("voice").onchange = () => { store.set(`coach ${lang()}`, $("voice").value); rows(); };
$("level").onchange = () => { store.set("level", $("level").value); rows(); };
$("all").onclick = async () => { for (const row of [...$("moments").rows]) if (!await row.play()) break; };
$("copy").onclick = async () => {
  const text = Object.entries(marks).filter(([, m]) => m !== MARKS[0]).map(([id, m]) => `${id}: ${m}`).join("\n");
  if (!text) { $("copied").textContent = "Mark at least one line first."; return; }
  try { await navigator.clipboard.writeText(text); $("copied").textContent = "Copied. Paste it to whoever is tuning the voice."; }
  catch { $("copied").textContent = text; }
};
voices();
if (!info.voice) problem("Add your Sarvam key to .env and restart the app to hear these.");
