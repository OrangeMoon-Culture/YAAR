import {
  SERVICE,
  CONTROL,
  Session,
  WireError,
  MODELS,
  configBytes,
  get16,
  parseHealth,
  parseDaylight,
  parseAgenda,
} from './wire.js'

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
function deadline(p, ms = 45000) {
  let timer
  return Promise.race([
    p,
    new Promise((_, reject) => {
      timer = setTimeout(() => reject(new WireError('蓝牙通信超时，请靠近并重新连接')), ms)
    }),
  ]).finally(() => clearTimeout(timer))
}
function readBytes(view) {
  return new Uint8Array(view.buffer, view.byteOffset, view.byteLength).slice()
}

// Must be entered from an explicit user gesture. Single-characteristic request / reply.
export async function chooseBadge(owner, small, onDisconnect, bluetooth = navigator.bluetooth) {
  if (!globalThis.isSecureContext || !bluetooth || !globalThis.crypto?.subtle)
    throw new Error('请在支持 Web Bluetooth 的浏览器中用本机地址或 HTTPS 打开。也可以用电脑端命令行连接。')
  const device = await bluetooth.requestDevice({ filters: [{ services: [SERVICE] }] })
  let closed = false
  const drop = () => {
    if (closed) return
    closed = true
    device.removeEventListener('gattserverdisconnected', drop)
    onDisconnect?.()
  }
  function disconnect() {
    if (closed) return
    closed = true
    device.removeEventListener('gattserverdisconnected', drop)
    device.gatt?.disconnect()
  }
  device.addEventListener('gattserverdisconnected', drop)
  try {
    if (!device.gatt) throw new WireError('当前平台无法使用蓝牙 GATT')
    const server = await deadline(
      device.gatt.connect().then((g) => {
        if (closed) {
          device.gatt.disconnect()
          throw new WireError('连接已取消')
        }
        return g
      })
    )
    const service = await deadline(server.getPrimaryService(SERVICE))
    const ch = await deadline(service.getCharacteristic(CONTROL))
    if (!ch.writeValueWithResponse || !ch.readValue) throw new Error('系统不支持有应答写入或读取')
    const transport = {
      small,
      async read() {
        const start = performance.now()
        while (!closed) {
          const result = readBytes(await deadline(ch.readValue()))
          if (result.length !== 1 || result[0] !== 0) return result
          if (performance.now() - start > 30000) throw new WireError('设备长时间忙，请重连后检查状态')
          await delay(35)
        }
        throw new WireError('蓝牙已断开')
      },
      async exchange(message) {
        if (closed) throw new WireError('连接已结束')
        await deadline(ch.writeValueWithResponse(message))
        return this.read()
      },
      close: disconnect,
    }
    return await Session.connect(transport, owner.key, owner.model)
  } catch (err) {
    disconnect()
    throw err
  }
}

export const DEFAULT_CFG = Object.freeze({
  mode: 2,
  effect: 0,
  brightness: 142,
  options: 18,
  team: 0,
  topics: 0,
  color: 1,
  timer: 25,
  anchor: 0,
})

