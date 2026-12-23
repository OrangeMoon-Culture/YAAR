/* Closed list. No API calls, identity, archive or private card is served from Cache Storage. */
const version = 'yaar-shell-6c5f4e597c4e85dccadd'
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
  '/daylight.js',
  '/tide.js',
  '/daylight.css',
  '/energy.js',
  '/lab.js',
  '/insert.js',
  '/paper.js',
  '/portrait.js',
  '/meeting.js',
  '/meeting.css',
  '/passcode.js',
  '/scan-pass.js',
  '/read-pass.js',
  '/shelf.js',
  '/qr-code.js',
  '/qr-license.txt',
  '/qr-zx-reader.js',
  '/qr-zx-shared.js',
  '/qr-zx-notices.txt',
  '/qr-zx-license.txt',
  '/zxing_reader.wasm',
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
