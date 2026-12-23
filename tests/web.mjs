// Node 22+ host to the production C engine compiled into the offline web application.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { advanceTicket, initial, paperDraft, permutation, stopTrading } from '../web/tickets.js'
import { Crowd, review as ruleReview } from '../web/collection.js'
import { lessons, nextLabel } from '../web/solo.js'
import { readCode, peerCode, passBitmap, grouped, stamp } from '../web/passcode.js'
import { checkTray } from '../web/shelf.js'
import { readPixels } from '../web/read-pass.js'
import { Bench, chooseBadge, DEFAULT_CFG } from '../web/device.js'
import {
  WireError,
  Session,
  DeviceError,
  OP,
  configBytes,
  agendaBytes,
  parseAgenda,
  parseNext,
  roomFor,
  parseJournal,
  parseDaylight,
  MODELS,
  revision,
  ownerCode,
  hex,
  unhex,
  unb64,
  crc32,
  bytes,
  u32,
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
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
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
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E'])
    assert.deepEqual(ownerCode('YAAR1:' + model + ':' + code.toUpperCase()), { model, key })
  for (const s of [code.slice(2), 'f'.repeat(32), '0'.repeat(32), '12zz', code + '!', 'YAAR1:BAD:' + code])
    assert.throws(() => ownerCode(s))
  assert.equal(hex(configBytes(DEFAULT_CFG)), '028e120000000119000000')
  assert.throws(() => configBytes({ ...DEFAULT_CFG, mode: 4, team: 0 }))
})
for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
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
    assert.ok(b.state().echoed && b.state(1).echoed)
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
  assert.deepEqual(writes, [OP.AUTH, OP.CLOCK, OP.INFO, OP.HEALTH, OP.AGENDA_INFO, OP.NEXT, OP.JOURNAL])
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
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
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
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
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
        const other = /[DE]$/.test(model) ? model.slice(0, 4) : model + 'D'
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
        if (/[DE]$/.test(b.models[i])) assert.notDeepEqual(raw, cv)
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
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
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
test('all six models map the logical light walk to the acrylic side of the board', () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const rows = readFileSync(
      new URL(
        '../hardware/' +
          (model.endsWith('E') ? 'E1/' : model.endsWith('D') ? 'D2/' : '') +
          model +
          '/placement.csv',
        import.meta.url
      ),
      'utf8'
    ).split(/\r?\n/)
    const { w, dots } = layout(model)
    assert.equal(dots.length, 10)
    dots.forEach((dot, index) => {
      const ref = /[DE]$/.test(model) ? [5, 4, 3, 2, 1, 10, 9, 8, 7, 6][index] : index + 1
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
for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E'])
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

const day = 1800000000
const stops = [7, 19, 270, 773, 1447].map((x, i) => ({
  start: day + 60 * (x + 1),
  lead: [5, 15, 30, 0, 45][i],
}))
test('ticket pocket pauses without dispensing, reloads explicitly, and prints the chosen order', () => {
  for (const policy of ['give', 'trade']) {
    const d = { ...initial(), policy, order: permutation() }
    for (let i = 0; i <= 6; i++) {
      assert.equal(advanceTicket(d), i === 6 ? 'out' : policy)
      assert.equal(advanceTicket(d, 't-hold'), 'rest')
      for (let j = 0; j < 4; j++) assert.equal(advanceTicket(d, 't-offer'), 'rest')
      assert.equal(d.index, i)
      advanceTicket(d, 't-hold')
      advanceTicket(d, 't-offer')
    }
    assert.equal(d.index, 0)
    advanceTicket(d, 't-order', 2)
    advanceTicket(d, 't-order', 3)
    assert.deepEqual(permutation(d.order), [0, 1, 3, 2, 4, 5])
    assert.throws(() => advanceTicket(d, 't-policy', 'ask'))
    assert.throws(() => advanceTicket(d, 't-order', 6))
    const card = paperDraft({ ...d, gift: '新年\u202e小卡', line: '短句' })
    assert.equal(card.main, '新年小卡')
    assert.equal(card.foot, '短句')
    assert.ok(!/可领取|只互换/.test(card.lines))
  }
  for (const a of [[0, 1, 2, 3, 4], [0, 0, 1, 2, 3, 4], [0, 1, 2, 3, 4, 6], [1, 2, 3, 4, , 5], null])
    assert.throws(() => permutation(a))
})
test('closing exchange only removes topic bits 0 and 4, all 256 masks at minimum ATT across six boards', async () => {
  for (const [i, model] of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E'].entries()) {
    const b = await bench(model),
      s = await b.connect(true)
    const unit = s.state.unit
    for (let topics = i; topics < 256; topics += 6) {
      const cfg = {
        ...s.state.cfg,
        mode: topics % 7,
        topics,
        options: topics,
        team: 3324,
        anchor: 555,
        timer: 32,
      }
      await s.configure(cfg)
      const out = await stopTrading(s, () => s, unit)
      assert.deepEqual(out.cfg, { ...cfg, topics: topics & 238 })
      const prev = b.nv.slice()
      await stopTrading(s, () => s, unit)
      assert.deepEqual(b.nv, prev)
    }
    await s.configure({ ...s.state.cfg, topics: 255 })
    const prev = b.nv.slice()
    await assert.rejects(stopTrading(s, () => null, unit))
    await assert.rejects(stopTrading(s, () => s, unit + '?'))
    let twice = false
    await assert.rejects(
      stopTrading(
        s,
        () => {
          if (twice) return null
          twice = true
          return s
        },
        unit
      )
    )
    assert.deepEqual(b.nv, prev)
    s.close()
    await assert.rejects(stopTrading(s, () => s, unit))
    b.boot()
    const reopened = await b.connect(true)
    assert.equal(reopened.state.cfg.topics, 255)
    await stopTrading(reopened, () => reopened, unit)
    reopened.close()
    b.boot()
    assert.equal(b.state().topics, 238)
  }
})
test('solo status rejects contradictory bands, rows, ranges and capability flags', () => {
  for (const ms of [0, 1999, 2000, 59999, 60000, 300000, 300001, 900000, 900001, 10800000, 172800000]) {
    const band = ms <= 300000 ? 1 : ms <= 900000 ? 2 : 3
    const b = bytes(1, band, 2, 4, ...u32(ms), 5)
    const n = parseNext(b)
    assert.deepEqual(n, { band, kind: 2, row: 4, ms, motor: true, lights: false, soloLock: true })
    assert.match(nextLabel(n), /第 4 场 · 开场/)
    for (const [i, x] of [
      [0, 2],
      [1, band + 1],
      [2, 0],
      [2, 4],
      [2, 8],
      [3, 0],
      [3, 6],
      [8, 8],
    ]) {
      const bad = b.slice()
      bad[i] = x
      assert.throws(() => parseNext(bad), WireError)
    }
    for (let n = 0; n < 9; n++) assert.throws(() => parseNext(b.slice(0, n)), WireError)
  }
  for (const [k, row, ms] of [
    [1, 1, 172800001],
    [3, 0, 10800001],
    [3, 1, 900001],
    [4, 0, 1],
  ]) {
    assert.throws(() => parseNext(bytes(1, k === 4 ? 4 : 3, k, row, ...u32(ms), 3)), WireError)
  }
})

test('solo lessons sample real firmware signals without touching a connected badge or its itinerary', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const b = await bench(model)
    b.boot(false, 1800000000)
    const s = await b.connect(true)
    await s.setAgenda([{ start: 1800001200, lead: 10 }])
    const before = await s.info()
    const flash = b.nv.slice()
    assert.equal(before.next.ms, 600000)
    assert.equal(before.next.soloLock, false)
    const cases = await lessons(model, binary)
    assert.deepEqual(
      cases.map((c) => [c.band, c.row, c.lead, c.pattern]),
      [
        [1, 3, true, [85]],
        [2, 2, false, [85, 135, 85]],
        [3, 0, false, [85, 135, 85, 135, 85]],
        [4, 0, false, [85, 465, 85]],
      ]
    )
    assert.deepEqual(
      cases.map((c) => c.colors.flatMap((col, i) => (col ? [i] : []))),
      [
        [0, 7],
        [0, 1, 8],
        [0, 1, 2, 5, 6, 7, 8, 9],
        [4, 5],
      ]
    )
    assert.deepEqual(b.nv, flash)
    assert.deepEqual((await s.info()).next, before.next)
    assert.deepEqual(s.state.cfg, before.cfg)
    s.close()
  }
})
test('solo lock survives reboot and pause, rejects discovery, and permits only deliberate maintenance', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const b = await bench(model)
    const s = await b.connect(true)
    const c = { ...s.state.cfg, mode: 6, topics: 207 }
    assert.ok((await s.configure(c)).next.soloLock)
    assert.ok((await s.configure({ ...c, mode: 0 })).next.soloLock)
    s.close()
    b.boot(true)
    assert.equal(b.state().mode, 0)
    b.press(0, 5)
    assert.equal(b.state().mode, 6)
    b.press(0, 1)
    for (let i = 1; i < 4; i++) b.link(0, i, -32)
    b.advance(120000)
    const q = b.state()
    assert.ok(q.soloLock && !q.profile && !q.window && !q.count)
    for (let i = 1; i < 4; i++) assert.equal(b.state(i).count, 0)
    b.press(0, 3)
    assert.equal(b.state().window, 1)
    b.press(0, 0)
    assert.equal(b.state().window, 0)
    assert.equal(b.state().peek, 4)
    b.press(0, 3)
    b.advance(89999)
    assert.equal(b.state().window, 1)
    b.advance(1)
    assert.equal(b.state().window, 0)
    const r = await b.connect(true)
    assert.equal(r.state.cfg.topics, 207)
    await r.configure({ ...c, mode: 2 })
    r.close()
    assert.ok(!b.state().soloLock && b.state().profile)
    const erased = b.nv.slice()
    erased.fill(255, erased.length - 8192)
    const lost = await bench(model, erased)
    assert.ok(!lost.state().bound && !lost.state().profile)
  }
})
test('agenda encodes the same eleven bytes as the Python client and rejects contradictory status', () => {
  assert.equal(hex(agendaBytes(stops, true, day + 6)), '88c3c9510c07fea0602cf4')
  for (const pair of [
    [null],
    [...stops, stops[4]],
    [stops[1], stops[0]],
    [{ start: day, lead: 0 }],
    [{ start: day + 21, lead: 3 }],
    [{ start: day + 60, lead: 6 }],
    [{ start: day + 60, lead: 5 }],
  ])
    assert.throws(() => agendaBytes(pair, false, day))
  const reply = bytes(1, 1, ...agendaBytes(stops, true), 0, 210, 73, 107, 0, 0, 0, 0, 0, 210, 73, 107)
  // Require a canonical encoding, disjoint progress and a known clock state.
  const view = new DataView(reply.buffer)
  view.setUint32(13, day, true)
  view.setUint32(21, day, true)
  assert.deepEqual(parseAgenda(reply).rows, stops)
  assert.throws(() => parseAgenda(reply.slice(0, 24)), WireError)
  for (const [i, mask] of [
    [0, 1],
    [1, 64],
    [5, 128],
    [18, 1],
    [20, 128],
  ]) {
    const bad = reply.slice()
    bad[i] ^= mask
    assert.throws(() => parseAgenda(bad), WireError)
  }
  reply[17] = 1
  reply[19] = 1
  assert.throws(() => parseAgenda(reply), WireError)
})
test('four virtual badges, agenda at MTU 23, same-frame collision, no encounter log and no retry replay', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const b = await bench(model)
    b.boot(false, day)
    const transport = b.transport(true)
    const exchange = transport.exchange,
      writes = []
    transport.exchange = async (packet) => {
      writes.push([packet[0], packet.length])
      return exchange(packet)
    }
    let session = await Session.connect(transport, key)
    const rows = [
      { start: day + 240, lead: 3 },
      { start: day + 420, lead: 3 },
    ]
    assert.deepEqual(session.state.agenda.rows, [])
    const ack = await session.setAgenda(rows)
    assert.equal(ack.issued, day)
    assert.ok(ack.clock && ack.backup && ack.motor && ack.lights)
    assert.deepEqual(
      writes.filter(([op]) => op === OP.AGENDA),
      [[68, 20]]
    )
    await session.configure({ ...DEFAULT_CFG, mode: 1 })
    session.close()
    b.advance(60000)
    assert.equal(b.state().cue, 1)
    assert.ok(b.state().departure && b.state().motor)
    b.advance(680)
    const px = b.state().pixels
    assert.ok(px.slice(0, 3).some(Boolean) && !px.slice(3, 27).some(Boolean))
    assert.deepEqual(px.slice(0, 3), px.slice(27))
    b.boot(true, day + 62)
    b.advance(300)
    assert.equal(b.state().cue, 0)
    session = await b.connect(true)
    assert.equal((await session.setAgenda(rows)).dispatched, 32)
    assert.equal(await session.download(), null)
    session.close()
    b.advance(178000)
    assert.equal(b.state().cue, 1)
    assert.equal(b.state().departure, false)
    b.advance(6500)
    assert.equal(b.state().cue, 2)
    assert.equal(b.state().departure, true)
    assert.equal(b.agenda().dispatched, 97)
    session = await b.connect()
    assert.deepEqual((await session.setAgenda([])).rows, [])
    session.close()
    b.boot(true, day + 420)
    b.advance(1000)
    assert.equal(b.state().cue, 0)
    assert.equal(b.agenda().issued, 0)
  }
})
test('motor-only agenda stays dark in sync, refuses disabled haptics, expires offline and leaves only time data', async () => {
  const b = await bench()
  b.boot(false, day)
  let s = await b.connect()
  await s.configure({ ...DEFAULT_CFG, mode: 3, options: 16 })
  await assert.rejects(s.setAgenda(stops, true), DeviceError)
  await s.configure({ ...DEFAULT_CFG, mode: 3 })
  await s.setAgenda(
    stops.map((row) => ({ ...row, title: '不上传的场次' })),
    true
  )
  assert.equal(JSON.stringify(s.state.agenda).includes('不上传'), false)
  s.close()
  b.advance(180000)
  assert.ok(b.state().cue && b.state().dark && b.state().motor)
  b.advance(1000)
  assert.equal(b.state().pixels.some(Boolean), false)
  b.boot(true, day + 90000)
  b.advance(1500)
  assert.equal(b.state().cue, 0)
  const a = b.agenda()
  assert.equal(a.dispatched, 32)
  assert.equal(a.dispatched | a.skipped, 767)
  s = await b.connect()
  await s.call(OP.RELEASE, utf8('DROP'))
  s.close()
  b.boot(true, day)
  assert.equal(b.agenda().issued, 0)
})

