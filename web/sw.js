/* Lets the app be installed. It keeps one page, shown when there is no connection. Everything else always comes from the network, so nobody gets an old version. */
const PAGE = "offline.html";
self.addEventListener("install", e => { e.waitUntil(caches.open("offline-1").then(c => c.add(PAGE))); self.skipWaiting(); });
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => { if (e.request.mode === "navigate") e.respondWith(fetch(e.request).catch(() => caches.match(PAGE))); });
