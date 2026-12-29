/* Short clips of the camera, kept only in this browser: reps the coach called wrong, moments when something hurt, and whatever the lifter asks to record. */
const DB = "clips", KEEP = 30, LONGEST = 60, EACH = 2;      // clips, seconds, clips of one fault in a set
const TYPES = ["video/mp4;codecs=avc1.42E01E,mp4a.40.2", "video/mp4", "video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
const now = () => performance.now() / 1000;

/* The store. */
const open = () => new Promise((yes, no) => {
  const r = indexedDB.open(DB, 1);
  r.onupgradeneeded = () => r.result.createObjectStore("clips", { keyPath: "id" });
  r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error);
});
async function store(mode, what) {
  const db = await open();
  try {
    return await new Promise((yes, no) => {
      const t = db.transaction("clips", mode), r = what(t.objectStore("clips"));
      t.oncomplete = () => yes(r?.result); t.onerror = t.onabort = () => no(t.error);
    });
  } finally { db.close(); }
}
export const all = async () => (await store("readonly", s => s.getAll())).sort((a, b) => b.at - a.at);
export const remove = id => store("readwrite", s => s.delete(id));
export const removeAll = () => store("readwrite", s => s.clear());
export async function change(id, more) {
  const clip = await store("readonly", s => s.get(id));
  if (clip) await store("readwrite", s => s.put({ ...clip, ...more }));
}
/* When it is full the oldest clip the app chose goes first. One the lifter asked for, or wrote on, goes last. */
export const toDrop = (list, keep = KEEP) => {
  const mine = c => c.kind === "asked" || !!c.note;
  return [...list].sort((a, b) => mine(a) - mine(b) || a.at - b.at).slice(0, Math.max(0, list.length - keep));
};
async function put(clip) {
  await store("readwrite", s => s.put(clip));
  for (const old of toDrop(await all())) await remove(old.id);
  navigator.storage?.persist?.().catch(() => {});
}

class Take {
  constructor(stream, type) {
    this.parts = []; this.began = now();
    this.machine = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 1_600_000 });
    this.over = new Promise(done => { this.machine.onstop = () => done(new Blob(this.parts, { type: type.split(";")[0] })); });
    this.machine.ondataavailable = e => { if (e.data.size) this.parts.push(e.data); };
    this.machine.start();
  }
  get age() { return now() - this.began; }
  end() { if (this.machine.state !== "inactive") this.machine.stop(); return this.over; }
}

/* Records all the time while the camera is on, throws almost all of it away, and keeps the part that mattered. */
export class Clips {
  constructor(stream, { about, saved, failed }) {
    this.about = about; this.saved = saved; this.failed = failed;
    this.type = globalThis.MediaRecorder && TYPES.find(t => MediaRecorder.isTypeSupported(t)) || "";
    this.whole = stream; this.silent = new MediaStream(stream.getVideoTracks());       // what the app keeps by itself has no sound
    this.takes = []; this.last = null; this.kept = {}; this.asked = null; this.auto = false;
  }
  get works() { return !!this.type; }
  watch(on) { this.auto = on && this.works; if (!this.auto) this.drop(); }
  drop() { for (const t of this.takes) t.end(); this.takes = []; this.last = null; }
  newSet() { this.kept = {}; this.last = null; }

  /* Called for every frame. While the lifter rests, old takes are swapped for fresh ones, so a clip starts just before its rep. */
  tick(resting) {
    if (!this.auto) return;
    try {
      if (!this.takes.length) this.takes.push(new Take(this.silent, this.type));
      if (!resting) return;
      if (this.takes.at(-1).age > 4) this.takes.push(new Take(this.silent, this.type));
      while (this.takes.length > 1 && this.takes[1].age > 2) this.takes.shift().end();
    } catch { this.auto = false; this.failed(); }
  }

  /* A rep has just ended. `fault` is what was wrong with it, or "". */
  async rep(fault, facts) {
    if (!this.auto || !this.takes.length) return;
    const [take, ...rest] = this.takes, keep = fault && (this.kept[fault] ?? 0) < EACH;
    if (keep) this.kept[fault] = (this.kept[fault] ?? 0) + 1;
    for (const t of rest) t.end();
    this.takes = [];
    try { this.takes.push(new Take(this.silent, this.type)); } catch { this.auto = false; }
    await new Promise(done => setTimeout(done, keep ? 700 : 0));      // a moment of standing at the end
    const blob = await take.end();
    this.last = keep ? null : { blob, facts, seconds: take.age };
    if (keep) await this.save(blob, take.age, "fault", facts);
  }

  /* Something hurt. The rep before that is what a doctor would want to see. */
  async pain(words) {
    if (!this.auto) return false;
    const last = this.last; this.last = null;
    if (last) return this.save(last.blob, last.seconds, "pain", { ...last.facts, why: "", note: words });
    const take = this.takes.shift();
    return take ? this.save(await take.end(), take.age, "pain", { note: words }) : false;
  }

  start() {
    if (this.asked || !this.works) return false;
    try { this.asked = new Take(this.whole, this.type); } catch { return false; }
    this.limit = setTimeout(() => this.stop(), LONGEST * 1000);
    return true;
  }
  async stop() {
    const take = this.asked;
    if (!take) return false;
    this.asked = null; clearTimeout(this.limit);
    const seconds = take.age;
    return this.save(await take.end(), seconds, "asked", {});
  }
  async close() { const saving = this.stop(); this.auto = false; this.drop(); await saving; }

  async save(blob, seconds, kind, facts) {
    if (blob.size < 2000) return false;
    try { await put({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, at: Date.now(), kind, seconds: Math.round(seconds), blob, note: "", ...this.about(), ...facts }); }
    catch { this.failed(); return false; }
    this.saved(kind);
    return true;
  }
}
