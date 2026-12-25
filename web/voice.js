const $ = id => document.getElementById(id);
const MOMENTS = [
  ["count", "count_3", "Counting a good rep", "quick and steady"],
  ["fix", "shallow_1", "First time something is wrong", "firm and clear"],
  ["again", "bench_shallow_2", "Same mistake again", "slower and stronger"],
  ["praise", "fixed", "You fixed it", "bright"],
  ["push", "slowing_1", "Last rep, tired", "loud"],
  ["rest", "spent_1", "Time to stop", "calm and low"],
];
const MARKS = ["Rate it", "Good", "Too slow", "Too fast", "Too flat", "Too loud", "Too quiet", "Wrong words", "Mispronounced"];
const marks = {};
const info = await (await fetch("api/info")).json();
let playing = null, turn = 0;

const keep = (name, value) => { try { localStorage.setItem(name, value); } catch { /* storage is off */ } };
const kept = name => { try { return localStorage.getItem(name); } catch { return null; } };
const problem = (text = "") => { $("note").textContent = text; $("note").classList.toggle("bad", !!text); };
const lang = () => $("lang").value, voice = () => $("voice").value;

function silence() {
  turn++; playing?.pause(); playing = null;
  document.querySelectorAll("tr.on").forEach(row => row.classList.remove("on"));
}

async function play(row, key) {
  silence();
  const mine = turn;
  row.classList.add("on"); problem();
  try {
    const r = await fetch(`voice/${lang()}/${key}.wav?speaker=${voice()}`);
    if (!r.ok) throw new Error((await r.json()).error);
    const src = URL.createObjectURL(await r.blob());
    if (mine !== turn) return false;
    playing = new Audio(src);
    await new Promise((done, failed) => { playing.onended = playing.onpause = done; playing.onerror = failed; playing.play().catch(failed); });
    URL.revokeObjectURL(src);
    if ((await (await fetch("api/info")).json()).flat) problem("This Sarvam model ignores tone settings, so every line sounds the same. Set SARVAM_TTS_MODEL=bulbul:v4-flash in .env.");
  } catch (e) {
    if (mine === turn) problem(e.message || "That line didn't play.");
    row.classList.remove("on");
    return false;
  }
  row.classList.remove("on");
  return mine === turn;
}

function rows() {
  silence();
  $("moments").replaceChildren(...MOMENTS.map(([tone, key, when, how]) => {
    const row = document.createElement("tr"), id = `${lang()} ${voice()} ${tone}`;
    const cells = [0, 1, 2].map(() => row.insertCell());
    const button = Object.assign(document.createElement("button"), { className: "plain", textContent: "Play" });
    button.setAttribute("aria-label", `Play: ${when}`);
    button.onclick = () => play(row, key);
    const line = Object.assign(document.createElement("strong"), { textContent: info.lines[key][lang()], lang: lang().slice(0, 2) });
    const s = info.settings[tone];
    const about = Object.assign(document.createElement("small"), { textContent: `${when}: ${how}. Speed ${s.pace}, pitch ${s.pitch}, loudness ${s.loudness}.` });
    const mark = document.createElement("select");
    mark.setAttribute("aria-label", `How it sounds: ${when}`);
    mark.append(...MARKS.map(m => new Option(m))); mark.value = marks[id] || MARKS[0];
    mark.onchange = () => { marks[id] = mark.value; };
    cells[0].append(button); cells[1].append(line, about); cells[2].append(mark);
    return row;
  }));
}

function voices() {
  $("voice").replaceChildren(...info.voices[lang()].map(v => {
    const [name, , style] = v.split("_");
    return new Option(`${name[0].toUpperCase()}${name.slice(1)} (${style})`, v);
  }));
  const picked = kept(`voice ${lang()}`);
  if (info.voices[lang()].includes(picked)) $("voice").value = picked;
  rows();
}

$("lang").replaceChildren(...Object.entries(info.languages).map(([code, name]) => new Option(name, code)));
if (info.languages[kept("language")]) $("lang").value = kept("language");
$("lang").onchange = () => { keep("language", lang()); voices(); };
$("voice").onchange = () => { keep(`voice ${lang()}`, voice()); rows(); };
$("all").onclick = async () => { for (const [i, row] of [...$("moments").rows].entries()) if (!await play(row, MOMENTS[i][1])) break; };
$("copy").onclick = async () => {
  const text = Object.entries(marks).filter(([, m]) => m !== MARKS[0]).map(([id, m]) => `${id}: ${m}`).join("\n");
  if (!text) { $("copied").textContent = "Mark at least one line first."; return; }
  try { await navigator.clipboard.writeText(text); $("copied").textContent = "Copied. Paste it to whoever is tuning the voice."; }
  catch { $("copied").textContent = text; }
};
voices();
if (!info.voice) problem("Add your Sarvam key to .env and restart the app to hear these.");