import {
  localMinute,
  parseLocal,
  reconcile,
  shortTitle,
  samples,
  agendaIssues,
  remember,
  upcoming,
  validate,
} from '../web/agenda.js'
import { blankPaper } from '../web/paper.js'
test('local agenda rejects DST gaps, repeated wall times and misleading labels', () => {
  const old = process.env.TZ
  try {
    process.env.TZ = 'America/New_York'
    assert.throws(() => parseLocal('2026-11-01T01:30'), /重复/)
    assert.throws(() => parseLocal('2026-03-08T02:30'), /不存在/)
    process.env.TZ = 'Australia/Lord_Howe'
    assert.throws(() => parseLocal('2026-04-05T01:45'), /重复/)
    process.env.TZ = 'Asia/Shanghai'
    const t = parseLocal('2028-02-29T23:55')
    assert.equal(localMinute(t + 600), '2028-03-01T00:05')
    assert.throws(() => parseLocal('2027-02-29T23:55'))
    assert.equal(shortTitle('👩‍💻跨\u202E夜签到啦'), '👩‍💻跨夜签到啦')
    assert.throws(() => shortTitle('一二三四五六七八九'))
    assert.deepEqual(agendaIssues(samples(day)), [])
    const tie = [
      { start: t, lead: 0 },
      { start: t + 180, lead: 3 },
    ]
    assert.match(agendaIssues(tie)[0], /同一分钟/)
    assert.equal(upcoming({ rows: tie })[0].lead, false)
    tie[1].lead = 5
    assert.match(agendaIssues(tie)[0], /开场前/)
  } finally {
    if (old === undefined) delete process.env.TZ
    else process.env.TZ = old
  }
})
test('temporary agenda edits survive only one unit, repeated saves preserve progress and switching wipes staged paper', async () => {
  const b = await bench()
  b.boot(false, day)
  const session = await b.connect()
  const d = { paper: blankPaper(), session }
  const a = await session.setAgenda(stops, true)
  const rows = stops.map((r) => ({ ...r, title: '临时' }))
  remember(d, rows)
  d.agendaDraft = { unit: session.state.unit, rows, zone: Intl.DateTimeFormat().resolvedOptions().timeZone }
  const raw = new Uint8Array(5000)
  d.paper.cards[0] = { agendaUnit: d.agendaNames.unit, raw }
  reconcile(d)
  assert.equal(d.agendaDraft.rows[1].title, '临时')
  const base = { rows, dark: true }
  assert.ok(validate(base, { ...a, epoch: day + 10000 }, session.state.cfg))
  assert.throws(
    () => validate({ ...base, dark: false }, { ...a, epoch: day + 10000 }, session.state.cfg),
    /15 秒/
  )
  d.session = { state: { ...session.state, unit: 'another-unit' } }
  reconcile(d)
  assert.equal(d.agendaDraft, null)
  assert.equal(d.agendaNames, null)
  assert.equal(d.paper.cards[0].type, 'meet')
  assert.ok(raw.every((n) => n === 255))
  session.close()
})

