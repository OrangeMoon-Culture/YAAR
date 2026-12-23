// YAAR v1 central. The same code talks to the browser bench and Web Bluetooth.
export const SERVICE = '56934110-6497-4a4c-8f17-2d452fd4db7b'
export const CONTROL = '56934111-6497-4a4c-8f17-2d452fd4db7b'
export const MODELS = ['', 'AK50', 'EF47', 'AK50D', 'EF47D', 'AK50E', 'EF47E']
export const revision = (name) => [null, 'C', 'C', 'D', 'D', 'E', 'E'][MODELS.indexOf(name)] ?? null
export const MODES = ['暂停', '信标', '雷达', '同频', '组队', '灯塔', '独行']
export const OP = Object.freeze({
  AUTH: 1,
  INFO: 2,
  CLOCK: 3,
  BIND: 4,
  CONFIG: 5,
  LOCATE: 6,
  TIMER: 7,
  CALL: 8,
  READ: 16,
  ACK: 17,
  RELEASE: 18,
  PAPER: 32,
  PUT: 33,
  SAVE: 34,
  SHOW: 35,
  PANEL: 36,
  ERASE: 37,
  PAGE_READ: 38,
  SCREEN_INFO: 39,
  UPGRADE: 48,
  SEND: 49,
  APPLY: 50,
  ABORT: 51,
  TEST: 64,
  HEALTH: 65,
  GOAL: 66,
  LAMP_CHECK: 67,
  AGENDA: 68,
  AGENDA_INFO: 69,
  NEXT: 70,
  GROUP_LIGHT: 71,
  JOURNAL: 72,
  DAYLIGHT: 73,
})
const errors = [
  '完成',
  '暂不支持该指令',
  '凭据无效',
  '请检查输入范围',
  '当前状态不允许这项操作',
  '设备仍有记录或批次已改变，请重新读取',
  '设备读写失败',
  '请先充电',
  '整包校验失败',
  '请等待当前操作完成',
  '固件型号、签名密钥或版本不匹配',
]
export class WireError extends Error {}
export class DeviceError extends Error {
  constructor(code) {
    super(errors[code] || '设备暂时无法完成请求')
    this.code = code
  }
}

