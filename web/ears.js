/* Listens for one sentence: waits for a voice, stops when it goes quiet, and returns a 16 kHz recording. */
const RATE = 16000, LONGEST = 15, QUIET = 1.1;

export class Ears {
  constructor(stream) { this.stream = stream; this.busy = null; }

  async open() {
    this.context = new AudioContext();
    await this.context.resume();
    await this.context.audioWorklet.addModule("recorder.js");
    this.node = new AudioWorkletNode(this.context, "recorder");
    this.context.createMediaStreamSource(this.stream).connect(this.node);
    const mute = this.context.createGain(); mute.gain.value = 0;     // some browsers only run a node that leads somewhere
    this.node.connect(mute).connect(this.context.destination);
    this.node.port.onmessage = m => this.busy?.take(m.data);
  }

  close() { this.stop(); this.node?.port.close(); this.context?.close(); this.context = null; }
  stop() { this.busy?.finish(null); }

  /* Resolves with a WAV, or null when nobody spoke within `wait` seconds or stop() was called. */
  listen(wait = 8, onVoice = () => {}, quiet = QUIET) {
    this.stop();
    if (!this.context) return Promise.resolve(null);
    const rate = this.context.sampleRate, chunks = [], before = [];
    return new Promise(done => {
      let heard = 0, silent = 0, time = 0, talking = false, floor = null;
      const finish = blob => { clearTimeout(limit); if (this.busy === me) this.busy = null; done(blob); };
      const limit = setTimeout(() => finish(talking ? wav(chunks, rate) : null), (wait + LONGEST) * 1000);
      const me = this.busy = { finish, take: samples => {
        const long = samples.length / rate, loud = Math.sqrt(samples.reduce((a, v) => a + v * v, 0) / samples.length);
        time += long;
        // The room's own noise: follows quiet quickly, and louder only slowly, so gym music doesn't count as a voice for long.
        floor = floor === null ? loud : loud < floor ? floor * .9 + loud * .1 : floor * .9985 + loud * .0015;
        const voice = loud > Math.max(.012, floor * 2.6);
        heard = voice ? heard + long : Math.max(0, heard - long / 2);
        if (!talking) {
          before.push(samples);
          if (before.length * long > .6) before.shift();
          if (heard > .16) { talking = true; chunks.push(...before); silent = 0; time = 0; onVoice(); } else if (time > wait) finish(null);
          return;
        }
        chunks.push(samples);
        silent = voice ? 0 : silent + long;
        if (silent > quiet || time > LONGEST) finish(wav(chunks, rate));
      } };
    });
  }
}

function wav(chunks, rate) {
  const all = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
  let at = 0;
  for (const c of chunks) { all.set(c, at); at += c.length; }
  const step = rate / RATE, n = Math.floor(all.length / step), out = new DataView(new ArrayBuffer(44 + n * 2));
  const word = (i, s) => [...s].forEach((c, k) => out.setUint8(i + k, c.charCodeAt(0)));
  word(0, "RIFF"); out.setUint32(4, 36 + n * 2, true); word(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true);
  out.setUint16(22, 1, true); out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true);
  word(36, "data"); out.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {        // the average of the samples each new one replaces, which also removes hiss
    const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step));
    let sum = 0;
    for (let k = a; k < b; k++) sum += all[k];
    out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sum / (b - a))) * 32767, true);
  }
  return new Blob([out], { type: "audio/wav" });
}

/* What was said, and what the safety rules make of it. */
export async function understand(blob) {
  const r = await fetch("api/hear", { method: "POST", body: blob });
  const said = await r.json();
  if (!r.ok) throw new Error(said.error);
  return said;
}
