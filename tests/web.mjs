// Node 22+ host to the production C engine compiled into the offline web application.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Bench, chooseBadge, DEFAULT_CFG } from '../web/device.js'
import {
  WireError,
  Session,
  DeviceError,
  OP,
  configBytes,
  ownerCode,
  hex,
  unhex,
  unb64,
  crc32,
  bytes,
  verifyImage,
  parseHealth,
  parseScreen,
  parseStatus,
  thresholds,
  receiptOf,
  SERVICE,
  CONTROL,
  utf8,
} from '../web/wire.js'
const binary = readFileSync(new URL('../web/bench.wasm', import.meta.url))
const bench = (model = 'AK50', nv = null) => Bench.create(model, nv, binary)
const code = '0102030405060708090a0b0c0d0e0f10'
const key = unhex(code)
const illustration = Uint8Array.from({ length: 5000 }, (_, i) => (i * 51) & 255)

test('charged BAT reading must cover unplugging bias before every high-load start', async () => {
  assert.deepEqual(thresholds({ version: '1.4.0', usb: true }), { ring: 3650, glass: 3750, motor: 3521 })
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    const b = await bench(model)
    const owner = await b.connect(true)
    await owner.putCard(0, illustration)
    b.power(0, 3799, true)
    b.advance(1200)
    const s = await owner.info()
    assert.ok(s.usb && !s.low && s.ringColdLimited)
    assert.deepEqual(thresholds(s), { ring: 3800, glass: 3900, motor: 3700 })
    await assert.rejects(owner.call(OP.TEST, bytes(1)), DeviceError)
    b.power(0, 3699, true)
    await assert.rejects(owner.call(OP.TEST, bytes(4)), DeviceError)
    b.power(0, 3700, true)
    await owner.call(OP.TEST, bytes(4))
    await owner.call(OP.TEST, bytes(0))
    b.power(0, 3800, true)
    assert.ok(!(await owner.info()).ringColdLimited)
    await owner.call(OP.TEST, bytes(1))
    await owner.call(OP.TEST, bytes(0))
    await owner.call(OP.PANEL, bytes(1))
    b.power(0, 3899, true)
    await owner.call(OP.SHOW, bytes(0))
    b.advance(300)
    assert.equal((await owner.info()).display.stage, 5)
    b.power(0, 3900, true)
    b.advance(300)
    assert.equal((await owner.info()).display.stage, 3)
    owner.close()
  }
})
test('wire primitives and ownership QR match the factory encoding', () => {
  assert.equal(crc32(utf8('123456789')), 0xcbf43926)
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D'])
    assert.deepEqual(ownerCode('YAAR1:' + model + ':' + code.toUpperCase()), { model, key })
  for (const s of [code.slice(2), 'f'.repeat(32), '0'.repeat(32), '12zz', code + '!', 'YAAR1:BAD:' + code])
    assert.throws(() => ownerCode(s))
  assert.equal(hex(configBytes(DEFAULT_CFG)), '028e120000000119000000')
  assert.throws(() => configBytes({ ...DEFAULT_CFG, mode: 4, team: 0 }))
})
for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
  test(model + ' · handshake, applied on close, durable configuration, 20-byte transport', async () => {
    const b = await bench(model)
    await assert.rejects(Session.connect(b.transport(), key, model === 'AK50' ? 'EF47' : 'AK50'), /板型/)
    await assert.rejects(Session.connect(b.transport(), new Uint8Array(16)), WireError)
    const s = await b.connect(true)
    assert.equal(s.model, model)
    assert.equal(s.state.unit.length, 24)
    if (model === 'AK50') assert.equal(s.state.unit, 'ca1363310df006d51527f237')
    assert.equal((await s.discoverySeed()).length, 64)
    assert.equal(s.state.count, 0)
    assert.equal(await s.download(), null)
    const cfg = { ...DEFAULT_CFG, mode: 3, options: 4, timer: 120, effect: 1 }
    assert.deepEqual((await s.configure(cfg)).cfg, cfg)
    assert.equal(b.state().mode, 2)
    s.close()
    assert.equal(b.state().mode, 3)
    const c = await bench(model, b.nv.slice())
    const w = await c.connect(true)
    assert.deepEqual(w.state.cfg, cfg)
    let calls = 0
    await w.putCard(1, illustration, () => calls++)
    assert.equal(calls, Math.ceil(5000 / 11))
    assert.deepEqual(await w.getCard(1), illustration)
    w.close()
  })
  test(model + ' · two-way intent, per-peer deduplication, bad receipt, reset, durable clear', async () => {
    const b = await bench(model)
    b.link(0, 1, -40)
    b.press(0, 0)
    b.press(1, 0)
    b.advance(4900)
    assert.equal(b.state().confirmed, 0)
    assert.equal(b.state().count, 1)
    b.advance(1900)
    assert.ok(b.state().confirmed && b.state(1).confirmed)
    let s = await b.connect()
    const batch = await s.download()
    assert.equal(batch.count, 1)
    assert.equal(unb64(batch.data)[17], 2)
    const r = await receiptOf(batch)
    for (const k of Object.keys(r)) {
      await assert.rejects(s.ack(batch, { ...r, [k]: null }), /回执/)
      assert.equal((await s.info()).count, 1)
    }
    await assert.rejects(s.call(OP.RELEASE, utf8('DROP')), DeviceError)
    b.boot()
    await assert.rejects(s.ack(batch, r), WireError)
    s = await b.connect()
    assert.deepEqual(await s.download(), batch)
    b.link(0, 2, -55)
    b.advance(2000)
    assert.equal(b.state().count, 1) // scanning suspended while linked
    assert.equal((await s.ack(batch, r)).count, 0)
    s.close()
    b.boot()
    assert.equal(b.state().count, 0)
  })
}
test('three similar-strength participants veto the touch, ordinary encounters remain', async () => {
  const b = await bench()
  for (let i = 0; i < 3; i++) {
    b.press(i, 0)
    for (let j = i + 1; j < 3; j++) b.link(i, j, -40 - i)
  }
  b.advance(9500)
  for (let i = 0; i < 3; i++) assert.equal(b.state(i).confirmed, 0)
  assert.equal(b.state().count, 2)
  const raw = unb64((await (await b.connect()).download()).data)
  assert.deepEqual([raw[17], raw[37]], [1, 1])
})
test('team-only relay carries a signal across two intermediaries, expires and warns on separation', async () => {
  const b = await bench()
  for (let i = 0; i < 4; i++) {
    b.configure(i, { mode: 4, options: 154, team: i === 3 ? 89 : 88 })
    if (i) b.link(i - 1, i, -52)
  }
  b.advance(1000)
  b.press(0, 6)
  b.advance(2000)
  assert.equal(b.state(2).signal, 2)
  assert.equal(b.state(3).signal, 0)
  b.configure(3, { mode: 4, options: 154, team: 88 })
  b.advance(12000)
  b.press(0, 4)
  b.advance(3000)
  assert.equal(b.state(3).signal, 3)
  b.link(2, 3, -127)
  b.advance(47000)
  assert.equal(b.state(3).signal, 0)
  assert.equal(b.state(3).guard, 2)
  assert.equal(b.state(3).trend, 0)
})
test('pause, inactivity, wake by USB, bookmark, timer and lighthouse', async () => {
  const b = await bench()
  b.link(0, 3, -73)
  b.press(0, 5)
  b.advance(5000)
  assert.equal(b.state().count, 0)
  b.press(0, 5)
  b.advance(5000)
  b.press(0, 4)
  b.press(0, 4)
  const s = await b.connect()
  await s.call(OP.TIMER, bytes(1))
  s.close()
  b.advance(62000)
  assert.equal(b.state().timer, 0)
  for (let i = 0; i < 3; i++) b.power(0, 3300)
  assert.equal(b.state().asleep, 1)
  await assert.rejects(b.connect(), /唤醒/)
  b.power(0, 3670, true)
  const v = await b.connect()
  const data = unb64((await v.download()).data)
  assert.deepEqual([data[17], data[37], data[57]], [4, 5, 6])
  assert.equal(data[18] + data[19] * 256, 1008)
  assert.equal(v.state.usb, true)
})
test('USB load interlock qualifies over time and drops immediately when the thermal input opens', async () => {
  const b = await bench()
  b.power(0, 4130, true)
  assert.equal(b.state().restricted, 1)
  b.advance(799)
  assert.equal(b.state().restricted, 1)
  b.advance(1)
  assert.equal(b.state().restricted, 0)
  b.power(0, 4130, true, false)
  b.advance(2500)
  assert.equal(b.state().restricted, 1)
  const session = await b.connect()
  await assert.rejects(session.call(OP.TEST, bytes(4)), DeviceError)
  b.power(0, 4130, true)
  b.advance(800)
  await session.call(OP.TEST, bytes(4))
  session.close()
})
test('cancelled card write keeps old image, display needs panel enabled, release rotates unit', async () => {
  const b = await bench()
  let s = await b.connect()
  const unit = s.state.unit
  await s.putCard(0, illustration)
  await assert.rejects(s.call(OP.SHOW, bytes(0)), DeviceError)
  const ac = new AbortController()
  await assert.rejects(
    s.putCard(0, new Uint8Array(5000), () => ac.abort(), ac.signal),
    /取消/
  )
  assert.deepEqual(await s.getCard(0), illustration)
  const late = new AbortController()
  await assert.rejects(
    s.putCard(
      0,
      new Uint8Array(5000),
      (i, n) => {
        if (i === n) late.abort()
      },
      late.signal
    ),
    /取消/
  )
  assert.deepEqual(await s.getCard(0), illustration)
  await s.call(OP.PANEL, bytes(1))
  await s.call(OP.SHOW, bytes(0))
  assert.equal((await s.info()).screen, 3)
  await s.call(OP.RELEASE, utf8('DROP'))
  s.close()
  b.boot()
  s = await b.connect()
  assert.equal(s.state.bound, false)
  await s.call(OP.BIND)
  assert.notEqual((await s.info()).unit, unit)
  assert.equal(s.state.cards, 0)
  assert.equal(s.state.panel, false)
})
test('Web Bluetooth API adapter handles busy responses, DataView offsets and disconnect', async () => {
  const b = await bench()
  const w = b.transport()
  let reply = await w.read(),
    busy = true,
    drops = 0,
    writes = []
  const ch = {
    async readValue() {
      if (busy) {
        busy = false
        return new DataView(new ArrayBuffer(1))
      }
      return new DataView(bytes(0, ...reply, 0).buffer, 1, reply.length)
    },
    async writeValueWithResponse(v) {
      writes.push(v[0])
      reply = await w.exchange(v)
    },
  }
  const device = new EventTarget()
  device.gatt = {
    async connect() {
      return this
    },
    async getPrimaryService(uuid) {
      assert.equal(uuid, SERVICE)
      return {
        async getCharacteristic(u) {
          assert.equal(u, CONTROL)
          return ch
        },
      }
    },
    disconnect() {
      w.close()
    },
  }
  const bt = {
    async requestDevice(opts) {
      assert.deepEqual(opts, { filters: [{ services: [SERVICE] }] })
      return device
    },
  }
  globalThis.isSecureContext = true
  const s = await chooseBadge({ key }, false, () => drops++, bt)
  assert.equal(s.state.model, 'AK50')
  assert.deepEqual(writes, [OP.AUTH, OP.CLOCK, OP.INFO, OP.HEALTH])
  device.dispatchEvent(new Event('gattserverdisconnected'))
  assert.equal(drops, 1)
  await assert.rejects(s.info(), WireError)
})
test('previous release skips instruments and preserves basic status', async () => {
  const b = await bench(),
    s = await b.connect()
  const older = await s.call(OP.INFO)
  older[3] = 0
  older[4] = 1
  const calls = []
  s.call = async (op) => {
    calls.push(op)
    return older
  }
  assert.equal(parseStatus(older).version, '1.0.1')
  assert.equal((await s.info()).health, undefined)
  assert.deepEqual(calls, [OP.INFO])
  s.close()
})
test('clock and meter data, reserve policy, session loss, interrupted I2C and reboot', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    const b = await bench(model)
    b.inject(80, -60)
    const s = await b.connect(true)
    const h = s.state.health,
      at = h.epoch
    assert.equal(h.percent, 80)
    assert.ok(h.demo && h.backup && h.matched)
    assert.equal(h.reason, 7)
    assert.equal(h.boardC, 27)
    assert.equal(h.rawRate, -12.48)
    for (const input of [bytes(0), new Uint8Array(44), bytes(1, 255, 3, ...new Uint8Array(41))])
      assert.throws(() => parseHealth(input), WireError)
    for (const args of [
      [0, 20],
      [1, 20],
      [at + 500, 51],
      [4e11, 15],
      [at + 400, 10.2],
    ])
      await assert.rejects(s.goal(...args))
    await assert.rejects(s.goal(at + 299, 10), DeviceError)
    await s.call(OP.TIMER, bytes(30))
    const { health: plan } = await s.goal(at + 8 * 3600, 20)
    assert.ok(plan.stored && plan.target === at + 8 * 3600)
    s.close()
    b.advance(300000)
    b.advance(300000)
    assert.equal(b.state().conserve, 0)
    b.advance(120000)
    assert.equal(b.state().conserve, 1)
    const active = b.health()
    assert.equal(active.observed.toFixed(1), '12.5')
    assert.ok(
      active.upper > active.budget &&
        active.minutes[1] > active.minutes[0] &&
        active.minutes.every((x) => x % 15 === 0)
    )
    assert.equal(b.state().profile, 2)
    b.boot(true, at + 721)
    const v = b.health()
    assert.ok(v.timerRestored && v.restored && v.stored)
    assert.ok(b.state().timer && b.state().pc < 65)
    b.inject(19, -15)
    assert.equal(b.state().conserve, 2)
    b.power(0, 3800, true)
    assert.equal(b.state().conserve, 0)
    b.advance(1000)
    assert.equal(b.health().reason, 4)
    b.power(0, 3800)
    b.inject(50, -20, 2)
    assert.equal(b.health().reason, 3)
    assert.equal(b.health().percent, null)
    b.inject(44, -20, 1)
    assert.equal(b.health().reason, 2)
    b.inject(59, -20, 3)
    assert.ok(!b.health().backup && !b.health().stored)
    b.boot(true, at + 800)
    assert.equal(b.health().target, 0)
    assert.ok(!b.state().timer)
    const k = await b.connect()
    assert.ok(k.state.health.backup)
    assert.ok((await k.goal()).health.target === 0)
    k.close()
  }
})
test('reply corruption closes a session before a destructive action can follow', async () => {
  const b = await bench()
  const s = await b.connect()
  const exchange = s.link.exchange
  s.link.exchange = async (v) => {
    const out = await exchange(v)
    out[10] ^= 1
    return out
  }
  await assert.rejects(s.info(), WireError)
  assert.equal(s.closed, true)
  await assert.rejects(s.call(OP.RELEASE, utf8('DROP')), WireError)
  assert.equal((await b.connect()).state.bound, true)
})
if (process.env.YAAR_IMAGES)
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    test(
      model + ' · actual signed image preflight and wrong target, downgrade, damage rejection',
      async () => {
        const folder = process.env.YAAR_IMAGES + '/' + model + '/'
        const m = JSON.parse(readFileSync(folder + 'manifest.json', 'utf8'))
        const img = new Uint8Array(readFileSync(folder + 'update.bin'))
        await verifyImage(model, '0.1.0', m, img)
        await assert.rejects(verifyImage(model, '0.1.0', { ...m, hardware: 'B' }, img))
        await assert.rejects(verifyImage(model, m.version, m, img))
        await assert.rejects(verifyImage(model === 'AK50' ? 'EF47' : 'AK50', '0.1.0', m, img))
        const other = model.endsWith('D') ? model.slice(0, 4) : model + 'D'
        await assert.rejects(
          verifyImage(other, '0.1.0', { ...m, model: other, hardware: m.hardware === 'D' ? 'C' : 'D' }, img)
        )
        img[1000] ^= 2
        await assert.rejects(verifyImage(model, '0.1.0', m, img))
      }
    )
  }