import { practice, estimate, available, burst } from '../web/portrait.js'
import { analyze, pick, sizeFor } from '../web/contactsheet.js'

test('only a verified team session may request the 8 s light window', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const b = await bench(model)
    const s = await b.connect(true)
    assert.match(available(s), /组队/)
    await assert.rejects(s.groupLight(12), /组队/)
    await s.configure({ ...s.state.cfg, mode: 4, team: 12 })
    assert.equal(available(s), '')
    const seq = s.seq
    for (const x of [null, 0, 13, 10000, '12', true, 12.1]) await assert.rejects(s.groupLight(x))
    const v = s.state.version
    s.state.version = '1.8.0'
    assert.match(available(s), /1.9.0/)
    await assert.rejects(s.groupLight(12), /1.9.0/)
    s.state.version = v
    assert.equal(s.seq, seq)
    assert.deepEqual(await s.groupLight(12), { countdown: 8000, disconnect: 1250, duration: 3000 })
    assert.equal(b.state().signal, 0)
    await assert.rejects(s.call(OP.CALL, bytes(3)), DeviceError)
    b.advance(500)
    s.close()
    assert.equal(b.state().signal, 3)
    b.advance(10499)
    assert.equal(b.state().signal, 3)
    b.advance(1)
    assert.equal(b.state().signal, 0)
    assert.match(available(s), /连接/)
    const t = await b.connect()
    await t.groupLight(12)
    b.advance(1251)
    t.close()
    assert.equal(b.state().signal, 0)
    const u = await b.connect()
    await u.groupLight(12)
    await u.call(OP.ABORT)
    u.close()
    assert.equal(b.state().signal, 0)
  }
})
test('group-light reply never silently changes timing', async () => {
  const b = await bench()
  b.configure(0, { mode: 4, team: 15 })
  const s = await b.connect()
  try {
    for (let i = 0; i <= 6; i++) {
      s.call = async () => {
        const reply = bytes(64, 31, 226, 4, 184, 11)
        if (i === 6) return reply.slice(1)
        reply[i] ^= 1
        return reply
      }
      await assert.rejects(s.groupLight(15), WireError)
    }
  } finally {
    s.close()
  }
  assert.equal(b.state().signal, 0)
})
test('rehearsal lights are four simulated LP5030 registers, no persistent bench data', async () => {
  const b = await bench()
  const before = b.nv.slice()
  const render = await practice(binary)
  assert.deepEqual(
    render(0).map((s) => s.signal),
    [3, 0, 0, 0]
  )
  assert.deepEqual(
    render(300).map((s) => s.signal),
    [3, 3, 3, 0]
  )
  const waiting = render(3200)
  assert.ok(waiting.every((s) => s.signal === 3 && s.pixels[0] && s.pixels.filter(Boolean).length < 30))
  for (const ms of burst) {
    const lit = render(ms)
    assert.ok(lit.every((s) => s.signal === 3 && s.pixels.every(Boolean) && s.railActive && !s.motor))
    assert.deepEqual(
      lit.map((s) => s.pixels[0]),
      [56, 56, 113, 113]
    )
    assert.deepEqual(
      lit.map((s) => s.count),
      [1, 2, 2, 1]
    )
  }
  assert.ok(render(11200).every((s) => !s.signal && !s.pixels.some(Boolean)))
  assert.deepEqual(b.nv, before)
})
test('phone budget, conservative disconnect, three in-window exposures', () => {
  assert.deepEqual(burst, [8920, 9460, 10000])
  for (const rtt of [0, 0.1, 100, 800]) {
    const t = estimate(324.5, 324.5 + rtt)
    assert.ok(Math.abs(t - 324.5 - rtt / 2) < 1e-6)
    for (const target of burst) {
      for (const delta of [-150, 150])
        for (const direction of [-1, 1]) {
          const x = target + (direction * rtt) / 2 + delta
          assert.ok(x > 8000 && x < 11000)
        }
    }
  }
  for (const n of [-1, NaN, 800.01, Infinity]) assert.throws(() => estimate(0, n))
})
test('whole-frame ranking penalizes clipping, flat areas and resizes without cropping', () => {
  const image = (f) =>
    Uint8ClampedArray.from({ length: 64 * 48 * 4 }, (_, i) => (i % 4 === 3 ? 255 : f(Math.floor(i / 4))))
  const rank = (f) => analyze(image(f), 64, 48)
  const base = rank(() => 120),
    shadow = rank(() => 5),
    white = rank(() => 255),
    line = rank((i) => (i % 4 < 2 ? 148 : 70))
  assert.equal(pick([shadow, base, line]), 2)
  assert.equal(pick([white, base, shadow]), 1)
  assert.equal(pick([line, line, base]), 0)
  assert.equal(shadow.fraction, 1)
  assert.throws(() => analyze(bytes(0), 5, 4))
  assert.deepEqual(sizeFor(4096, 3072), [1920, 1440])
  assert.deepEqual(sizeFor(540, 960), [540, 960])
  assert.deepEqual(sizeFor(2160, 3840), [1080, 1920])
  for (const n of [0, -3, NaN, 1.2]) assert.throws(() => sizeFor(100, n))
})

