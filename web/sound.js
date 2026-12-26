/* The coach's voice in the page: fetches Sarvam's lines ahead of time, plays them in order, and adds strain. */
const sounds = new Map();
let audio, queue = [], playing = null;

export const wake = () => { audio ??= new AudioContext(); audio.resume(); };

/* The voice picked on the voice test page, if it is still one this app offers. */
export function pickedVoice(info, lang) {
  let picked;
  try { picked = localStorage.getItem(`coach ${lang}`); } catch { /* storage is off: use the first voice */ }
  return info.voices[lang].includes(picked) ? picked : info.voices[lang][0];
}
const id = (info, lang, key, tone) => `${lang} ${pickedVoice(info, lang)} ${tone} ${key}`;

async function fetchClip(info, lang, key, tone) {
  const name = id(info, lang, key, tone);
  if (sounds.has(name)) return;
  const voice = pickedVoice(info, lang);
  const r = await fetch(`voice/${lang}/${key}.wav?${new URLSearchParams({ tone, voice })}`);
  if (!r.ok) throw new Error((await r.json()).error);
  sounds.set(name, await audio.decodeAudioData(await r.arrayBuffer()));
}

/* Returns the last problem, or "". */
export async function preload(info, lang, clips, progress = () => {}) {
  wake();
  let problem = "", n = 0, next = 0;
  const work = async () => {
    while (next < clips.length) {
      const [key, tone] = clips[next++];
      try { await fetchClip(info, lang, key, tone); } catch (e) { problem = e.message; }
      progress(++n, clips.length);
    }
  };
  await Promise.all(Array.from({ length: 6 }, work));
  return problem;
}

/* Seconds of silence before the first word, so the call isn't late. */
function quiet(sound) {
  const first = sound.getChannelData(0).findIndex(v => Math.abs(v) > .01);
  return Math.max(0, first / sound.sampleRate - .02);
}

/* Strain is what a shouting voice has and a turned-up one doesn't: grit, bite in the upper mids, less chest, and urgency. */
function strained(source, amount) {
  if (!amount) return source.connect(audio.destination);
  const push = audio.createGain(), grit = audio.createWaveShaper(), chest = audio.createBiquadFilter(),
    bite = audio.createBiquadFilter(), squeeze = audio.createDynamicsCompressor(), out = audio.createGain();
  source.playbackRate.value = 1 + .05 * amount;
  push.gain.value = 1 + 1.6 * amount;
  const hard = 1 + 2.2 * amount;
  grit.curve = Float32Array.from({ length: 1025 }, (_, i) => Math.tanh(hard * (i / 512 - 1)) / Math.tanh(hard));
  grit.oversample = "4x";
  Object.assign(chest, { type: "highpass" }); chest.frequency.value = 90 + 110 * amount;
  Object.assign(bite, { type: "peaking" }); bite.frequency.value = 2600; bite.Q.value = .9; bite.gain.value = 6 * amount;
  squeeze.threshold.value = -20; squeeze.ratio.value = 3 + 4 * amount;
  out.gain.value = .9;
  source.connect(push).connect(grit).connect(chest).connect(bite).connect(squeeze).connect(out).connect(audio.destination);
}

export function silence() {
  queue = [];
  if (playing) { playing.onended = null; playing.stop?.(); playing = null; }
  window.speechSynthesis?.cancel();
}

/* clips: [{key, tone, strain}], said one after the other. `after` waits for what is being said now. Resolves when done. */
export function say(info, lang, clips, after = false) {
  if (!after) silence();
  return new Promise(done => {
    queue.push(...clips.map((clip, i) => ({ info, lang, clip, done: i === clips.length - 1 ? done : null })));
    if (!playing) next();
  });
}

function next() {
  const item = queue.shift();
  playing = null;
  if (!item) return;
  const { info, lang, clip } = item;
  const over = () => { item.done?.(true); next(); };
  const sound = sounds.get(id(info, lang, clip.key, clip.tone));
  if (sound) {
    playing = audio.createBufferSource();
    playing.buffer = sound; playing.onended = over;
    strained(playing, clip.strain);
    playing.start(0, quiet(sound));
  } else if (window.speechSynthesis) {
    const how = info.tones[clip.tone], u = new SpeechSynthesisUtterance(info.lines[clip.key][lang]);
    u.lang = lang; u.rate = how.pace * (1.05 + .1 * clip.strain); u.pitch = 1 + how.pitch * 2;
    u.volume = Math.min(1, .55 + how.loudness * .25);
    u.onend = u.onerror = () => { if (playing === u) over(); };
    playing = u; speechSynthesis.speak(u);
  } else over();
}
