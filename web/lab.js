import { e, button, tiny, title, hint, icon, signals, TOPICS, tabs, $, all } from './ui.js'
import { Bench } from './device.js'
import { Rhythm, paintRhythm, rhythmPanel } from './rhythm.js'
import { energyNote } from './energy.js'
import { upcoming, samples } from './agenda.js'
import { MODES, unhex, b64, unb64, energyStages } from './wire.js'

const codes = ['A', 'B', 'C', 'D']
const edges = [
  [0, 1],
  [0, 2],
  [0, 3],
  [1, 2],
  [1, 3],
  [2, 3],
]
const scenes = {
  touch: [
    '双向贴贴',
    '双方按左键',
    '双方主动确认。紫灯表示本机记下贴贴，顶端两点与下方灯带分开表示收到对方回执。双方上传才会配对。',
    [-41],
  ],
  crowd: [
    '三人相邻',
    '三人一起按',
    '三人同时愿意贴贴。强度相近就不选人，试着把 C 调远。',
    [-41, -43, -127, -42],
  ],
  team: [
    '隔人集合',
    'A 发起集合',
    '仅相邻设备可互相听见。A 到 D 需要 B 与 C 代传。断开 C 和 D，快进 46 秒观察提醒。',
    [-62, -127, -127, -61, -127, -68],
  ],
  anchor: ['遇见灯塔', '靠近北门', 'D 是编号 1008 的活动灯塔。移近 A 后，看看重复播发会记几笔。', []],
  rhythm: [
    '同频灯光',
    '错开起点',
    '四台同用呼吸灯。先错开起点，再试试分成两组、重新围拢。',
    [-65, -68, -72, -65, -64, -61],
  ],
  energy: [
    '散场保电',
    '快进 12 分钟',
    '模拟 A 带 80% 电量入场，8 小时后希望还剩 20%。用固定放电曲线验证判断逻辑。快进后接入 USB，观察省电状态解除。',
    [],
  ],
  cable: [
    '边充边用',
    '快进 5 分钟',
    'A 插在普通 USB 口，灯自动调暗。快进查看电量还在不在掉，再换电源试一次。B、C、D 保持原亮度。',
    [],
  ],
  rail: [
    '灯环掉电',
    '断灯并打点',
    'A 的灯突然熄灭。模拟电源反馈掉低，再给这一刻做标记，观察振动和记录能否继续。B、C、D 供电正常。',
    [-64, -68, -69, -65, -63, -61],
  ],
  agenda: [
    '离线行程',
    '到下一次提醒',
    '时间只在虚拟挂件内快进。没有行程时先写入五场示例。每次最多快进一小时，到提醒后暂停便于看清灯位。',
    [],
  ],
  manual: ['自由试验', '短按双键', '沿用当前设置。使用下方按键、链路强度和电压输入，自行构建场景。', []],
}
const off = -127
export class Lab {
  static async create(model, storage, peers = null, wasm = null) {
    let image
    if (storage)
      try {
        image = unb64(sessionStorage.getItem(storage) || '')
      } catch {}
    let b
    try {
      b = await Bench.create(model, image, wasm)
    } catch (err) {
      if (!image?.length) throw err
      b = await Bench.create(model, null, wasm)
    }
    return new Lab(b, storage, peers)
  }
  constructor(b, storage, peers) {
    this.b = b
    this.storage = storage
    this.peers = peers
    this.paused = false
    this.speed = 1
    this.rssi = edges.map(() => off)
    this.scene = 'manual'
    this.rev = -1
    this.last = performance.now()
    this.logs = []
    this.prev = []
    this.usb = false
    this.thermal = true
    this.assign()
  }
  assign() {
    this.peers?.forEach((p, i) => {
      if (p) this.b.peer(i + 1, unhex(p.eid), p.model)
    })
  }
  persist() {
    const rev = this.b.x.revision()
    if (this.storage && rev !== this.rev)
      try {
        sessionStorage.setItem(this.storage, b64(this.b.nv))
        this.rev = rev
      } catch {
        this.storage = null
      }
  }
  log(s) {
    this.logs.unshift([Math.floor(this.b.now / 100) / 10, s])
    this.logs.length = Math.min(this.logs.length, 24)
  }
  setLink(k, db) {
    const [i, j] = edges[k]
    this.rssi[k] = db < -100 ? off : db
    this.b.link(i, j, this.rssi[k])
  }
  setup(scene) {
    if (this.b.state().connected) throw new Error('请先断开虚拟挂件')
    if (scene === 'rhythm' && this.b.state().window) throw Error('A 还在等待配置，请先长按双键退出配置窗口。')
    this.rhythm = null
    if (this.scene === 'energy' && scene !== 'energy') {
      this.b.plan()
      this.b.inject(74, -15)
    }
    if (this.scene === 'cable') {
      this.b.power(0, 3800)
      this.b.source(false)
      this.b.inject(74, -15)
      this.thermal = true
      this.usb = false
    }
    if (this.scene === 'rail') this.b.rail()
    this.scene = scene
    const cfg = scenes[scene]
    this.rssi.forEach((_, k) => this.setLink(k, cfg[3][k] ?? off))
    this.log('切换到' + cfg[0])
    if (scene === 'manual' || scene === 'agenda') return
    for (let i = 0; i < 4; i++) {
      this.b.power(i, 3800, false)
      this.usb = false
      const color = [1, 3, 2, 6][i]
      this.b.configure(
        i,
        scene === 'team'
          ? { mode: 4, team: 2048, options: 154, color }
          : scene === 'cable'
            ? { mode: 3, effect: 2, color: 1, brightness: 255 }
            : scene === 'rhythm' || scene === 'rail'
              ? { mode: 3, effect: scene === 'rail' ? 2 : 1, color }
              : scene === 'anchor' && i === 3
                ? { mode: 5, anchor: 1008, color }
                : { mode: 2, color, topics: !i ? 16 : i === 1 ? 1 : 0 }
      )
    }
    if (scene === 'rhythm') this.rhythm = new Rhythm(this)
    if (scene === 'cable') this.changeSource(0, 75)
    if (scene === 'energy') {
      this.b.inject(80, -60)
      this.b.plan(8 * 3600, 20)
      this.log('模拟耗电 12.48 个百分点/小时，开始保电观察')
    }
    this.advance(50)
  }
  async nextReminder() {
    const b = this.b
    if (b.state().connected) throw Error('请先断开虚拟连接')
    let a = b.agenda()
    if (!a.rows.length) {
      const s = await b.connect(true)
      try {
        a = await s.setAgenda(samples(s.state.agenda.epoch))
        this.log('A · 已写入五场示例')
      } finally {
        s.close()
      }
      this.persist()
    }
    if (a.error || !a.clock) throw Error('请检查虚拟时钟与闪存')
    if (a.paused) throw Error('请先按 A 的长双键恢复运行')
    const next = upcoming(a)[0]
    if (!next) throw Error('所有提醒已经处理，连接后可查看进度并更换行程')
    this.paused = true
    const ms = Math.max(0, (next.at - a.epoch) * 1000)
    this.advance(Math.min(ms, 3600000))
    if (ms <= 3600000) {
      // A previous cue, timer, or simultaneous departure may still own the output.
      const same = () => {
        const v = b.state()
        return v.cue === next.index + 1 && v.departure === next.lead
      }
      for (let i = 0; i < 180 && !same(); i++) {
        const result = b.agenda()
        const bit = 1 << (next.index + (next.lead ? 5 : 0))
        if ((result.dispatched | result.skipped) & bit) break
        this.advance(250)
      }
      if (same()) this.advance(850)
      else this.log('A · 未发起提醒，检查电量与忙碌状态')
    } else this.log('A · 快进 1 小时，尚未到点')
  }
  changeSource(which, percent = this.b.health().percent ?? 75) {
    if (this.b.state().connected) throw new Error('请先断开虚拟挂件')
    if (![0, 1, 2].includes(which)) throw new Error('请检查模拟电源')
    this.b.power(0, 3800)
    this.b.source(which > 0)
    this.b.inject(percent, [-15, 60, -30][which])
    this.usb = this.thermal = true
    this.b.power(0, 3800, true)
    this.log('A · ' + ['接入普通口', '换到高电流口', '接入供电不足的高电流口'][which])
    this.advance(1100)
  }
  act() {
    if (this.b.state().connected) throw new Error('请先断开虚拟挂件')
    if (this.scene === 'energy') this.advance(720000)
    if (this.scene === 'cable') this.advance(300000)
    if (this.scene === 'rail') {
      this.fault(1)
      this.b.press(0, 4)
    }
    if (this.scene === 'team') this.b.press(0, 0)
    if (this.scene === 'anchor') this.setLink(2, -58)
    if (this.scene === 'crowd' || this.scene === 'touch')
      for (let i = 0; i < (this.scene === 'touch' ? 2 : 3); i++) this.b.press(i, 0)
    if (this.scene === 'manual') this.b.press(0, 4)
    if (this.scene === 'rhythm') {
      this.setup('rhythm')
      this.log('四台重新起拍')
      return
    }
    this.log(scenes[this.scene][1])
    this.advance(50)
  }
  arrange(key) {
    if (!this.rhythm || this.scene !== 'rhythm') throw Error('请先打开同频灯光')
    this.rhythm.arrange(this, key, edges)
  }
  fault(code) {
    this.b.rail(code)
    this.log(
      'A · ' + ['解除故障，等待下一次启动', '模拟电压下跌', '模拟反馈卡高', '模拟灯控芯片不应答'][code]
    )
    this.advance(10)
  }
  step() {
    const t = performance.now(),
      ms = Math.floor((t - this.last) * this.speed)
    this.last = t
    if (!this.paused) this.advance(Math.min(500, ms))
  }
  advance(ms) {
    // Keep the event log usable even when advancing through a reminder or a short signal.
    do {
      const amount = Math.max(0, Math.min(this.rhythm ? 50 : 250, ms))
      this.b.advance(amount)
      this.rhythm?.sample(this)
      ms -= amount
      for (let i = 0; i < 4; i++) {
        const was = this.prev[i],
          v = this.b.state(i)
        const note = (text) => this.log(codes[i] + ' · ' + text)
        if (was) {
          if (v.count > was.count) note('累计记录 ' + v.count + ' 条')
          if (v.confirmed && !was.confirmed) note('本机记下贴贴')
          if (v.echoed && !was.echoed) note('收到对方回执')
          if (v.guard === 2 && was.guard !== 2) note('同队信号中断')
          if (v.signal && was.signal !== v.signal) note(signals[v.signal])
          if (v.motor && !was.motor) note('振动脉冲')
          if (v.peek && v.peek !== was.peek) note(peekText(v))
          if (v.cue && (v.cue !== was.cue || v.departure !== was.departure)) note(reminderText(v))
          if (v.conserve !== was.conserve) note(energyStages[v.conserve])
          if (v.usbLimit !== was.usbLimit) note(v.usbLimit ? '灯光限亮' : '解除供电限亮')
          if (v.lampReason !== was.lampReason) note(railLabel(v))
          if (v.low !== was.low) note(v.low ? '低电量' : '电压恢复')
          if (v.mode !== was.mode) note(MODES[v.mode] + '模式')
        }
        this.prev[i] = v
      }
    } while (ms > 0)
    this.persist()
  }
}

