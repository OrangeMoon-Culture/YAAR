// Offline test helper. All inputs are generated in optical.py.
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { Bench } from '../web/device.js'
import { passBitmap, readCode } from '../web/passcode.js'
import { readPixels } from '../web/read-pass.js'
import { unpack } from '../web/paper.js'

import { prepareZXingModule } from '../web/qr-zx-reader.js'
import { decodeQR } from './qr-compare.mjs'
prepareZXingModule({
  overrides: { wasmBinary: readFileSync(new URL('../web/zxing_reader.wasm', import.meta.url)) },
})
if (process.argv[2] === 'cards') {
  const binary = readFileSync(new URL('../web/bench.wasm', import.meta.url))
  const cards = JSON.parse(readFileSync(0, 'utf8'))
  const devices = []
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    const b = await Bench.create(model, null, binary)
    devices.push({ b, s: await b.connect(true) })
  }
  for (const [i, text] of cards.entries()) {
    const raw = passBitmap(text),
      page = (i >> 2) & 1,
      { s } = devices[i % 4]
    assert.equal(readCode(text).code, text)
    const result = await readPixels({ width: 200, height: 200, data: unpack(raw) })
    assert.deepEqual(result, { code: text })
    await s.putCard(page, raw)
    const back = await s.getCard(page)
    assert.deepEqual(back, raw)
    process.stdout.write(back)
  }
  for (const { s } of devices) s.close()
} else if (process.argv[2] === 'read') {
  const pixels = readFileSync(0),
    w = Number(process.argv[3]),
    bytes = w * w
  assert.equal(pixels.length % bytes, 0)
  const data = new Uint8ClampedArray(bytes * 4).fill(255)
  for (let i = 0; i < pixels.length; i += bytes) {
    for (let n = 0; n < bytes; n++) data[n * 4] = data[n * 4 + 1] = data[n * 4 + 2] = pixels[i + n]
    const im = { data, width: w, height: w }
    const out = await readPixels(im)
    let baseline = 'empty'
    try {
      baseline = readCode(decodeQR(im)).code
    } catch {}
    console.log([baseline, out.code || out.issue].join(','))
  }
} else throw Error('Select cards or read')