import { spread } from '../web/rhythm.js'
test('shortest circular span includes all members, including at the 2 s seam', () => {
  assert.equal(spread([1997, 4]), 7)
  assert.equal(spread([1968, 1999, 14, 48]), 80)
  assert.equal(spread([1, 1, 1]), 0)
  assert.equal(spread([1500, 0, 1000, 500]), 1500)
  assert.equal(spread([]), null)
})
for (const model of ['AK50', 'AK50D', 'EF47', 'EF47D', 'AK50E', 'EF47E']) {
  test(
    model + ' · four lights converge, split, relay, abandon an absent leader, rejoin and keep the book empty',
    async () => {
      const l = await Lab.create(model, null, null, binary)
      l.b.boot(false, 1774357100)
      assert.throws(() => l.arrange('circle'))
      assert.throws(() => l.b.stagger(0, 10))
      l.setup('rhythm')
      const read = () => l.rhythm.snapshot(l)
      assert.equal(read().ms, 1500)
      assert.throws(() => l.b.stagger(0, 2000))
      assert.throws(() => l.b.stagger(1, -1))
      assert.throws(() => l.b.stagger(4, 0))
      assert.throws(() => l.arrange('rows'))
      assert.ok(read().states.every((s) => s.profile === 9))
      l.advance(7000)
      assert.ok(read().ms <= 60 && read().agreed)
      assert.ok(read().states.every((s) => s.profile === 6))
      l.arrange('row')
      l.advance(7000)
      assert.equal(l.rssi.filter((v) => v > -101).length, 3)
      assert.deepEqual(
        read()
          .states.map((s) => s.hops)
          .sort(),
        [0, 1, 2, 3]
      )
      assert.ok(read().agreed && read().ms <= 90)
      l.arrange('split')
      l.advance(7000)
      assert.equal(l.rssi.filter((v) => v > -101).length, 2)
      assert.equal(read().agreed, false)
      assert.ok(read().ms > 850)
      l.arrange('circle')
      l.advance(7000)
      assert.ok(read().ms <= 60 && read().agreed)
      const lead = read().lead
      l.arrange('leave')
      assert.equal(l.rhythm.away, lead)
      assert.equal(read().members.length, 3)
      l.advance(7000)
      assert.ok(read().agreed && read().lead !== lead && read().ms <= 60)
      assert.ok(read().states.every((s) => s.count === 0 && s.referenceAge < 5000))
      assert.ok(l.rhythm.history.length <= 224 && l.rhythm.history.length >= 140)
      assert.ok(l.rhythm.history.at(-1).duty[lead] === null)
      l.arrange('circle')
      l.advance(7000)
      assert.equal(read().lead, lead)
      assert.ok(read().agreed && read().ms <= 60)
      l.b.press(1, 0)
      assert.throws(() => l.arrange('row'))
      l.act()
      assert.equal(read().ms, 1500)
      l.b.press(1, 5)
      assert.equal(read().members.length, 3)
      l.setup('team')
      assert.equal(l.rhythm, null)
      assert.ok(readTeam(l.b))
    }
  )
}
function readTeam(b) {
  return [0, 1, 2, 3].every((i) => b.state(i).mode === 4 && b.state(i).crest === 0)
}

