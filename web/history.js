/* Past sets, kept only in this browser. */
const KEY = "sets", KEEP = 200;

export function sets() {
  try { const all = JSON.parse(localStorage.getItem(KEY)); return Array.isArray(all) ? all : []; } catch { return []; }
}
/* When the list is full the oldest set goes, unless it is the strongest one of its lift. */
function trim(all) {
  const best = {}, power = s => (s.weight || 0) * (1 + s.done / 30) || s.done / 1000;
  for (const s of all) if (!best[s.lift] || power(s) > power(best[s.lift])) best[s.lift] = s;
  let over = all.length - KEEP;
  return over <= 0 ? all : all.filter(s => over <= 0 || best[s.lift] === s || over-- <= 0);
}
const save = all => { try { localStorage.setItem(KEY, JSON.stringify(trim(all))); } catch { /* storage is off */ } };
export const forget = () => save([]);

/* Adds a set, or updates it when it is the same video again. */
export function remember(set) {
  const all = sets(), same = all.findIndex(s => s.source === set.source && s.lift === set.lift);
  if (same >= 0) all[same] = { ...all[same], ...set }; else if (set.done) all.push({ ...set, at: Date.now() });
  save(all);
}

/* The last set of this exercise at this weight, as the server reads it: done,target,rpe,bad,best. "" if there is none. */
export function before(lift, weight, source) {
  const like = sets().filter(s => s.lift === lift && s.weight === weight && s.source !== source && s.done >= 1);
  const last = like.at(-1);
  return last ? [last.done, last.target, last.rpe, last.bad, Math.max(...like.map(s => s.done))].join() : "";
}
