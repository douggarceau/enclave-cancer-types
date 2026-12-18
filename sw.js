// Enclave offline helper: always tries the network first, and falls back to the last copy when offline.
const C = "enclave-v1";
const CORE = ["index.html", "type.html", "news.html", "grants.html", "conferences.html", "patients.html", "clinicians.html", "mylist.html",
  "finder.html", "centers.html", "drugs.html", "fda.html", "funded.html", "experts.html", "data/types.json", "img/app-icon-192.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(C).then(c => c.addAll(CORE)).catch(() => {})); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(self.clients.claim()); });
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; })
    .catch(() => caches.match(e.request, { ignoreSearch: u.pathname.endsWith(".html") })));
});