test('1.11 client never sends collection commands to 1.10 badges', async () => {
  const b = await bench(),
    s = await b.connect(),
    send = s.call.bind(s),
    calls = []
  s.call = async (op, body) => {
    calls.push(op)
    const reply = await send(op, body)
    if (op === OP.INFO) {
      reply[3] = 10
      reply[4] = 0
    }
    return reply
  }
  const status = await s.info()
  assert.equal(status.version, '1.10.0')
  assert.equal(status.journal, undefined)
  await assert.rejects(s.collection(1))
  assert.deepEqual(calls, [OP.INFO, OP.HEALTH, OP.AGENDA_INFO, OP.NEXT])
  s.close()
})

test('journal validation rejects cross-field errors and checks 24,592 capacity bounds', () => {
  for (let p = 0; p < 4; p++)
    for (let n = 0; n <= 1536; n++) {
      const rem = roomFor(p, n)
      const b = bytes(p, 0, ...rem.flatMap((r) => [r, r >> 8]), (p === 3 ? 2 : 0) | (n === 1536 ? 4 : 0))
      const status = {
        cfg: { mode: 2, options: 18 },
        count: n,
        next: { soloLock: p === 3 },
        storageFault: false,
      }
      assert.deepEqual(parseJournal(b, status).remaining, rem)
      b[6] ^= 1
      assert.throws(() => parseJournal(b), WireError)
    }
  for (const b of [
    bytes(),
    bytes(3, 15, 0, 0, 0, 0, 0, 0, 0, 0, 7),
    bytes(1, 16, 0, 0, 0, 0, 0, 0, 0, 0, 4),
    bytes(1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 6),
  ])
    assert.throws(() => parseJournal(b), WireError)
  for (const pair of [
    [4, 3],
    [true, 0],
    [0, -1],
    [1, 1537],
    [0, 0.5],
  ])
    assert.throws(() => roomFor(...pair), WireError)
})

