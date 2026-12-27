/* The live numbers behind the coach. Asks again every 5 seconds while the page is open. */
const $ = id => document.getElementById(id);
const time = ms => ms === null ? "–" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
const ago = s => s < 90 ? "just now" : s < 5400 ? `${Math.round(s / 60)} minutes ago` : s < 129600 ? `${Math.round(s / 3600)} hours ago` : `${Math.round(s / 86400)} days ago`;

function rows(products) {
  $("products").replaceChildren(...products.map(p => {
    const row = document.createElement("tr"), name = row.insertCell();
    name.append(Object.assign(document.createElement("strong"), { textContent: p.name }),
      Object.assign(document.createElement("small"), { textContent: p.resting ? "Not answering. Trying again in a few seconds." : p.job }));
    row.className = p.resting ? "down" : "";
    for (const text of [p.calls, p.failed, time(p.p50), time(p.p95)]) row.insertCell().textContent = text;
    return row;
  }));
}

/* Eight empty rows hold the table's place until the numbers arrive. */
$("products").replaceChildren(...Array.from({ length: 8 }, () => {
  const row = document.createElement("tr");
  for (let i = 0; i < 5; i++) row.insertCell().append(Object.assign(document.createElement("span"), { className: "ghost" }));
  return row;
}));

async function refresh() {
  if (!document.hidden) try {
    const r = await fetch("api/status", { signal: AbortSignal.timeout(10000) });
    if (!r.ok) throw 0;
    const s = await r.json();
    rows(s.sarvam);
    const none = s.sarvam.every(p => !p.calls);
    $("note").className = "note";
    $("note").textContent = none ? "No calls yet. Ask the coach something, and the numbers show up here." : "";
    $("app").textContent = `The app started ${ago(Date.now() / 1000 - s.since)}. It has answered ${s.app.calls} requests, 95% of them in ${time(s.app.p95)} or less.`;
  } catch { $("note").className = "note bad"; $("note").textContent = "Can't reach the app right now. Trying again."; }
  setTimeout(refresh, 5000);
}
refresh();