import { sealBatch, openBatch, stage, syncRow } from '../web/archive.js'
test('offline backup, altered metadata, stale receipts and retry with expanded journal', async () => {
  const b = await bench()
  b.press(0, 4)
  let s = await b.connect()
  const rows = new Map()
  const keep = async (row) => rows.set(row.id, row)
  const remove = async (id) => rows.delete(id)
  const post = async (op, v) => {
    assert.equal(op, 'upload')
    return receiptOf(v.batch)
  }
  const first = await stage(s, '杭州', nullFn, keep)
  function nullFn() {}
  assert.ok(!JSON.stringify(first).includes('杭州'))
  assert.equal((await openBatch(key, first)).city, '杭州')
  await assert.rejects(openBatch(new Uint8Array(16), first))
  await assert.rejects(openBatch(key, { ...first, count: 2 }))
  await assert.rejects(openBatch(key, { ...first, payload: first.payload.slice(0, -4) }))
  await assert.rejects(syncRow(s.key, first, s, async () => ({}), remove))
  await assert.rejects(
    syncRow(
      s.key,
      first,
      s,
      async () => {
        throw new Error('offline')
      },
      remove
    )
  )
  assert.equal(rows.size, 1)
  s.close()
  b.advance(6000)
  b.press(0, 4)
  s = await b.connect()
  assert.equal(s.state.count, 2)
  const old = await syncRow(key, first, s, post, remove)
  assert.equal(old.ack, false)
  assert.equal(s.state.count, 2)
  const second = await stage(s, '', nullFn, keep)
  assert.deepEqual(await syncRow(s.key, second, s, post, remove), { count: 2, ack: true })
  assert.equal(rows.size, 0)
  assert.equal(s.state.count, 0)
})
test('write failure leaves the device journal alone', async () => {
  const b = await bench()
  b.press(0, 4)
  const s = await b.connect()
  await assert.rejects(
    stage(
      s,
      '',
      () => {},
      async () => {
        throw new Error('storage')
      }
    ),
    /暂存失败/
  )
  assert.equal((await s.info()).count, 1)
})