test('journal selection is persistent, standby is silent, and each key invitation is reversible', async () => {
  for (const model of ['AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']) {
    const b = await bench(model)
    let s = await b.connect(true)
    const c = { ...s.state.cfg, mode: 4, team: 932, topics: 16, options: 19 }
    assert.equal(s.state.journal.rule, 0)
    for (const r of [4, '1', null, true, 1.5, -1]) await assert.rejects(s.collection(r))
    await s.configure(c)
    assert.match(ruleReview(s.state, 3, false), /仍会广播/)
    assert.equal((await s.collection(3)).journal.hand, false)
    const state = await s.collection(3, true)
    assert.ok(state.next.soloLock && state.journal.hand && !state.journal.automatic)
    assert.deepEqual(state.cfg, { ...c, mode: 2 })
    s.close()
    b.boot(true)
    assert.ok(!b.state().profile && b.state().handLock)
    b.press(0, 1)
    b.press(0, 2)
    b.link(0, 1, -36)
    b.advance(2500)
    assert.equal(b.state().window, 0)
    assert.equal(b.state().count, 0)
    assert.equal(b.state(1).count, 0)
    b.press(0, 0)
    b.advance(14000)
    assert.equal(b.state().encounterLeft, 1000)
    assert.ok(b.state().armed && !b.state().count && b.state(1).count === 1)
    b.press(0, 1)
    assert.equal(b.state().profile, 0)
    b.press(0, 0)
    b.press(1, 0)
    b.advance(6000)
    assert.ok(b.state().confirmed && b.state().echoed && b.state(1).echoed)
    assert.equal(b.state().count, 1)
    b.advance(6000)
    assert.equal(b.state().profile, 0)
    s = await b.connect()
    assert.equal(s.state.journal.remaining[3], 1535)
    assert.ok(s.state.journal.held & 2 || s.state.journal.held & 1)
    const changed = await s.collection(1)
    assert.ok(!changed.next.soloLock && changed.journal.automatic)
    assert.deepEqual(changed.journal.remaining, [1279, 1439, 1503, 1535])
    assert.equal(changed.journal.held, 0)
    s.close()
    b.boot(true)
    assert.ok(!b.state().handLock && b.state().profile)
    assert.equal(b.state().rule, 1)
  }
})

test('last row replay isolates the real journal and refuses to populate any main NOR', async () => {
  const b = await bench(),
    s = await b.connect(true)
  await s.collection(2, true)
  const status = s.state,
    flash = b.nv.slice()
  for (const i of [-1, 0, 4]) assert.throws(() => b.visitors(i, 1, 1800, 12))
  assert.equal(b.x.visitors(0, 1, 1800, 12), 0)
  assert.equal(b.x.tally(0), 0)
  const c = await Crowd.create('EF47D', binary)
  const own = c.benches.map((k) => k.nv.slice())
  for (const [i, k] of c.benches.entries()) {
    assert.equal(k.x.visitors(0, 1, 240, 3), 0)
    assert.deepEqual(k.nv, own[i])
  }
  for (const scene of ['pair', 'alone', 'third'])
    for (const n of [240, 1535, 1800, 4800])
      for (const every of [0, 3, 12]) {
        const r = c.reset(n, every, scene)
        assert.equal(r[0].count, Math.min(1536, n))
        assert.equal(r[1].count <= 1440, true)
        assert.equal(r[2].count, Math.min(every ? Math.floor(n / every) : 0, 1440))
        assert.equal(r[3].profile, 0)
        const q = c.step(6000)
        assert.equal(q[3].left > 0, true)
        const end = c.step(22000)
        for (let i = 0; i < 4; i++) {
          const ok = (i > 0 || n < 1536) && scene === 'pair'
          assert.equal(end[i].echoed, ok)
          assert.equal(end[i].touch, +ok)
          assert.equal(end[i].count, end[i].walk + end[i].topics + end[i].touch)
          assert.equal(end[i].left, 0)
          assert.ok(!end[i].armed && !end[i].confirmed)
          assert.deepEqual(c.benches[i].nv, own[i])
        }
        assert.equal(end[3].profile, 0)
      }
  c.reset()
  assert.throws(() => c.cancel())
  c.step(1000)
  assert.equal(c.cancel()[3].profile, 0)
  assert.equal(c.step(6000)[3].touch, 0)
  c.reset()
  c.step(6000)
  const t = c.cancel()[3]
  assert.ok(!t.profile && t.touch === 1 && t.echoed)
  assert.deepEqual(b.nv, flash)
  const after = await s.info()
  assert.equal(after.generation, status.generation)
  assert.equal(after.crc, status.crc)
  assert.deepEqual(after.journal, status.journal)
  s.close()
})

const selfCode = 'YR1AC260WKGW0A6QX2SYSRDQHG7Q2ZHVECM',
  peerVisible = 'YR1AC260WKJ35Y21C00MWKYRJE3K4NY5J73'
