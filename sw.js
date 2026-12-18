/* Retires the offline worker of the earlier Enclave layout. It removes Enclave's
   cached copies and unregisters itself, so returning visitors load the current site. */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name.startsWith("enclave-")) await caches.delete(name);
    await self.registration.unregister();
    for (const client of await self.clients.matchAll({type: "window"})) client.navigate(client.url);
  })());
});
