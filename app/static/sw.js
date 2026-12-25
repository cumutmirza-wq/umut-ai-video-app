/* Umut AI Video — bulut/yerel uygulama için servis çalışanı (çevrimdışı destek) */
const CACHE = "umut-app-v3";
const ASSETS = [
  "/",
  "/manifest.json",
  "/icon-192.png",
  "/icon-512.png",
  "/icon-maskable-512.png",
  "/apple-touch-icon.png"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) =>
      Promise.all(ASSETS.map((u) => c.add(u).catch(() => {})))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || !e.request.url.startsWith(self.location.origin)) return;
  // API (iş durumu, arama) asla önbelleğe alınmaz — her zaman taze
  if (e.request.url.includes("/api/")) return;
  // Büyük dosyalar (MP4, ZIP) önbelleğe alınmaz
  const u = e.request.url.toLowerCase();
  if (u.includes(".zip") || u.includes(".mp4")) return;
  // Sayfa/JS/CSS her zaman sunucudan: eski arayüz önbellekte kalmasın
  const isUI = e.request.mode === "navigate" || /\.(js|css|html)$/.test(u) || u.endsWith(location.pathname);
  if (isUI) {
    e.respondWith(
      fetch(e.request).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy)).catch(() => {});
        }
        return res;
      }).catch(() => caches.match(e.request).then((m) => m || caches.match("/")))
    );
    return;
  }
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(e.request, copy)).catch(() => {});
        return res;
      })
      .catch(() => caches.match(e.request).then((m) => m || caches.match("/")))
  );
});
