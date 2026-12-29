/* The list of kept clips, under Progress: watch one, write what hurt, share it or delete it. */
import { all, change, remove, removeAll } from "./clips.js";

const $ = id => document.getElementById(id);
const make = (tag, text = "", more = {}) => Object.assign(document.createElement(tag), { textContent: text, ...more });
let app, urls = [];
const KIND = { fault: "Called wrong", pain: "You said something hurt", asked: "You recorded this" };

const when = at => new Date(at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const title = c => [app.info.exercises[c.lift], c.rep && `rep ${c.rep}`, c.weight && `${c.weight} kg`].filter(Boolean).join(", ");
const about = c => `${title(c)}. ${when(c.at)}. ${c.kind === "fault" ? c.english || c.why : KIND[c.kind]}${c.note ? ` Note: ${c.note}` : ""}`;
const file = c => new File([c.blob], `${c.lift}-${new Date(c.at).toISOString().slice(0, 16).replace(/[:T]/g, "-")}${c.rep ? `-rep-${c.rep}` : ""}.${c.blob.type.includes("mp4") ? "mp4" : "webm"}`, { type: c.blob.type });
const say = text => { $("clipsNote").textContent = text; };

async function share(clips) {
  const files = clips.map(file), text = `My exercise clips.\n${clips.map((c, i) => `${i + 1}. ${about(c)}`).join("\n")}`;
  if (!navigator.canShare?.({ files })) return say("This browser can't share videos. Download them, then attach them to a message.");
  try { await navigator.share({ files, text }); } catch (e) { if (e.name !== "AbortError") say("Sharing didn't work. Download the clip instead."); }
}

function row(c) {
  const li = make("li"), url = URL.createObjectURL(c.blob), name = title(c); urls.push(url);
  const film = make("video", "", { src: `${url}#t=0.1`, controls: true, playsInline: true, preload: "metadata" }); film.setAttribute("aria-label", `${name}, ${when(c.at)}`);
  const text = make("div"), note = make("input", "", { value: c.note || "", maxLength: 200, placeholder: "What hurt, and where?" });
  note.setAttribute("aria-label", `Your note on ${name}`);
  note.onchange = async () => { c.note = note.value.trim(); await change(c.id, { note: c.note }); say("Note saved."); };
  text.append(make("strong", name), make("small", `${when(c.at)}, ${c.seconds} s. ${KIND[c.kind]}${c.kind === "fault" ? `: ${c.say}` : "."}`));
  if (c.why) text.append(make("p", c.why, { lang: c.lang || "en" }));
  const send = make("button", "Share", { type: "button", onclick: () => share([c]) });
  const save = make("a", "Download", { href: url, download: file(c).name, className: "plain" });
  const gone = make("button", "Delete", { type: "button", className: "link", onclick: async () => { await remove(c.id); show(); } });
  for (const b of [send, save, gone]) b.setAttribute("aria-label", `${b.textContent} ${name}, ${when(c.at)}`);
  const doing = make("div", "", { className: "views" }); doing.append(send, save, gone);
  text.append(note, doing); li.append(film, text);
  return li;
}

export async function show() {
  let clips = [];
  try { clips = await all(); } catch { say("This browser is blocking storage, so clips can't be kept. Private windows often do that."); }
  urls.forEach(u => URL.revokeObjectURL(u)); urls = [];
  $("clips").replaceChildren(...clips.map(row));
  $("clipsEmpty").hidden = !!clips.length; $("clipsAll").hidden = !clips.length;
  const marked = clips.filter(c => c.kind !== "fault" || c.note);        // the ones they recorded or wrote on, if there are any
  $("clipsShare").onclick = () => share((marked.length ? marked : clips).slice(0, 10));
}

export function setUp(lent) {
  app = lent;
  $("clipsKeep").checked = app.keep.get("keep clips") !== "off";
  $("clipsKeep").onchange = e => { app.keep.set("keep clips", e.target.checked ? "on" : "off"); app.keepClips(e.target.checked); };
  let sure = 0;
  $("clipsDelete").onclick = async () => {
    if (Date.now() - sure > 5000) { sure = Date.now(); return say("Press it again to delete every clip. They can't be brought back."); }
    sure = 0; await removeAll(); say("Every clip is deleted."); show();
  };
}
