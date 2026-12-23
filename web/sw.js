/* Closed list. No API calls, identity, archive or private card is served from Cache Storage. */
const version = 'yaar-shell-4ce80027d44aab617820'
const urls = [
  '/',
  '/index.html',
  '/mark.svg',
  '/app.webmanifest',
  '/style.css',
  '/support.css',
  '/app.js',
  '/agenda.js',
  '/archive.js',
  '/badge.js',
  '/contactsheet.js',
  '/controls.js',
  '/collection.js',
  '/device.js',
  '/energy.js',
  '/lab.js',
  '/insert.js',
  '/paper.js',
  '/portrait.js',
  '/portrait.css',
  '/review.js',
  '/rhythm.js',
  '/solo.js',
  '/tickets.js',
  '/ui.js',
  '/views.js',
  '/wire.js',
  '/bench.wasm',
  '/tinycrypt-license.txt',
]
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(version).then((cache) => cache.addAll(urls)))
})
self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys())
        if (name.startsWith('yaar-shell-') && name !== version) await caches.delete(name)
      await self.clients.claim()
    })()
  )
})
self.addEventListener('fetch', (event) => {
  const req = event.request
  const url = new URL(req.url)
  if (
    req.method !== 'GET' ||
    url.origin !== self.location.origin ||
    url.search ||
    !urls.includes(url.pathname)
  )
    return
  event.respondWith(
    (async () => {
      const cached = await (await caches.open(version)).match(req)
      return cached || fetch(req)
    })()
  )
})
