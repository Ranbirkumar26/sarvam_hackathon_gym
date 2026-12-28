/* The big screen: the camera fills the page, with the count, the call and the rest timer large enough to read from across the room. */
const $ = id => document.getElementById(id);
const page = document.documentElement;
export const on = () => document.body.classList.contains("big");

export function enter() {
  document.body.classList.add("big"); $("big").textContent = "Leave the big screen";
  page.requestFullscreen?.({ navigationUI: "hide" }).catch(() => { /* not allowed, or an iPhone: it still fills the window */ });
}
export function leave() {
  if (!on()) return;
  document.body.classList.remove("big"); $("big").textContent = "Big screen";
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}
export const toggle = () => on() ? leave() : enter();

export const count = (n, of) => { $("hudCount").textContent = n; $("hudOf").textContent = of ? `of ${of}` : ""; };
export const words = (text, mood, language) => { const h = $("hudSay"); h.textContent = text; h.className = mood; h.lang = language; h.classList.toggle("long", text.length > 34); };
export const next = text => { $("hudNext").textContent = text; };
export const rest = text => { $("hudRest").textContent = text; $("hudRest").hidden = !text; };

document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) leave(); });      // Escape was pressed
document.addEventListener("keydown", e => { if (e.key === "Escape" && !document.fullscreenElement) leave(); });