import { pack, unpack, rotatePaper, twoWay } from '../web/paper.js'
test('display frame is exactly 200×200, MSB first, white=1, transparent=white', () => {
  const rgba = unpack(illustration)
  assert.equal(rgba.length, 160000)
  assert.equal(rgba[0], 0)
  assert.equal(rgba[3], 255)
  assert.deepEqual(pack(rgba), illustration)
  assert.deepEqual(pack(rgba, false, true), illustration)
  assert.deepEqual(
    pack(rgba, true),
    illustration.map((x) => x ^ 255)
  )
  rgba[3] = 0
  assert.equal(pack(rgba)[0], 128)
  assert.throws(() => unpack(new Uint8Array(4999)))
})

import { chapters, totals, dayRange, loadReview } from '../web/review.js'
import { Lab, previewChannels } from '../web/lab.js'
test('mixed peer hardware uses each actual PWM transform, independent of the primary', async () => {
  const peers = ['EF47', 'AK50D', 'EF47D'].map((model, i) => ({ model, eid: '01a2070406b' + i }))
  for (const model of ['AK50', 'EF47D']) {
    const l = await Lab.create(model, null, peers, binary),
      b = l.b
    assert.deepEqual(b.models, [model, 'EF47', 'AK50D', 'EF47D'])
    assert.throws(() => b.peer(3, new Uint8Array(6), 'bad'), /型号/)
    assert.throws(() => b.peer(0, new Uint8Array(6), 'AK50'), /同伴/)
    for (let color = 0; color < 8; color++) {
      for (let i = 0; i < 4; i++) b.configure(i, { mode: 3, effect: 2, color, brightness: 90 })
      b.advance(2400)
      const cv = Array.from(b.state(1).pixels.slice(0, 3))
      assert.ok(cv.some(Boolean))
      for (let i of [0, 2, 3]) {
        const raw = Array.from(b.state(i).pixels.slice(0, 3))
        if (b.models[i].endsWith('D')) assert.notDeepEqual(raw, cv)
        else assert.deepEqual(raw, cv)
        const seen = previewChannels(b.models[i], raw)
        assert.ok(
          // Different PWM sums trigger different whole-ring limits. Compare hue at equal peak.
          seen.every((v, j) => Math.abs(cv[j] / Math.max(...cv) - v / Math.max(...seen)) < 0.09),
          JSON.stringify({ model, i, color, cv, raw, seen })
        )
      }
    }
  }
})
test('day review respects date, bookmarks, time gaps and poster minimisation', async () => {
  const items = [
    { id: 2, kind: 5, stamp: 1234 },
    { id: 1, kind: 1, stamp: 1200 },
    { id: 3, kind: 2, mutual: true, stamp: 1300 },
    { id: 4, kind: 4, validated: true, stamp: 4000 },
    { id: 5, kind: 6, stamp: null },
  ]
  for (const item of items)
    Object.assign(item, { note: 'private', peer: { nickname: 'private' }, city: 'private' })
  assert.deepEqual(
    chapters(items).map((g) => g.items.length),
    [1, 2, 1]
  )
  assert.deepEqual(totals(items), { meets: 2, touches: 1, places: 1, marks: 1 })
  assert.throws(() => dayRange('2025-02-29'))
  const range = dayRange('2028-02-29')
  assert.ok(range.end > range.start)
  const r = await loadReview(async (op, data) => {
    assert.equal(op, 'history')
    assert.equal(data.start, range.start)
    return data.before ? { items: items.slice(0, 2) } : { items: items.slice(2, 4), before: 3 }
  }, '2028-02-29')
  assert.equal(r.items.length, 4)
  assert.ok(!JSON.stringify(r.summary).includes('private'))
})
test('USB signal, four-minute trend, weak port limit and high port recovery use real frames', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    const l = await Lab.create(model, null, null, binary),
      b = l.b
    const duty = (i = 0) => b.state(i).pixels.reduce((a, v) => a + v, 0)
    l.setup('cable')
    assert.ok(b.state().usbLimit && !b.state().high && b.health().usb)
    assert.ok(duty() > 0 && duty() <= 300 && duty(1) > 300)
    assert.equal(b.health().flow, 1)
    assert.throws(() => b.source(true))
    l.advance(220000)
    assert.equal(b.health().flow, 1)
    l.advance(24000)
    assert.ok(b.health().flow === 2 && b.health().usbHold)
    const s = await b.connect(true)
    assert.ok(s.state.usbLimit && s.state.usb && !s.state.high && s.state.health.usbHold)
    assert.equal(s.state.health.flow, 2)
    assert.equal(s.state.health.usbCount, 5)
    const bytes = await s.call(OP.HEALTH)
    for (const code of [2, 3, 9, 0x21 + 1, 0x52, 0x59, 0x5f, 0x62, 0xf0]) {
      const bad = bytes.slice()
      bad[41] = code
      assert.throws(() => parseHealth(bad), WireError)
    }
    bytes[41] = 0
    assert.equal(parseHealth(bytes).flow, 0) // pre-1.3.0
    await s.close()
    l.changeSource(1)
    assert.ok(!b.health().usbHold && !b.state().usbLimit && b.state().high && duty() > 300)
    l.act()
    assert.equal(b.health().flow, 3)
    l.changeSource(2)
    assert.ok(!b.state().usbLimit && duty() > 300)
    l.act()
    assert.ok(b.health().flow === 2 && b.state().high && b.state().usbLimit && duty() <= 300)
    b.inject(b.health().percent, 60)
    l.act()
    assert.ok(b.health().flow === 3 && b.health().usbHold && duty() <= 300)
    b.power(0, 3800, true, false)
    assert.ok(!b.state().high && !b.health().flow && b.health().usbHold && !duty())
    b.power(0, 3800, true)
    l.advance(850)
    assert.ok(!b.state().high && b.state().usbLimit)
    l.advance(100)
    assert.ok(b.state().high && b.state().usbLimit)
    l.setup('manual')
    assert.ok(!b.health().usb && !b.health().usbHold && !b.state().usbLimit && duty() > 300)
  }
})
test('rail loss blanks the LP output, records a bookmark and reports failures after recovery', async () => {
  const l = await Lab.create('EF47', null, null, binary)
  l.setup('rail')
  const b = l.b
  const first = b.state()
  assert.ok(first.railActive && first.starts && first.frames && first.pixels.some(Boolean))
  l.act()
  const lost = b.state()
  assert.ok(!lost.railActive && lost.lampReason === 2 && !lost.pixels.some(Boolean))
  assert.ok(lost.count === first.count + 1 && lost.motor)
  assert.ok(b.state(1).pixels.some(Boolean))
  l.fault(0)
  l.advance(2600)
  assert.equal(b.state().starts, first.starts)
  l.advance(500)
  assert.ok(b.state().railActive && b.state().frames > first.frames)
  l.fault(3)
  assert.equal(b.state().lampReason, 3)
  l.fault(2)
  l.advance(3050)
  assert.equal(b.state().lampReason, 5)
  assert.ok(!b.state().railActive)
  const starts = b.state().starts
  l.fault(0)
  l.advance(8000)
  assert.equal(b.state().starts, starts)
  const owner = await b.connect(true)
  assert.ok(owner.state.lampHeld)
  await assert.rejects(owner.call(OP.TEST, bytes(1)), DeviceError)
  b.power(0, 3580)
  await assert.rejects(owner.call(OP.LAMP_CHECK), DeviceError)
  b.power(0, 3800)
  await owner.call(OP.LAMP_CHECK)
  assert.ok(b.state().pixels[1] === 24 && b.state().railActive)
  b.advance(500)
  assert.ok((await owner.info()).lampHeld)
  b.advance(200)
  assert.ok(!(await owner.info()).lampHeld)
  await assert.rejects(owner.call(OP.LAMP_CHECK), DeviceError)
  b.advance(1000)
  owner.close()
  b.configure(0, { mode: 1, color: 1 })
  l.advance(600)
  assert.ok(!b.state().railActive)
  b.power(0, 3580)
  b.configure(0, { mode: 3, effect: 2, color: 1 })
  l.advance(3200)
  assert.equal(b.state().lampReason, 1)
  b.power(0, 3700)
  l.advance(3300)
  assert.ok(b.state().railActive)
  b.power(0, 3570)
  assert.ok(b.state().railActive)
  b.power(0, 3520)
  assert.ok(!b.state().railActive)
  const s = await b.connect()
  assert.equal(s.state.faults & 4098, 4098)
  assert.ok(s.state.ringColdLimited)
  assert.equal(unb64((await s.download()).data).length, 20)
})
test('bench presets: crowded approach then separate third badge, three hops and isolated guard', async () => {
  const l = await Lab.create('AK50', null, null, binary)
  l.setup('crowd')
  l.act()
  l.advance(6000)
  assert.deepEqual(
    l.prev.map((s) => s.confirmed),
    [0, 0, 0, 0]
  )
  l.setLink(1, -80)
  l.setLink(3, -80)
  l.advance(7000)
  assert.deepEqual(
    l.prev.map((s) => s.confirmed),
    [1, 1, 0, 0]
  )
  l.setup('team')
  l.act()
  l.advance(4000)
  assert.deepEqual(
    l.prev.map((s) => s.signal),
    [1, 1, 1, 1]
  )
  l.setLink(5, -127)
  l.advance(46500)
  assert.deepEqual(
    l.prev.map((s) => s.guard),
    [1, 1, 1, 2]
  )
})