test('YR1 optical codes: Python vectors, clock guard, self, alternative station and non-QR content', () => {
  const ref = readCode(selfCode),
    now = 1799993000
  assert.deepEqual(ref, { code: selfCode, site: 'AC26', tail: 'HVECM', minute: 1800000000 })
  assert.equal(stamp(ref.minute), '01-15 16:00')
  assert.equal(grouped(peerVisible).length, 41)
  assert.deepEqual(peerCode(grouped(peerVisible).toLowerCase(), selfCode, now), readCode(peerVisible))
  assert.throws(() => peerCode('YR1BBBB0WKJ35Y21C00MWKYRJE3K4NY5J20', selfCode, now), /站点/)
  assert.throws(() => peerCode(selfCode, selfCode, now), /自己/)
  for (const when of [1800000060, 1700000000, NaN])
    assert.throws(() => peerCode(peerVisible, selfCode, when), /过期/)
  for (const bad of [
    'https://example.org',
    null,
    'YAAR:owner:{key}',
    '😀',
    'YR1' + selfCode.slice(3, -1),
    '０'.repeat(35),
  ])
    assert.throws(() => readCode(bad))
  for (let i = 0; i < selfCode.length; i++) {
    const wrong = selfCode.slice(0, i) + (selfCode[i] === 'A' ? 'B' : 'A') + selfCode.slice(i + 1)
    assert.throws(() => readCode(wrong))
  }
  assert.equal(passBitmap(ref.code).length, 5000)
})
test('offline tray purges expired peers and owner, rejects malformed, mixed and repeated entries', () => {
  const t = { code: peerVisible, expires: 1800075200, peers: [selfCode] }
  assert.deepEqual(checkTray(t, 1800000059), t)
  assert.deepEqual(checkTray(t, 1800000060), { ...t, peers: [] })
  assert.equal(checkTray(t, 1800075200), null)
  for (const peers of [
    [selfCode, selfCode],
    [peerVisible],
    ['YR1BBBB0WKJ35Y21C00MWKYRJE3K4NY5J20'],
    0,
    null,
    ['\x00'],
  ])
    assert.throws(() => checkTray({ ...t, peers }, 1799999999))
  for (const expires of [1, Infinity, 1800075259])
    assert.throws(() => checkTray({ ...t, expires }, 1799999999))
})
test('QR worker rejects out-of-range frames ahead of WASM, never returns a raw frame', async () => {
  for (const f of [
    {},
    null,
    { width: 100, height: 100, data: new Uint8Array(40000) },
    { width: 200, height: 100, data: new Uint8ClampedArray(220) },
    { width: 1450, height: 160, data: new Uint8ClampedArray(1450 * 160 * 4) },
  ])
    assert.deepEqual(await readPixels(f), { issue: 'size' })
})