export const bytes = (...xs) => Uint8Array.from(xs)
export const utf8 = (s) => new TextEncoder().encode(s)
export const hex = (data) => Array.from(data, (x) => x.toString(16).padStart(2, '0')).join('')
export function unhex(s) {
  if (typeof s !== 'string' || !/^(?:[\da-fA-F]{2})+$/.test(s)) throw new Error('十六进制内容格式错误')
  return Uint8Array.from(s.match(/../g), (p) => parseInt(p, 16))
}
export function ownerCode(value) {
  const clean = value.trim().replace(/[\s-]/g, '')
  const parts = /^(?:YAAR1:(AK50[DE]?|EF47[DE]?):)?([a-fA-F0-9]{32})$/.exec(clean)
  if (!parts || /^(?:0{32}|[fF]{32})$/.test(parts[2]))
    throw new Error('请提供随设备生成的 32 位十六进制归属码')
  return { model: parts[1], key: unhex(parts[2]) }
}
export function join(...items) {
  const out = new Uint8Array(items.reduce((n, b) => n + b.length, 0))
  let at = 0
  for (const b of items) {
    out.set(b, at)
    at += b.length
  }
  return out
}
export const u32 = (x) => bytes(x, x >>> 8, x >>> 16, x >>> 24)
export const u16 = (x) => bytes(x, x >>> 8)
export const get16 = (a, i = 0) => a[i] | (a[i + 1] << 8)
export const get32 = (a, i = 0) => (get16(a, i) | (get16(a, i + 2) << 16)) >>> 0
export const b64 = (a) => {
  let s = ''
  for (let i = 0; i < a.length; i += 8192) s += String.fromCharCode(...a.subarray(i, i + 8192))
  return btoa(s)
}
export const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0))
export function equal(a, b) {
  if (a.length !== b.length) return false
  let diff = 0
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i]
  return diff === 0
}
export function crc32(data) {
  let x = 0xffffffff
  for (const v of data) {
    x ^= v
    for (let i = 0; i < 8; i++) x = (x >>> 1) ^ (x & 1 ? 0xedb88320 : 0)
  }
  return ~x >>> 0
}
export async function sha256(data) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', data))
}
async function signingKey(raw) {
  return crypto.subtle.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
}
async function hmac(key, data) {
  return new Uint8Array(await crypto.subtle.sign('HMAC', key, data))
}
export function configBytes(c) {
  const check = (n, min, max) => Number.isInteger(n) && n >= min && n <= max
  if (
    !check(c.mode, 0, 6) ||
    !check(c.effect, 0, 2) ||
    !check(c.brightness, 1, 255) ||
    !check(c.options, 0, 255) ||
    !check(c.team, c.mode === 4 ? 1 : 0, 9999) ||
    !check(c.topics, 0, 255) ||
    !check(c.color, 0, 7) ||
    !check(c.timer, 1, 180) ||
    !check(c.anchor, c.mode === 5 ? 1 : 0, 65535)
  )
    throw new Error('检查亮度、队号、灯塔编号和计时范围')
  return join(
    bytes((c.effect << 4) | c.mode, c.brightness, c.options),
    u16(c.team),
    bytes(c.topics, c.color),
    u16(c.timer),
    u16(c.anchor)
  )
}
export const LEADS = Object.freeze([0, 3, 5, 10, 15, 20, 30, 45])
const epochOK = (n) => Number.isInteger(n) && n >= 1704067200 && n < 4102444800
export function agendaBytes(rows, dark = false, issued = null) {
  if (!Array.isArray(rows) || rows.length > 5 || typeof dark !== 'boolean') throw Error('行程最多五场')
  const out = new Uint8Array(11)
  if (!rows.length) {
    if (dark) throw Error('清除行程时无需选择振动')
    return out
  }
  if (issued !== null && !epochOK(issued)) throw Error('请先校时')
  let first,
    prev,
    high = 0
  for (const [i, row] of rows.entries()) {
    const { start, lead } = row || {}
    const code = LEADS.indexOf(lead)
    if (!epochOK(start) || start % 60 || code < 0) throw Error('请检查第 ' + (i + 1) + ' 场的时间和提前量')
    if (issued !== null && (start - lead * 60 < issued + 15 || start > issued + 172800))
      throw Error('第 ' + (i + 1) + ' 场提醒需至少留出 15 秒，开场须在今后 48 小时内')
    if (!i) {
      first = start
      out.set(u32((start / 60) | (code << 27) | (+dark << 30)))
    } else {
      if (start <= prev || start - first > 86400)
        throw Error('请将开场时间从早到晚排列，首尾不能超过 24 小时')
      const packed = ((start - first) / 60) | (code << 11)
      out[i + 3] = packed & 255
      high |= (packed >>> 8) << ((i - 1) * 6)
    }
    prev = start
  }
  out.set(u32(high).subarray(0, 3), 8)
  return out
}
export function parseAgenda(b) {
  if (b.length !== 25 || b[0] !== 1) throw new WireError('行程格式不匹配')
  const flags = b[1],
    raw = b.slice(2, 13),
    header = get32(raw),
    issued = get32(b, 13),
    dispatched = get16(b, 17),
    skipped = get16(b, 19),
    epoch = get32(b, 21),
    dark = !!(header & (1 << 30))
  if (!!(flags & 1) !== (epochOK(epoch) && !(flags & 64)) || (flags & 2 && !(flags & 1)))
    throw new WireError('时钟状态冲突')
  const rows = []
  if (issued) {
    const first = (header & 0x7ffffff) * 60
    rows.push({ start: first, lead: LEADS[(header >>> 27) & 7] })
    const high = raw[8] | (raw[9] << 8) | (raw[10] << 16)
    for (let i = 0; i < 4; i++) {
      const packed = raw[4 + i] | (((high >>> (i * 6)) & 63) << 8)
      if (packed) rows.push({ start: first + 60 * (packed & 2047), lead: LEADS[packed >>> 11] })
    }
  }
  let check
  try {
    check = agendaBytes(rows, dark, issued || null)
  } catch {
    throw new WireError('行程回读损坏')
  }
  const mask = rows.reduce((n, r, i) => n | ((r.lead ? 33 : 1) << i), 0)
  if (!equal(check, raw) || dispatched & skipped || (dispatched | skipped) & ~mask)
    throw new WireError('行程回读或进度异常')
  return {
    rows,
    dark,
    issued,
    dispatched,
    skipped,
    epoch,
    clock: !!(flags & 1),
    backup: !!(flags & 2),
    error: !!(flags & 4),
    paused: !!(flags & 8),
    motor: !!(flags & 16),
    lights: !!(flags & 32),
    conflict: !!(flags & 64),
    cleanup: !!(flags & 128),
  }
}
export function parseNext(b) {
  const [v, band, kind, row] = b
  const ms = get32(b, 4),
    flags = b[8]
  const scheduled = kind === 1 || kind === 2
  const timed = scheduled || kind === 3
  const expected = !timed ? 4 : ms <= 300000 ? 1 : ms <= 900000 ? 2 : 3
  if (
    b.length !== 9 ||
    v !== 1 ||
    band !== expected ||
    kind > 5 ||
    flags > 7 ||
    (scheduled ? row < 1 || row > 5 : row !== 0) ||
    ms > (scheduled ? 172800000 : kind === 3 ? 10800000 : 0)
  )
    throw new WireError('下一次提醒的回读不一致')
  return { band, kind, row, ms, motor: !!(flags & 1), lights: !!(flags & 2), soloLock: !!(flags & 4) }
}
export const RULES = Object.freeze(['顺序收录', '展会留位', '话题优先', '只记主动'])
export function roomFor(rule, count) {
  if (
    !Number.isInteger(rule) ||
    rule < 0 ||
    rule >= RULES.length ||
    !Number.isInteger(count) ||
    count < 0 ||
    count > 1536
  )
    throw new WireError('记录容量或收录规则异常')
  const free = 1536 - count
  return [256, 96, 32, 0].map((held, i) =>
    rule === 0 ? free : (rule >= 2 && i === 0) || (rule === 3 && i < 3) ? 0 : Math.max(0, free - held)
  )
}
export function parseJournal(b, status = null) {
  if (b.length !== 11 || b[0] >= RULES.length || b[1] > 15 || b[10] > 15) throw new WireError('收录状态异常')
  const [rule, held] = b,
    remaining = [2, 4, 6, 8].map((n) => get16(b, n)),
    flags = b[10]
  const automatic = !!(flags & 1),
    hand = !!(flags & 2),
    full = !!(flags & 4),
    ioError = !!(flags & 8)
  const count = 1536 - remaining[3]
  if (
    roomFor(rule, count).some((v, i) => remaining[i] !== v) ||
    full !== !remaining[3] ||
    (automatic && (!remaining[2] || ioError)) ||
    (hand && rule !== 3)
  )
    throw new WireError('收录余量与标志不符')
  if (status) {
    const radar = status.cfg.mode === 2,
      locked = rule === 3 && (radar || status.cfg.mode === 0)
    if (
      count !== status.count ||
      ioError !== status.storageFault ||
      hand !== locked ||
      automatic !== !!(radar && !ioError && remaining[2] && status.cfg.options & 1) ||
      (hand && !status.next?.soloLock)
    )
      throw new WireError('收录状态和挂件设置不一致，请断开重连核对')
  }
  return { rule, held, remaining, automatic, hand, full, ioError }
}
export function thresholds(s) {
  const [major, minor, patch] = String(s?.version || '0.0.0')
    .split('.')
    .map(Number)
  const adjusted = major > 1 || (major === 1 && (minor > 4 || (minor === 4 && patch >= 1)))
  const extra = adjusted && s.usb ? 150 : 0
  return { ring: 3650 + extra, glass: 3750 + extra, motor: adjusted ? 3550 + extra : 3521 }
}
export function parseStatus(b) {
  if (b.length !== 76 || b[0] !== 1 || !MODELS[b[1]] || get16(b, 8) > 1536)
    throw new WireError('状态长度或版本不符')
  const cfg = {
    mode: b[44] & 15,
    effect: b[44] >> 4,
    brightness: b[45],
    options: b[46],
    team: get16(b, 47),
    topics: b[49],
    color: b[50],
    timer: get16(b, 51),
    anchor: get16(b, 53),
  }
  configBytes(cfg)
  return {
    model: MODELS[b[1]],
    version: Array.from(b.slice(2, 5)).join('.'),
    bound: !!(b[5] & 1),
    usb: !!(b[5] & 2),
    low: !!(b[5] & 4),
    clock: !!(b[5] & 8),
    storageFault: !!(b[5] & 16),
    charging: !!(b[5] & 32),
    high: !!(b[5] & 64),
    reboot: !!(b[5] & 128),
    mv: get16(b, 6),
    count: get16(b, 8),
    generation: get32(b, 10),
    crc: get32(b, 14),
    epoch: get32(b, 18),
    salt: b.slice(28, 44),
    cfg,
    cards: b[55] & 3,
    page: (b[55] >> 2) & 1,
    panel: !!(b[55] & 8),
    ringColdLimited: !!(b[55] & 16),
    lampHeld: !!(b[55] & 32),
    usbLimit: !!(b[55] & 64),
    faults: get16(b, 56),
    timer: get32(b, 58),
    limit: get32(b, 62),
    job: b[66],
    screen: b[67],
    position: get32(b, 68),
    dropped: get32(b, 72),
  }
}
export const energyStages = ['按原设置', '平衡省电', '保留电量']
export const energyReasons = [
  '可估算',
  '需要约 10 分钟稳定放电',
  '电量计无响应，请检查硬件',
  '电量计与电压采样不符，稍后再试',
  '接入 USB 时暂停估算',
  '供电受限，暂停估算',
  '放电速度不稳定，暂缓估算',
  '采样中断或电量突变，重新收集数据',
  '电量变化太小，暂缓估算',
  '电池电压偏低，请先充电',
]
export function parseScreen(b) {
  if (b.length !== 16 || b[0] !== 1 || b[1] > 5 || b[2] > 1 || b[3] > 15)
    throw new WireError('屏幕回执版本或长度不符')
  const stage = b[1],
    page = b[2],
    target = !!(b[3] & 1),
    confirmed = !!(b[3] & 2),
    restored = !!(b[3] & 4),
    white = !!(b[3] & 8),
    revision = get32(b, 4),
    crc = get32(b, 8),
    remaining = get32(b, 12)
  if (
    remaining > 180000 ||
    (!target && (b[3] || revision || crc || ![0, 4].includes(stage))) ||
    (restored && !confirmed) ||
    (stage === 3 && (!confirmed || restored)) ||
    (stage === 0 && target && !restored) ||
    (stage === 4 && target) ||
    (white && crc !== crc32(new Uint8Array(5000).fill(255)))
  )
    throw new WireError('屏幕回执与存档状态不一致')
  return { stage, page, target, confirmed, restored, white, revision, crc, remaining }
}
export function parseHealth(b) {
  if (b.length !== 44 || b[0] !== 1 || !energyStages[b[2]] || !energyReasons[b[40]])
    throw new WireError('仪表状态版本或长度不匹配')
  const f = b[1],
    a = b[3],
    meter = !!(f & 8),
    trend = !!(f & 64),
    matched = !!(f & 16)
  const target = get32(b, 12),
    reserve = b[22],
    flow = b[41] & 7,
    usbHold = !!(b[41] & 8),
    usbCount = b[41] >> 4
  if (
    (b[41] && !(a & 32)) ||
    flow > 5 ||
    usbCount > 5 ||
    (flow && (!matched || f & 32 || b[40] !== 4 || b[23])) ||
    (usbCount === 0 ? flow !== 0 : usbCount < 5 ? flow !== 1 : flow < 2) ||
    (flow === 2 && !usbHold) ||
    get16(b, 6) > 25600 ||
    b[23] > 11 ||
    (matched && !meter) ||
    (target ? reserve < 10 || reserve > 50 : reserve !== 0) ||
    (trend &&
      (!matched ||
        b[40] !== 0 ||
        b[23] < 11 ||
        !get16(b, 16) ||
        get16(b, 16) > get16(b, 18) ||
        get16(b, 24) > get16(b, 26)))
  )
    throw new WireError('仪表数据不一致')
  return {
    meter,
    flow,
    usbCount,
    usbHold,
    matched,
    trend,
    target,
    reserve,
    stage: b[2],
    reason: b[40],
    rtc: !!(f & 1),
    backup: !!(f & 2),
    stored: !!(f & 128),
    hibernate: !!(f & 32),
    boardC: f & 4 ? (b[10] << 24) >> 24 : null,
    locked: !!(a & 1),
    demo: !!(a & 2),
    restored: !!(a & 4),
    timerRestored: !!(a & 8),
    conflict: !!(a & 16),
    usb: !!(a & 32),
    pending: !!(a & 64),
    mv: meter ? get16(b, 4) : null,
    percent: matched ? get16(b, 6) / 256 : null,
    rawRate: meter ? (((get16(b, 8) << 16) >> 16) * 208) / 1000 : null,
    age: get16(b, 20),
    count: b[23],
    lower: get16(b, 16) / 100,
    upper: get16(b, 18) / 100,
    minutes: trend && target ? [Math.floor(get16(b, 24) / 15) * 15, Math.ceil(get16(b, 26) / 15) * 15] : null,
    rtcTime: get32(b, 28),
    budget: target && matched ? get16(b, 32) / 100 : null,
    observed: b[23] === 11 ? get16(b, 34) / 100 : null,
    epoch: get32(b, 36),
    reported: b[23] === 11 ? get16(b, 42) / 100 : null,
  }
}
export async function receiptOf(batch) {
  const raw = unb64(batch.data)
  if (raw.length !== batch.count * 20 || crc32(raw) !== batch.crc) throw new Error('记录校验失败')
  return {
    unit: batch.unit,
    generation: batch.generation,
    count: batch.count,
    crc: batch.crc,
    sha256: hex(await sha256(raw)),
  }
}
export async function verifyReceipt(batch, receipt) {
  const expected = await receiptOf(batch)
  if (!receipt || !Object.keys(expected).every((k) => expected[k] === receipt[k]))
    throw new Error('保存回执不一致，设备仍保留原件')
}
export async function verifyImage(model, version, manifest, image) {
  if (
    model !== manifest.model ||
    manifest.schema !== 1 ||
    !revision(model) ||
    manifest.hardware !== revision(model) ||
    image.length < 532 ||
    image.length > 0x61000 ||
    get32(image) !== 0x96f3b83d ||
    get16(image, 8) !== 512 ||
    get16(image, 10) !== 16
  )
    throw new Error('请核对签名镜像、板型和清单')
  const at = get32(image, 12) + 512
  const v = [image[20], image[21], get16(image, 22)]
  const current = version.split('.').map(Number)
  const num = ([a, b, c]) => a * 16777216 + b * 65536 + c
  if (v.join('.') !== manifest.version || num(v) <= num(current))
    throw new Error('请使用高于当前版本的升级包')
  if (
    !equal(
      image.slice(at, at + 16),
      join(u16(0x6908), u16(16), u16(0xa0), u16(8), utf8(model.slice(0, 4) + 'REV' + revision(model)))
    ) ||
    image.length !== manifest.application_bytes ||
    hex(await sha256(image)) !== manifest.update_sha256
  )
    throw new Error('升级包内容与清单不符')
}
export function parseDaylight(b) {
  if (b.length !== 12) throw new WireError('感光状态长度异常')
  const [mode, f, cap, target] = b,
    wide = get16(b, 4),
    detail = get16(b, 6),
    age = get16(b, 8)
  const [fresh, lit, folded, saturated, fault, unstable, running] = [1, 2, 4, 8, 16, 32, 64].map(
    (bit) => !!(f & bit)
  )
  if (
    mode > 2 ||
    f > 127 ||
    (!mode && (f & ~16 || cap !== 255 || target !== 255)) ||
    (folded && (mode !== 2 || cap || target)) ||
    (fresh && (age > 1800 || !running || fault)) ||
    (!fresh && (age !== 65535 || wide || detail || lit || saturated || unstable)) ||
    (saturated && unstable) ||
    saturated !== Math.max(wide, detail) >= 65000 ||
    (mode && fault && (cap || target))
  )
    throw new WireError('感光读数和状态标志矛盾')
  const clean = fresh && !lit && !saturated && !unstable
  const nominal = wide < 100 ? detail * 0.0672 : wide * 0.5376
  return {
    mode,
    cap,
    target,
    running,
    fresh,
    folded,
    saturated,
    fault,
    unstable,
    clean,
    lit,
    errors: b[10],
    sample: b[11],
    age: fresh ? age : null,
    counts: fresh ? [wide, detail] : null,
    lux: clean && nominal < 1000 ? Math.round(nominal * 10) / 10 : null,
    strong: clean && nominal >= 1000,
  }
}
export class Session {
  static async connect(transport, raw, expectedModel) {
    if (!globalThis.crypto?.subtle) throw new Error('请在本机或 HTTPS 页面中打开')
    const key = await signingKey(raw)
    try {
      const hello = await transport.read()
      if (
        hello.length !== 20 ||
        hello[0] !== 0x79 ||
        hello[1] !== 1 ||
        !MODELS[hello[2]] ||
        hello[3] ||
        !hello.slice(4).some((x) => x !== 0) ||
        !hello.slice(4).some((x) => x !== 255)
      )
        throw new WireError('握手格式不符，请重连')
      if (expectedModel && MODELS[hello[2]] !== expectedModel) throw new Error('这份归属码属于另一种板型')
      const s = new Session(transport, key, hello)
      await s.call(OP.AUTH)
      await s.call(OP.CLOCK, u32(transport.epoch?.() || Math.floor(Date.now() / 1000)))
      await s.info()
      return s
    } catch (err) {
      transport.close()
      throw err
    }
  }
  constructor(transport, key, hello) {
    this.link = transport
    this.code = hello[2]
    this.model = MODELS[hello[2]]
    this.nonce = hello.slice(4)
    this.key = key
    this.max = (transport.small ? 20 : 244) - 9
    this.seq = 0
    this.waiting = false
    this.closed = false
    this.state = null
  }
  close() {
    this.closed = true
    this.key = null
    this.link.close()
  }
  tag(role, frame) {
    return hmac(this.key, join(bytes(89, 65, 1, this.code, role), this.nonce, u32(this.seq), frame))
  }
  async call(op, body = new Uint8Array()) {
    if (this.waiting) throw new Error('上一条指令仍在处理')
    if (this.closed) throw new WireError('连接已结束，请重新连接')
    if (body.length > this.max) throw new Error('数据块过大')
    this.waiting = true
    try {
      const message = join(bytes(op), body)
      const tag = await this.tag(1, message)
      const out = await this.link.exchange(join(message, tag.slice(0, this.seq ? 8 : 16)))
      if (out.length === 2 && out[0] === 224) throw new WireError('归属码错误或会话已失效')
      if (
        out.length < 22 ||
        out.length > 244 ||
        out[0] !== op ||
        get32(out, 2) !== this.seq ||
        !equal(out.slice(-16), (await this.tag(2, out.slice(0, -16))).slice(0, 16))
      )
        throw new WireError('应答校验失败，请重连后检查状态')
      this.seq++
      if (out[1]) throw new DeviceError(out[1])
      return out.slice(6, -16)
    } catch (err) {
      if (!(err instanceof DeviceError)) this.close()
      throw err
    } finally {
      this.waiting = false
    }
  }
  async info() {
    const status = parseStatus(await this.call(OP.INFO))
    if (status.model !== this.model) throw new WireError('板型在通信过程中改变')
    if (status.bound) {
      const seed = await hmac(this.key, join(utf8('SEED'), status.salt))
      status.unit = hex(await sha256(join(utf8('YAAR1'), seed))).slice(0, 24)
    }
    const [major, minor] = status.version.split('.').map(Number)
    if (!status.reboot && (major > 1 || (major === 1 && minor >= 1))) {
      try {
        status.health = parseHealth(await this.call(OP.HEALTH))
      } catch (err) {
        if (!(err instanceof DeviceError && [1, 9].includes(err.code))) throw err
      }
    }
    if (
      status.bound &&
      status.panel &&
      !status.job &&
      !status.reboot &&
      (major > 1 || (major === 1 && minor >= 4))
    ) {
      status.display = parseScreen(await this.call(OP.SCREEN_INFO))
      status.screen = status.display.stage
      status.page = status.display.page
    }
    if (status.bound && !status.job && !status.reboot && (major > 1 || (major === 1 && minor >= 6))) {
      status.agenda = parseAgenda(await this.call(OP.AGENDA_INFO))
      if (major > 1 || minor >= 7) status.next = parseNext(await this.call(OP.NEXT))
      if (major > 1 || minor >= 11) status.journal = parseJournal(await this.call(OP.JOURNAL), status)
      if (revision(this.model) === 'E' && (major > 1 || minor >= 12))
        status.daylight = parseDaylight(await this.call(OP.DAYLIGHT))
    }
    this.state = status
    return status
  }
  async collection(rule, radar = false) {
    if (!this.state?.journal) throw Error('请先绑定，并使用 1.11.0 或更新固件')
    if (!Number.isInteger(rule) || rule < 0 || rule >= RULES.length || typeof radar !== 'boolean')
      throw Error('需要选择有效的收录规则')
    const before = this.state.cfg.mode
    const a = parseJournal(await this.call(OP.JOURNAL, radar ? bytes(rule, 2) : bytes(rule)))
    const s = await this.info()
    if (a.rule !== rule || s.journal?.rule !== rule || s.cfg.mode !== (radar ? 2 : before))
      throw new WireError('保存后的规则或模式未能核对，请断开重连检查')
    return s
  }
  async daylight(mode) {
    if (!this.state?.daylight) throw Error('请连接已绑定的 E1 挂件')
    if (mode === undefined) return parseDaylight(await this.call(OP.DAYLIGHT))
    if (!Number.isInteger(mode) || mode < 0 || mode > 2) throw Error('感光选项无效')
    const a = parseDaylight(await this.call(OP.DAYLIGHT, bytes(mode)))
    const s = await this.info()
    if (a.mode !== mode || s.daylight?.mode !== mode)
      throw new WireError('保存后的感光模式不符，请断开重连检查')
    return s
  }
  async groupLight(team) {
    if (!Number.isInteger(team) || team < 1 || team > 9999) throw new Error('请核对小队号')
    const [major, minor] = (this.state?.version || '').split('.').map(Number)
    if (!(major > 1 || (major === 1 && minor >= 9))) throw new Error('合照联动需要 1.9.0 或更新固件')
    if (!this.state.bound || this.state.cfg.mode !== 4 || this.state.cfg.team !== team)
      throw new Error('请先切到组队模式，核对挂件的小队号')
    const reply = await this.call(OP.GROUP_LIGHT, u16(team))
    if (!equal(reply, join(u16(8000), u16(1250), u16(3000)))) throw new WireError('合照灯光回执异常')
    return { countdown: 8000, disconnect: 1250, duration: 3000 }
  }
  async setAgenda(rows, dark = false) {
    const data = agendaBytes(rows, dark)
    if (!this.state?.agenda) throw Error('请先连接已关联的挂件，离线行程需要 1.6.0 或更新固件')
    await this.call(OP.AGENDA, data)
    const s = await this.info()
    const a = s.agenda
    if (!a || a.error || a.cleanup || !equal(data, agendaBytes(a.rows, a.dark)))
      throw new WireError('行程未能完整核对，请重连检查')
    return a
  }
  async goal(target = 0, reserve = 0) {
    if (
      !Number.isInteger(target) ||
      !Number.isInteger(reserve) ||
      (target === 0
        ? reserve !== 0
        : target < 1704067200 || target >= 4102444800 || reserve < 10 || reserve > 50)
    )
      throw new Error('请填写有效的散场时间和 10–50% 的保留电量')
    await this.call(OP.GOAL, join(u32(target), bytes(reserve)))
    return this.info()
  }
  async discoverySeed() {
    if (!this.state?.bound) throw new Error('设备尚未绑定')
    return hex(await hmac(this.key, join(utf8('SEED'), this.state.salt)))
  }
  async configure(cfg) {
    if (cfg.mode === 6 && !this.state?.next) throw Error('独行需要 1.7.0 或更新固件')
    const data = configBytes(cfg)
    await this.call(OP.CONFIG, data)
    const s = await this.info()
    if (!equal(data, configBytes(s.cfg)) || (cfg.mode === 6 && !s.next?.soloLock))
      throw new WireError('设备设置未能核对，请重连检查')
    return s
  }
  async download(onProgress = () => {}) {
    const s = await this.info()
    if (!s.count) return null
    const raw = new Uint8Array(20 * s.count)
    for (let i = 0; i < s.count; i += 10) {
      const block = await this.call(OP.READ, join(u16(i), bytes(10)))
      if (block.length !== Math.min(10, s.count - i) * 20) throw new WireError('记录长度不一致，已保留原件')
      raw.set(block, 20 * i)
      onProgress(Math.min(s.count, i + 10), s.count)
    }
    if (crc32(raw) !== s.crc) throw new WireError('记录损坏，已保留原件')
    return { unit: s.unit, generation: s.generation, count: s.count, crc: s.crc, data: b64(raw) }
  }
  async ack(batch, receipt) {
    await verifyReceipt(batch, receipt)
    if (this.state.unit !== batch.unit) throw new Error('回执属于另一台设备')
    await this.call(OP.ACK, join(u32(batch.generation), u16(batch.count), u32(batch.crc)))
    return this.info()
  }
  async transfer(op, content, callback, signal) {
    for (let i = 0; i < content.length; i += this.max) {
      if (signal?.aborted) throw new Error('已取消，设备保留原件')
      const body = content.slice(i, i + this.max)
      const result = await this.call(op, body)
      if (result.length !== 4 || get32(result) !== i + body.length) throw new Error('写入位置不匹配')
      callback?.(i + body.length, content.length)
    }
  }
  async getCard(page) {
    const img = new Uint8Array(5000)
    for (let i = 0; i < 5000; i += 200) {
      const block = await this.call(OP.PAGE_READ, join(bytes(page), u16(i)))
      if (block.length !== 200) throw new Error('页面数据不完整')
      img.set(block, i)
    }
    return img
  }
  async putCard(page, img, callback, signal) {
    if (img.length !== 5000 || ![0, 1].includes(page)) throw new Error('需要 200 × 200 黑白点阵')
    await this.call(OP.PAPER, join(bytes(page), u32(crc32(img))))
    try {
      await this.transfer(OP.PUT, img, callback, signal)
      if (signal?.aborted) throw new Error('已取消，设备保留原件')
      await this.call(OP.SAVE)
    } catch (err) {
      if (!this.closed) await this.call(OP.ABORT)
      throw err
    }
    if (!equal(img, await this.getCard(page))) throw new Error('点阵回读不一致')
    return this.info()
  }
  async update(manifest, image, callback, signal) {
    await verifyImage(this.model, this.state.version, manifest, image)
    await this.call(OP.UPGRADE, join(bytes(this.code), u32(image.length), u32(crc32(image))))
    try {
      await this.transfer(OP.SEND, image, callback, signal)
      if (signal?.aborted) throw new Error('已取消，设备保留原件')
      await this.call(OP.APPLY)
    } catch (err) {
      if (!this.closed) await this.call(OP.ABORT)
      throw err
    }
  }
}