import { portableBatch } from '../web/archive.js'
test('import PC and browser backups, strip unknown fields, reject wrong receipt', async () => {
  const b = await bench()
  b.press(0, 4)
  const s = await b.connect()
  const batch = await s.download()
  const receipt = await receiptOf(batch)
  assert.deepEqual(await portableBatch({ ...batch, owner: 'extra' }), batch)
  const pc = { version: 1, batch, receipt, rows: [{ note: 'discard' }] }
  assert.deepEqual(await portableBatch(pc), batch)
  await assert.rejects(portableBatch({ ...pc, receipt: { ...receipt, sha256: 'no' } }))
})

import { layout } from '../web/badge.js'
test('all four models map the logical light walk to the acrylic side of the board', () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D']) {
    const rows = readFileSync(
      new URL(
        '../hardware/' + (model.endsWith('D') ? 'D2/' : '') + model + '/placement.csv',
        import.meta.url
      ),
      'utf8'
    ).split(/\r?\n/)
    const { w, dots } = layout(model)
    assert.equal(dots.length, 10)
    dots.forEach((dot, index) => {
      const ref = model.endsWith('D') ? [5, 4, 3, 2, 1, 10, 9, 8, 7, 6][index] : index + 1
      const line = rows.find((x) => x.startsWith('D' + ref + ',')).split(',')
      assert.equal(line[5], 'B')
      assert.deepEqual(dot, [w - Number(line[3]), Number(line[4])])
    })
  }
})
test('all 40,000 pixel coordinates in each rotation, including negative turns and a bidirectional sign', () => {
  const get = (b, x, y) => (b[(x + 200 * y) >> 3] >> (7 - (x & 7))) & 1
  const n = 200
  const src = Uint8Array.from(illustration, (x, i) => x ^ (i >> 5) ^ ((i * i) >> 8))
  const source = src.slice()
  const views = [0, 1, 2, 3].map((k) => rotatePaper(src, k))
  const dual = twoWay(src)
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      const v = get(src, x, y)
      assert.equal(get(views[0], x, y), v)
      assert.equal(get(views[1], 199 - y, x), v)
      assert.equal(get(views[2], 199 - x, 199 - y), v)
      assert.equal(get(views[3], y, 199 - x), v)
      if (y < 100) assert.equal(get(dual, x, y), v)
    }
  assert.deepEqual(rotatePaper(dual, 2), dual)
  assert.deepEqual(rotatePaper(views[3], 1), src)
  assert.deepEqual(rotatePaper(src, -1), views[3])
  assert.throws(() => rotatePaper(new Uint8Array(4999)))
  assert.throws(() => rotatePaper(src, 0.5))
  assert.deepEqual(src, source)
})
for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D'])
  test(model + ' · retained ink, overwrite, low power, erase and restored panel receipts', async () => {
    const b = await bench(model)
    let s = await b.connect()
    const raw = new Uint8Array(5000).fill(255)
    await s.call(OP.PANEL, bytes(1))
    await s.putCard(0, illustration)
    let r = (await s.info()).display
    assert.ok(!r.target && !r.confirmed)
    await s.call(OP.SHOW, bytes(0))
    r = (await s.info()).display
    assert.ok(r.confirmed && !r.restored && r.stage === 3)
    assert.equal(r.crc, crc32(illustration))
    assert.equal(r.remaining, 180000)
    // Regression: previous hardware marked the last slot DONE even when a new version replaced it.
    await s.putCard(0, raw)
    r = (await s.info()).display
    assert.ok(!r.target && !r.confirmed && r.stage === 0)
    await s.call(OP.SHOW, bytes(0))
    r = (await s.info()).display
    assert.ok(r.white && r.target && !r.confirmed && r.stage === 1)
    assert.equal(r.crc, crc32(raw))
    assert.equal(r.revision, 2)
    b.advance(179950)
    assert.equal((await s.info()).display.remaining, 50)
    b.power(0, 3650)
    b.advance(500)
    assert.equal((await s.info()).display.stage, 5)
    await s.putCard(0, illustration)
    b.power(0, 4000)
    b.advance(5000)
    assert.equal((await s.info()).screen, 0)
    await s.putCard(1, raw)
    await s.call(OP.SHOW, bytes(1))
    assert.equal((await s.info()).screen, 3)
    s.close()
    b.boot()
    s = await b.connect()
    r = (await s.info()).display
    assert.ok(r.white && r.restored && r.confirmed && r.page === 1 && r.stage === 0)
    // Editing the unrelated page cannot claim or drop the previous receipt.
    await s.putCard(0, raw)
    assert.ok((await s.info()).display.restored)
    await s.call(OP.ERASE, bytes(1))
    assert.equal((await s.info()).display.target, false)
    await s.call(OP.PANEL, bytes(0))
    assert.equal((await s.info()).display, undefined)
    s.close()
  })
test('reject contradictory, stale or incomplete screen reports', () => {
  const good = new Uint8Array(16)
  good.set([1, 3, 1, 3, 1, 0, 0, 0, 1])
  assert.equal(parseScreen(good).page, 1)
  for (const [i, v] of [
    [0, 3],
    [1, 8],
    [2, 2],
    [3, 0],
    [3, 1],
    [3, 7],
    [3, 11],
    [3, 16],
    [15, 1],
  ]) {
    const bad = good.slice()
    bad[i] = v
    assert.throws(() => parseScreen(bad), WireError)
  }
  assert.throws(() => parseScreen(good.slice(1)), WireError)
})