const keys = ['左键', '右键', '长左', '长右', '双键', '长双键', '双左', '双右']
const powerLabels = ['断开', '广播', '省电', '标准', '增强', '组队', '同频', '配置', '静止', '快速入拍']
function railLabel(v) {
  return [
    '灯环恢复',
    '等待电源稳定，电池 3.65 V，接线 3.80 V',
    '灯环电源未就绪',
    '灯控通信失败',
    '等待重试',
    '灯环已暂停',
  ][v.lampReason]
}
// Inverse of the Q12 colour transform in optics.h. This is an intent preview,
// not a measurement of the LEDs, light pipes, viewer or display.
export function previewChannels(model, pwm) {
  const [r, g, b] = pwm
  if (!/[DE]$/.test(model)) return [r, g, b]
  return [
    1.826925 * r - 3.718589 * g + 0.001033 * b,
    -0.124075 * r + 5.250017 * g - 0.336264 * b,
    -0.022023 * r + 0.262897 * g + 7.43259 * b,
  ].map((x) => Math.min(255, Math.max(0, Math.round(x))))
}
function nodeCard(l, i) {
  const model = l.b.models[i]
  const name = i ? l.peers?.[i - 1]?.name || '同伴 ' + codes[i] : '主挂件'
  const dots = Array.from(
    { length: 10 },
    (_, j) =>
      `<i data-pixel="${j}" style="grid-column:${j < 5 ? 3 : 1};grid-row:${j < 5 ? j + 1 : 10 - j}"></i>`
  ).join('')
  return `<div class="sim-node" data-node="${i}">
    <div class="row"><b>${codes[i]} &nbsp; ${e(name)}</b><small data-role="mode"></small></div>
    <div class="sim-instrument"><div class="sim-plate ${model.startsWith('EF47') ? 'long' : ''}">${dots}
      <div class="sim-glyph"><span>${codes[i]}</span><small>${model}</small><i data-role="lamp"></i></div>
    </div></div>
    <b class="readout" data-role="message"></b>
    <small class="mono" data-role="stats"></small>
    <div class="sim-keys">
      ${keys.map((k, code) => button('sim-key', k, null, 'small', `data-i="${i}" data-code="${code}"`)).join('')}
    </div>
  </div>`
}
export function lab(d) {
  const l = d.lab
  const connected = l.b.state().connected
  const scenario = Object.fromEntries(Object.entries(scenes).map(([k, v]) => [k, v[0]]))
  const scene = scenes[l.scene]
  const tuning = l.rhythm && !connected
  const choices = `<div class="scenario">${tabs(scenario, l.scene, 'sim-scene')}
        <div class="row"><p>${e(scene[2])}</p>${button('sim-act', scene[1], 'play', 'orange')}</div></div>`
  return `<div class="stack">
    <section class="panel bench">
      <div class="row">
        <h2><span class="live"></span>模拟挂件</h2>
        <div class="actions">
          <span id="timer-read" class="mono">0.0 s</span>
          ${button('sim-pause', l.paused ? '运行' : '暂停', l.paused ? 'play' : 'stop', 'small')}
          ${tuning ? button('sim-advance', '+ 0.5 秒', null, 'small', 'data-ms="500"') : ''}
          ${button('sim-advance', '+ 7 秒', null, 'small', 'data-ms="7000"')}
          ${button('sim-advance', '+ 46 秒', null, 'small', 'data-ms="46000"')}
        </div>
      </div>
      ${button('sun-demo','逐光 · 模拟从展台到暗厅','light','wide')}
      ${button('tide-demo','落潮 · 十灯回光对照','light','wide')}
      ${tuning ? choices + rhythmPanel(l) : ''}
      <div class="sim-nodes">${codes.map((_, i) => nodeCard(l, i)).join('')}</div>
      ${
        connected
          ? `<div class="row"><p>主挂件正在配置，断开后恢复收发。</p>${button('disconnect', '断开虚拟连接', 'bluetooth', 'orange')}</div>`
          : tuning
            ? ''
            : choices
      }
    </section>
    ${
      l.scene === 'agenda' && !connected
        ? `<section class="panel stack" id="agenda-lab">
       <div class="row"><h2>行程提醒 · A</h2><b id="agenda-phase" role="status"></b></div>
       <p id="agenda-read"></p>
       <small>左上与右上是第 1 场，向下数到第 5 场。慢呼吸配一振为出发，常亮配两振为开场。只振动时不亮行程灯。</small>
      </section>`
        : ''
    }
    ${
      l.scene === 'cable' && !connected
        ? `<section class="panel stack" id="cable-lab">
          <div class="row"><h2>电量趋势 · A</h2><b id="cable-source"></b></div>
          <p id="cable-state" role="status"></p>
          <div class="actions">${['换回普通口', '换到高电流口', '模拟高电流口仍掉电'].map((label, i) => button('sim-source', label, '', 'small', `data-source="${i}"`)).join('')}</div>
          <small>每次切换会先拔线。这里用预设曲线模拟电量计读数，灯光变化由固件控制。实物表现需要测量。</small>
        </section>`
        : ''
    }
    ${
      l.scene === 'rail' && !connected
        ? `<section class="panel stack" id="rail-lab">
          <div class="row"><h2>灯环保护 · A</h2><b id="rail-state" role="status"></b></div>
          <p id="rail-stats" class="mono"></p>
          <div class="actions">${['解除故障', '反馈卡高', '灯控无应答'].map((title, i) => button('sim-rail', title, '', 'small', `data-fault="${[0, 2, 3][i]}"`)).join('')}</div>
          <p>每次失败至少等 3 秒。快进 7 秒可模拟三次失败，触发自动暂停。先解除故障，再连接主挂件，在设备诊断中点“试亮一次”。故障记录保留到重启。</p>
        </section>`
        : ''
    }
    ${
      l.scene === 'energy'
        ? `<section class="panel stack" id="energy-lab">
     <div class="row"><h2>散场预算 · A</h2><b id="energy-mode"></b></div>
     <p id="energy-state"></p><p id="energy-rates"></p>
     </section>`
        : ''
    }
    <div class="columns">
     <div class="panel stack">
       ${title('链路强度', '从 −100 到 −25 dBm，滑至最左断开。对两个方向同时生效。')}
       <div class="link-grid">${edges
         .map(
           ([a, b], i) => `<label class="range"><span>${codes[a]} ↔ ${codes[b]}</span>
       <input type="range" min="-101" max="-25" data-edge="${i}" value="${Math.max(-101, l.rssi[i])}">
       <output>${l.rssi[i] === off ? '断开' : l.rssi[i]}</output></label>`
         )
         .join('')}</div>
       <div class="divider"></div>
       ${title('主挂件电源', '接入 USB 后模拟温控断开，观察大负载暂停。采样恢复后自动复查。')}
       <label class="range"><span>电压</span><input type="range" min="3070" max="4250" step="10" value="${l.b.state().mv}" id="sim-volts"><output>${l.b.state().mv} mV</output></label>
       <div class="actions">
        ${button('sim-power', l.usb ? '拔下 USB' : '接入 USB', 'battery', 'small')}
        ${l.usb ? button('sim-interlock', l.thermal ? '模拟温控断开' : '模拟温控恢复', 'battery', 'small') : ''}
        ${button('sim-reboot', '固件重启', 'sync', 'small')}
        ${button('sim-reset', '重置试验台', 'bin', 'small danger')}
       </div>
     </div>
     <section class="panel">
      ${title('事件记录', '保留最近 24 项')}
      <div class="log" id="lab-log" role="region" aria-label="试验台事件记录" tabindex="0"></div>
      ${d.version?.demo && !connected ? button('sim-connect', '连接主挂件并查看记录', 'bluetooth', 'wide') : ''}
     </section>
    </div>
    ${hint('只在模拟环境运行。切换场景会改变模拟设置，并保留主挂件已记下的相遇。同一临时身份的贴贴仅记一次，重新演练可重置试验台。真实挂件不受影响。', 'lab')}
  </div>`
}
function reminderText(v) {
  return '第 ' + v.cue + ' 场 · ' + (v.departure ? '出发' : '开场') + (v.dark ? ' · 仅振动' : '')
}
function peekText(v) {
  if (v.peek === 4) return '暂无可用时间 · 两次分开'
  return (
    (v.peekRow ? '第 ' + v.peekRow + ' 场' + (v.peekLead ? '出发' : '开场') : '倒计时') +
    ' · ' +
    ['', '≤ 5 分钟', '5 至 15 分钟', '> 15 分钟'][v.peek]
  )
}
function status(v) {
  if (v.restricted) return '供电受限 · 大负载暂停'
  if (v.asleep) return '低压休眠'
  if (v.connected) return '配置中'
  if (v.window) return '等待连接'
  if (v.fault === 2) return '存储故障'
  if (v.fault && !v.confirmed) return '记录已满'
  if (v.low) return '低电模式'
  if (v.lampReason) return railLabel(v)
  if (v.handLock && v.mode === 2) {
    const seconds = (v.encounterLeft / 1000).toFixed(1) + ' 秒'
    if (v.confirmed) return (v.echoed ? '双点回执 · ' : '已记录 · ') + seconds
    if (v.armed) return (v.target ? '靠近中 · ' : '邀请中 · ') + seconds
    if (!v.cue && !v.timer) return '按需见面 · 左键邀请'
  }
  if (v.confirmed) return v.echoed ? '贴贴 · 收到对方回执' : '贴贴 · 本机已记录'
  if (v.target) return '双方靠近中'
  if (v.armed) return '等待对方'
  if (v.signal) return '信号 · ' + signals[v.signal]
  if (v.guard === 2) return '同队信号中断'
  if (v.cue) return reminderText(v)
  if (v.peek) return peekText(v)
  if (v.mode === 6) return '独行 · 左键查提醒'
  if (v.trend) return '同队强度 ' + v.trend + ' / 4'
  if (v.topic) return TOPICS.filter((_, i) => v.topic & (1 << i)).join(' · ')
  if (v.conserve) return energyStages[v.conserve] + ' · ' + powerLabels[v.profile]
  if (v.timer) return '计时剩余 ' + v.pc + '%'
  if (v.mode === 3) return '相位 ' + v.phase + ' ms'
  return powerLabels[v.profile]
}
function setText(el, value) {
  if (el.textContent !== value) el.textContent = value
}
export function paintLab(l) {
  const el = $('#timer-read')
  if (!el) return
  setText(el, (l.b.now / 1000).toFixed(1) + ' s')
  paintRhythm(l)
  if ($('#agenda-lab')) {
    const v = l.b.state(),
      a = l.b.agenda(),
      next = upcoming(a)[0]
    setText(
      $('#agenda-phase'),
      v.cue
        ? reminderText(v)
        : a.paused
          ? '挂件暂停'
          : next
            ? '等候下一次提醒'
            : a.rows.length
              ? '全部已处理'
              : '尚无行程'
    )
    setText(
      $('#agenda-read'),
      a.rows.length
        ? a.rows.length +
            ' 场 · ' +
            (next
              ? '距第 ' +
                (next.index + 1) +
                ' 场' +
                (next.lead ? '出发' : '开场') +
                '约 ' +
                Math.max(0, next.at - a.epoch) +
                ' 秒'
              : '连接后可查看进度或更换行程')
        : '点击“到下一次提醒”写入示例并快进。'
    )
  }
  if ($('#cable-lab')) {
    const h = l.b.health(),
      v = l.b.state()
    setText(
      $('#cable-source'),
      !h.usb
        ? '已拔线'
        : v.restricted
          ? '供电受限'
          : (v.high ? '高电流口' : '普通口') + (v.usbLimit ? ' · 限亮' : ' · 原亮度')
    )
    setText(
      $('#cable-state'),
      (h.percent === null ? '—' : h.percent.toFixed(1) + '%') +
        ' · ' +
        (h.usb ? energyNote(h) : '已使用电池，切换电源可重新观察')
    )
  }
  if ($('#rail-lab')) {
    const v = l.b.state()
    setText($('#rail-state'), v.lampReason ? railLabel(v) : v.railActive ? '已上电' : '已关闭')
    setText($('#rail-stats'), '启动 ' + v.starts + ' 次 · 写入 ' + v.frames + ' 帧 · 记录 ' + v.count + ' 条')
  }
  if ($('#energy-lab')) {
    const h = l.b.health()
    setText($('#energy-mode'), energyStages[h.stage])
    setText(
      $('#energy-state'),
      (h.percent === null ? '—' : h.percent.toFixed(1) + '%') +
        ' · ' +
        energyNote(h) +
        ' · ' +
        h.count +
        ' / 11 个样本'
    )
    setText(
      $('#energy-rates'),
      h.budget !== null
        ? '每小时预算 ' +
            h.budget.toFixed(1) +
            ' 个百分点' +
            (h.trend ? '，估计消耗 ' + h.lower.toFixed(1) + ' 至 ' + h.upper.toFixed(1) + ' 个百分点' : '')
        : '等待有效读数'
    )
  }
  all('[data-node]').forEach((node) => {
    const i = +node.dataset.node
    const v = l.b.state(i)
    setText($('[data-role="mode"]', node), MODES[v.mode])
    setText($('[data-role="message"]', node), status(v))
    setText($('[data-role="stats"]', node), v.count + ' 条 · ' + v.mv + ' mV' + (v.motor ? ' · 振动' : ''))
    $('[data-role="lamp"]', node).style.backgroundColor = ['#314750', '#519af5', '#53dba5', '#f4be6a'][
      v.indicator
    ]
    all('[data-pixel]', node).forEach((led, j) => {
      const values = previewChannels(l.b.models[i], v.pixels.subarray(3 * j, 3 * j + 3))
      const lit = values.some(Boolean)
      const color = lit
        ? 'rgb(' + values.map((x) => Math.round(Math.sqrt(x / 255) * 255)).join(',') + ')'
        : '#35464a'
      if (led.dataset.color !== color) {
        led.dataset.color = color
        led.style.backgroundColor = color
        led.style.boxShadow = lit ? '0 0 13px 2px ' + color : 'none'
      }
    })
  })
  const list = $('#lab-log')
  if (list.dataset.head !== JSON.stringify(l.logs[0]) || !list.childNodes.length) {
    list.dataset.head = JSON.stringify(l.logs[0])
    list.innerHTML =
      l.logs.map(([t, text]) => `<div><span>${t.toFixed(1)} s</span>${e(text)}</div>`).join('') ||
      '<p>选择场景或按下虚拟按键。</p>'
  }
}