import { trace, description } from '../web/daylight.js'
import { agendaCenters, printEdition, edgeTicks, windowPoints } from '../web/insert.js'
test('six board profiles, signed tags, status holes and both printable faces match the assembly coordinates', () => {
  assert.equal(MODELS.length, 7)
  for (const [id, model] of MODELS.entries()) {
    if (!id) continue
    assert.equal(revision(model), id < 3 ? 'C' : id < 5 ? 'D' : 'E')
    const edition = printEdition(model)
    assert.equal(edition, id < 3 ? 'C2' : id < 5 ? 'D2' : 'E1')
    const { dots, w } = layout(model)
    assert.deepEqual(
      agendaCenters(model),
      dots.slice(0, 5).map((p) => p[1])
    )
    const edges = edgeTicks(model)
    assert.equal(edges.length, id <= 2 ? 0 : 10)
    for (const t of edges) assert.equal(t.y, dots[t.pixel][1])
    const windows = windowPoints(model)
    assert.equal(windows.length, id <= 2 ? 14 : id <= 4 ? 0 : 4)
    if (id >= 5) {
      const csv = readFileSync(
        new URL('../hardware/E1/' + model + '/placement.csv', import.meta.url),
        'utf8'
      ).split(/\r?\n/)
      for (const [i, [x, y]] of windows.entries()) {
        const f = csv.find((l) => l.startsWith('D' + (17 + i) + ',')).split(',')
        assert.deepEqual([x, y], [w - Number(f[3]), Number(f[4])])
      }
    }
  }
  for (const model of ['AK50F', 'AK50EE', 'EF47B', '']) assert.equal(revision(model), null)
})
test('daylight reports distinguish window light, clipped output, self-light and stale readings', () => {
  const v = bytes(2, 69, 0, 0, 1, 0, 8, 0, 70, 0, 1, 20)
  const r = parseDaylight(v)
  assert.ok(r.clean && r.folded && r.lux === 0.5)
  for (const x of [0, 1, 2, 65 + 16, 65 + 8, 128, 255])
    assert.throws(() => parseDaylight(bytes(2, x, ...v.slice(2))), WireError)
  for (const bad of [v.slice(0, 11), bytes(1, ...v.slice(1)), bytes(2, 69, 1, ...v.slice(3))])
    assert.throws(() => parseDaylight(bad), WireError)
})
test('E1 automatic light at ATT MTU 23, preview isolation, mode restore, optional absence on earlier boards', async () => {
  for (const model of MODELS.slice(1)) {
    const b = await bench(model)
    const s = await b.connect(true)
    if (revision(model) !== 'E') {
      assert.equal(s.state.daylight, undefined)
      assert.equal(b.daylight(), null)
      assert.throws(() => b.ambient(30))
      await assert.rejects(s.call(OP.DAYLIGHT), DeviceError)
      continue
    }
    assert.equal(s.state.daylight.mode, 0)
    for (const bad of [3, true, -1, 0.1, '1']) await assert.rejects(s.daylight(bad))
    await s.daylight(2)
    b.advance(1200)
    const a = await s.daylight()
    assert.ok(a.clean && a.lux > 299 && a.lux < 301 && a.cap === 160)
    const nv = b.nv.slice()
    const n = b.x.revision()
    for (let i = 0; i < 5; i++) await s.daylight(2)
    assert.equal(n, b.x.revision())
    b.ambient(0.1)
    b.advance(3500)
    const dark = await s.daylight()
    assert.ok(dark.folded && dark.cap === 0 && dark.lux === 0.1)
    b.ambient(740)
    b.advance(4800)
    const bright = await s.daylight()
    assert.ok(bright.cap === 255 && !bright.folded)
    assert.deepEqual(b.nv, nv)
    s.close()
    const fresh = await bench(model, nv)
    const owner = await fresh.connect()
    assert.equal(owner.state.daylight.mode, 2)
    assert.equal(owner.state.daylight.sample, 0)
    assert.ok(!owner.state.daylight.folded)
    owner.close()
  }
})
test('18-second studio, six-model isolation, reflected light, disconnection, stale data and saturation', async () => {
  for (const model of ['AK50E', 'EF47E']) {
    const manual = await trace(model, 176, 0, 0, binary)
    const dim = await trace(model, 176, 1, 0, binary)
    const clean = await trace(model, 176, 2, 0, binary)
    assert.equal(clean.frames.length, 361)
    assert.ok(clean.frames[50].codes === manual.frames[50].codes)
    assert.ok(clean.frames[140].v.cap === 12 && dim.frames[340].v.cap === 12)
    assert.ok(clean.frames[230].v.folded && !clean.frames[230].rail)
    assert.equal(clean.frames[340].starts, 2)
    assert.equal(clean.frames[340].codes, manual.frames[340].codes)
    assert.ok(clean.sum < manual.sum && clean.sum > dim.sum)
    for (const issue of [1, 2, 3, 4]) {
      const noisy = await trace(model, 176, 2, issue, binary)
      const x = noisy.frames[230]
      const why = description(x.v)
      if (issue === 1)
        assert.ok(x.v.fault && !x.codes && noisy.frames[340].codes === manual.frames[340].codes)
      if (issue === 2) assert.ok(x.v.unstable && why.includes('不一致') && x.v.cap <= 24)
      if (issue === 3) assert.ok(x.v.saturated && why.includes('过强') && x.v.cap <= 24)
      if (issue === 4) assert.ok(!x.v.folded && x.v.lit && x.rail && x.codes > 0 && x.v.lux === null)
    }
  }
})
import { passage } from '../web/tide.js'
test('FE1 optical bench bounds, isolation and reset',async()=>{
 for (const id of MODELS.slice(1)){
   const b=await Bench.create(id,null,binary)
   assert.equal(b.lightbox(),null)
   const before=b.nv.slice()
   if(!id.endsWith('E')){
     assert.throws(()=>b.pouch(1,550))
     continue
   }
   for(const bad of [[3,0],[1,-1],[1,NaN],[0,150000001],[2,5,1601],[1,7,100,131],
                  [0,1,0,69],[1,1,0,100,10000001],[1,1,0,100,2**32+1],[2,110.5]]){
       assert.throws(()=>b.pouch(...bad))
   }
   assert.equal(b.lightbox(),null)
   b.pouch(2,550,650)
   b.advance(25)
   assert.equal(b.lightbox().input,550)
   assert.throws(()=>b.ambient(150))
   assert.deepEqual(b.nv,before)
   b.boot(false)
   assert.equal(b.lightbox(),null)
 }
 for (const bad of [[4,0],[0,-1],[3,3,3],[0,0,0,3],[1,1,2,1,0],[1,0,NaN],[-1,0]]) {
   await assert.rejects(passage(binary,...bad))
 }
})
test('FE1 paired optics: 288 native reference traces and 276768 browser frames',async()=>{
 const csv=readFileSync(new URL('../verification/E1/optical-reference.csv',import.meta.url),'utf8').trimEnd().split(/\r?\n/).slice(1)
 assert.equal(csv.length,288)
 const distinct=new Set()
 for(const line of csv){
   const [board,scene,gain,clock,mode,expected]=line.split(',').map(Number)
   const trace=await passage(binary,board,scene,gain,clock,mode)
   assert.equal(trace.frames.length,961)
   const data=new Uint8Array(52*961)
   for(let i=0;i<trace.frames.length;i++){
     const f=trace.frames[i]
     assert.ok(f.sum<=3060&&(!f.folded||!f.sum))
     const pos=i*52
     data.set([f.cap,+f.folded,+f.lit,+f.unstable,f.starts,+f.railActive],pos)
     const v=new DataView(data.buffer,pos)
     v.setUint32(6,f.reflection,true)
     v.setUint32(10,f.exposure,true)
     v.setUint32(14,f.input,true)
     data.set([f.shade,f.transition,f.phase,f.seq],pos+18)
     data.set(f.pixels,pos+22)
   }
   assert.equal(crc32(data),expected,line)
   const at=trace.frames[480]
   if(mode===2){
      const covered=scene===1||scene===2
      assert.equal(trace.fold>=0,covered)
      assert.ok(trace.bright>0&&trace.bright<=4000)
      assert.ok(trace.frames.at(-1).starts===2)
      assert.equal(at.sum,covered?0:86)
      assert.equal(at.pixels.reduce((n,v,i)=>n+(i<6||i>=24?v:0),0),0)
      if(!covered)assert.ok(trace.rise-trace.blank>=400)
   }else{
      assert.equal(trace.bright,-1)
      assert.equal(trace.fold,-1)
   }
   distinct.add(line.split(',').slice(0,5).join(','))
 }
 assert.equal(distinct.size,288)
})