export class Bench {
  static async create(model = 'AK50', snapshot, source) {
    const wasm = source || (await (await fetch('/bench.wasm')).arrayBuffer())
    const { instance } = await WebAssembly.instantiate(wasm, {})
    return new Bench(instance.exports, model, snapshot)
  }
  constructor(exports, model, snapshot) {
    this.x = exports
    this.model = model
    this.io = this.view(exports.buffer(), 512)
    this.nv = this.view(exports.nv(), exports.nv_size())
    if (snapshot?.length === this.nv.length) this.nv.set(snapshot)
    this.boot(snapshot?.length === this.nv.length)
  }
  view(addr, len) {
    return new Uint8Array(this.x.memory.buffer, addr, len)
  }
  boot(resume = true, epoch = null) {
    if (epoch == null) epoch = resume && this.seq ? this.health().epoch : Math.floor(Date.now() / 1000)
    this.now = 0
    this.seq = (this.seq || 0) + 1
    const gen = (crypto.getRandomValues(new Uint32Array(1))[0] % 1000000000) + 4096
    if (this.x.boot(MODELS.indexOf(this.model), resume ? 1 : 0, epoch, gen))
      throw new Error('虚拟设备启动失败，请重置试验台')
    this.models = [this.model, 'EF47', 'AK50', 'EF47']
    this.configure(1, { mode: 2, color: 3 })
    this.configure(2, { mode: 2, color: 2 })
    this.configure(3, { mode: 5, color: 6, anchor: 1008 })
  }
  advance(ms) {
    const until = this.now + Math.min(Math.max(0, Math.floor(ms)), 300000)
    while (this.now < until) {
      this.now = Math.min(this.now + 50, until)
      this.x.tick(this.now)
    }
  }
  link(i, j, db, both = true) {
    this.x.link(i, j, db)
    if (both) this.x.link(j, i, db)
  }
  power(i, mv, usb = false, thermal = true) {
    this.x.power(i, mv, usb ? (thermal ? 1 : 2) : 0)
  }
  source(high = false) {
    if (!this.x.source(+high)) throw new Error('请先断开模拟挂件并拔下 USB')
  }
  rail(fault = 0, i = 0) {
    if (!this.x.rail(i, fault)) throw new Error('请先断开模拟挂件，并检查故障类型')
  }
  pouch(profile, mlx, gain = 100, pct = 100, floor = 0) {
    const args = [profile, mlx, gain, pct, floor]
    if (!args.every((v) => Number.isInteger(v) && v >= 0 && v <= 150000000) || !this.x.pouch(...args))
      throw Error('请检查试装版本、回光强度和采样时间，或重新打开试光台')
  }
  lightbox() {
    const p = this.x.view_pouch()
    if (!p) return null
    const buf = new DataView(this.x.memory.buffer, p, 16)
    return {
      reflection: buf.getUint32(0, true),
      exposure: buf.getUint32(4, true),
      input: buf.getUint32(8, true),
      shade: buf.getUint8(12),
      transition: buf.getUint8(13),
      phase: buf.getUint8(14),
      seq: buf.getUint8(15),
    }
  }
  ambient(lux, fault = 0, leak = 0) {
    if (
      !Number.isFinite(lux) ||
      lux < 0 ||
      lux > 150000 ||
      !Number.isInteger(fault) ||
      fault < 0 ||
      fault > 6 ||
      !Number.isFinite(leak) ||
      leak < 0 ||
      leak > 10000 ||
      !this.x.ambient(Math.round(lux * 1000), fault, Math.round(leak * 1000))
    )
      throw Error('请检查 E1 模拟光照参数')
  }
  daylight() {
    const p = this.x.sun()
    return p ? parseDaylight(this.view(p, 12)) : null
  }
  inject(percent, rate, fault = 0) {
    if (!this.x.inject(Math.round(percent * 256), rate, fault)) throw new Error('电量计模拟参数超出范围')
  }
  plan(seconds = 0, reserve = 0) {
    if (!this.x.plan(seconds, reserve)) throw new Error('请先断开虚拟连接，再检查散场目标')
  }
  agenda() {
    return parseAgenda(this.view(this.x.agenda_info(), 25))
  }
  health() {
    return parseHealth(this.view(this.x.health(), 44))
  }
  configure(i, overrides) {
    this.io.set(configBytes({ ...DEFAULT_CFG, ...overrides }))
    if (!this.x.configure(i)) throw new Error('请先断开配置连接，再更改试验条件')
  }
  peer(i, identity, model = this.models[i]) {
    if (!Number.isInteger(i) || i < 1 || i > 3 || identity.length !== 6)
      throw new Error('需要六字节的同伴标识')
    this.io.set(identity)
    if (!this.x.identity(i, MODELS.indexOf(model))) throw new Error('无效的同伴型号')
    this.models[i] = model
  }
  visitors(i, rule, count, every) {
    if (
      ![i, rule, count, every].every(Number.isInteger) ||
      i < 1 ||
      i > 3 ||
      rule < 0 ||
      rule > 3 ||
      count < 0 ||
      count > 6000 ||
      every < 0 ||
      every > 6000 ||
      !this.x.visitors(i, rule, count, every)
    )
      throw Error('只能向空白的虚拟同伴注入合成路过记录')
    return this.tally(i)
  }
  tally(i) {
    if (!Number.isInteger(i) || i < 1 || i > 3) throw Error('请选择虚拟同伴')
    const raw = this.view(this.x.tally(i), 14)
    return {
      topics: get16(raw),
      walk: get16(raw, 2),
      touch: get16(raw, 4),
      team: get16(raw, 6),
      anchor: get16(raw, 8),
      marks: get16(raw, 10),
      timer: get16(raw, 12),
    }
  }
  stagger(i, offset) {
    if (
      !Number.isInteger(i) ||
      i < 0 ||
      i > 3 ||
      !Number.isInteger(offset) ||
      offset < 0 ||
      offset >= 2000 ||
      !this.x.stagger(i, offset)
    )
      throw Error('请先让挂件退出配置，并打开动态同频灯光')
  }
  press(i, code) {
    this.x.press(i, code)
  }
  state(i = 0) {
    const v = this.view(this.x.state(i), 102)
    return {
      pixels: v.slice(0, 30),
      indicator: v[30],
      motor: v[31],
      trend: v[32],
      pc: v[33],
      topic: v[34],
      signal: v[35],
      fault: v[36],
      mode: v[37],
      effect: v[38],
      profile: v[39],
      count: get16(v, 40),
      mv: get16(v, 42),
      page: v[44],
      armed: v[45],
      confirmed: v[46],
      target: v[47],
      connected: v[48],
      window: v[49],
      low: v[50],
      asleep: v[51],
      phase: get16(v, 52),
      team: get16(v, 54),
      guard: v[56],
      brightness: v[57],
      color: v[58],
      options: v[59],
      topics: v[60],
      bound: v[61],
      timer: v[62],
      restricted: v[63],
      conserve: v[64],
      lampReason: v[65],
      railActive: !!v[66],
      railFault: v[67],
      starts: get16(v, 68),
      frames: get16(v, 70),
      high: !!v[72],
      usbLimit: !!v[73],
      cue: v[74],
      departure: !!v[75],
      dark: !!v[76],
      peek: v[77],
      peekRow: v[78],
      peekLead: !!v[79],
      peekDark: !!v[80],
      soloLock: !!v[81],
      echoed: !!v[82],
      debt: get16(v, 83) - 1000,
      hops: v[85],
      referenceAge: get16(v, 86),
      reference: get16(v, 88) * 8 + v[90],
      rank: get16(v, 91) * 8 + v[93],
      crest: get16(v, 94),
      met: !!v[96],
      rule: v[97],
      held: v[98],
      handLock: !!v[99],
      encounterLeft: get16(v, 100),
    }
  }
  transport(small = false) {
    if (this.state().connected) throw new Error('虚拟设备已连接')
    const seq = ++this.seq
    const prior = this.state()
    if (!prior.window) this.press(0, prior.soloLock || prior.handLock ? 3 : 1)
    const check = () => {
      if (this.seq !== seq) throw new WireError('试验台已重启或断开')
    }
    return {
      small,
      epoch: () => this.health().epoch,
      read: async () => {
        check()
        this.io.set(crypto.getRandomValues(new Uint8Array(16)))
        const ptr = this.x.open_session()
        if (!ptr) throw new WireError('虚拟设备无法唤醒，请先接入模拟电源')
        return this.view(ptr, 20).slice()
      },
      exchange: async (request) => {
        check()
        this.io.set(request)
        const n = this.x.exchange(request.length)
        return this.io.slice(0, n)
      },
      close: () => {
        if (seq === this.seq) {
          this.seq++
          this.x.close_session()
        }
      },
    }
  }
  connect(small = false) {
    const key = Uint8Array.from({ length: 16 }, (_, i) => i + 1)
    return Session.connect(this.transport(small), key, this.model)
  }
}
