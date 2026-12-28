/* "Are you okay?", then the siren and the message to the contact. */
import { beep, fetchLine, sayLine, silence, siren } from "./sound.js";
import { understand } from "./ears.js";

const $ = id => document.getElementById(id);
const SECONDS = 10;
const WHAT = { stuck: "You look stuck under the weight.", fallen: "It looks like you fell.", still: "You're down and not moving.",
  gone: "You dropped out of view.", asked: "You asked for help.", symptoms: "What you described can be serious." };
let state = null;       // { reason, left, timer, siren, talker }
let safety = {}, ears = () => null, onClear = () => {};

export const store = { get: k => { try { return localStorage.getItem(k) || ""; } catch { return ""; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage is off */ } } };

export function setUp(lines, getEars, cleared) { safety = lines; ears = getEars; onClear = cleared; }
export const active = () => state !== null;
/* In the language asked for, or in English where that line exists only in English and Hindi. */
export const line = (key, wanted) => { const language = safety[key][wanted] ? wanted : "en-IN"; return { url: `safety/${language}/${key}.wav`, text: safety[key][language], language }; };
/* Fetched when the camera starts, so they play at once even if the network has gone. */
export const prepare = language => Promise.allSettled(["okay_check", "okay_good", "alarm"].map(k => fetchLine(line(k, language).url)));

function show(title, detail, count, ringing) {
  $("alarm").hidden = false;
  $("alarm").classList.toggle("ringing", ringing);
  $("alarmTitle").textContent = title; $("alarmText").textContent = detail; $("alarmCount").textContent = count;
  $("alarmCount").hidden = count === "";
  $("alarmOkay").textContent = ringing ? "Stop the alarm" : "I'm okay";
  $("alarmHelp").hidden = ringing; $("alarmCall").hidden = !ringing;
}

/* Asks first. No answer, or an answer that isn't a clear yes, ends in the alarm. */
export async function check(reason, language) {
  if (state) return;
  const me = state = { reason, language, left: SECONDS };
  silence(); ears()?.stop();
  show("Are you okay?", `${WHAT[reason]} Say yes, or tap the button. Otherwise I'll sound the alarm.`, me.left, false);
  $("alarmOkay").focus();
  const ask = line("okay_check", language);
  const asked = sayLine(ask.url, ask.text, ask.language, true);
  await Promise.race([asked, new Promise(r => setTimeout(r, 4500))]);
  if (state !== me || me.siren) return;
  me.timer = setInterval(() => {
    if (me.holds > 0) { me.holds--; return; }       // they are saying something: wait to hear what
    me.left--; $("alarmCount").textContent = me.left;
    if (me.left <= 0) ring(); else beep(me.left <= 3);
  }, 1000);
  while (state === me && !me.siren && ears()) {
    const sound = await ears().listen(SECONDS, () => { me.holds ??= 5; }, .7);   // it waits once, so noise can't stall it
    if (!sound || state !== me || me.siren) break;
    try {
      const said = await understand(sound);
      if (state !== me) return;
      if (me.siren) { if (said.fine) okay(); return; }   // the answer came just too late
      $("alarmText").textContent = said.text ? `I heard: ${said.text}` : $("alarmText").textContent;
      if (said.fine) return okay();
      if (said.help) return ring();
    } catch { break; }            // no speech service: the countdown and the button still work
  }
}

export async function ring(reason) {
  const me = state ||= { reason: "asked", language: "en-IN" };
  if (me.siren) return;
  me.reason = reason || me.reason;
  clearInterval(me.timer); ears()?.stop(); silence();
  me.siren = siren();
  show("Getting help", WHAT[me.reason], "", true);
  $("alarmOkay").focus();
  const call = line("alarm", me.language);
  const shout = async () => { me.siren.quieter(true); await sayLine(call.url, call.text, call.language, true); if (state === me) me.siren.quieter(false); };
  setTimeout(() => state === me && shout(), 1500);
  me.talker = setInterval(shout, 9000);
  $("alarmSent").textContent = "Telling your contact…";
  const r = await tell(me.reason);
  me.told = r.sent.length > 0;
  if (state === me) $("alarmSent").textContent = outcome(r);
}

export function okay() {
  const me = state;
  if (!me) return;
  state = null;
  clearInterval(me.timer); clearInterval(me.talker); me.siren?.stop(); silence(); ears()?.stop();
  $("alarm").hidden = true; $("alarmSent").textContent = "";
  if (me.told) tell("safe");
  const good = line("okay_good", me.language);
  sayLine(good.url, good.text, good.language, true).then(onClear);
}

/* Tries again when the network drops. The key tells the server that it is the same emergency, so only one message goes out. */
export async function tell(reason) {
  const key = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const body = JSON.stringify({ reason, pin: store.get("alert pin"), place: store.get("alert place") });
  for (let n = 0; n < 4; n++) {
    if (n) await new Promise(done => setTimeout(done, 1500 * n));
    try {
      const r = await fetch("api/alert", { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": key }, body, signal: AbortSignal.timeout(20000) });
      if (r.ok) return await r.json();
      if (r.status < 500) break;
    } catch { /* no connection, or no answer: try again */ }
  }
  return { sent: [], failed: ["the network"], preview: "", why: "" };
}

export function outcome({ sent, failed, preview, why }) {
  if (sent.length) return `Message sent to your contact by ${sent.join(" and ")}.${failed.length ? ` ${failed.join(" and ")} didn't work.` : ""}`;
  if (failed.length) return `The message didn't go out${why ? `: ${why}` : ""}. Call 112, or shout for someone nearby.`;
  return `No message was sent, because ${why === "not set up" ? "no contact is set up" : why}. With a linked contact, they would get: "${preview}"`;
}
