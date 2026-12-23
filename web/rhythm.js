import { $, all, button, e } from './ui.js'

const order = [0, 1, 2, 3]
const mark = 'ABCD'
const ink = ['#50dfd4', '#c2abff', '#ff925d', '#ffe781']
const modes = { circle: '围成一圈', row: '排成一列', split: '分成两组', leave: '领拍者离开' }
const span = 8000
const read = (l) => order.map((i) => l.b.state(i))
const active = (s) => s.mode === 3 && s.effect !== 2 && !s.connected && !s.window && !s.asleep && s.bound

// Remove the one empty arc. 1997 ms and 4 ms are only seven ms apart.
export function spread(values) {
  if (!values.length) return null
  const p = [...values].sort((a, b) => a - b)
  let gap = p[0] + 2000 - p.at(-1)
  for (let i = 1; i < p.length; i++) gap = Math.max(gap, p[i] - p[i - 1])
  return 2000 - gap
}
function ensure(states) {
  if (states.some((s) => !active(s) || s.effect !== states[0].effect))
    throw Error('四台都需要同一种动态灯效。退出配置后再点“错开起点”。')
}
export class Rhythm {
  constructor(l) {
    this.history = []
    this.link = 'circle'
    this.away = -1
    this.reason = '四台相隔半秒起步，等一等，看光点能否排成一条线。'
    ensure(read(l))
    order.forEach((i) => l.b.stagger(i, i * 500))
    this.sample(l)
  }
  manual() {
    this.link = ''
    this.away = -1
    this.reason = '正在手动调节下方链路，四台都计入相差。'
  }
  arrange(l, key, edges) {
    if (!Object.hasOwn(modes, key)) throw Error('没有这个场景')
    const states = read(l)
    ensure(states)
    const line = [...order].sort((a, b) => states[a].rank - states[b].rank)
    const first = line[0]
    this.away = key === 'leave' ? first : -1
    this.link = key
    const talks = (a, b) => {
      if (key === 'leave') return a !== first && b !== first
      if (key === 'row') return Math.abs(line.indexOf(a) - line.indexOf(b)) === 1
      if (key === 'split') return Math.floor(a / 2) === Math.floor(b / 2)
      return true
    }
    edges.forEach(([i, j], k) => l.setLink(k, talks(i, j) ? -62 : -127))
    if (key === 'split') {
      const offset = (states[0].phase + 1000) % 2000
      for (const i of [2, 3]) l.b.stagger(i, offset)
    }
    this.reason = {
      circle: '恢复所有链路，保留当前节拍。观察四条亮度曲线何时重新同起同落。',
      row: line.map((i) => mark[i]).join(' → ') + '，只有相邻的两台能直接听到对方。',
      split: 'A 和 B 在左，C 和 D 在右。右侧重新起拍，与 A 错开一秒。',
      leave: mark[first] + ' 离开，不再计入相差。看它留下的节拍何时失效。',
    }[key]
    l.log(modes[key] + ' · ' + this.reason)
    l.advance(50)
  }
  sample(l) {
    const now = l.b.now,
      h = this.history
    const at = h.at(-1)?.at
    if (at !== undefined && now >= at && now - at < 36) return
    if (now < at) h.length = 0
    const duty = read(l).map((s, i) => {
      if (i === this.away || !active(s)) return null
      // A channel-code ratio, never an estimate of perceived brightness.
      const cap = s.usbLimit ? Math.min(s.crest, 300) : s.crest
      return cap ? Math.min(1, s.pixels.reduce((a, b) => a + b, 0) / cap) : 0
    })
    h.push({ at: now, duty })
    while (h.length && h[0].at < now - span) h.shift()
  }
  snapshot(l) {
    const states = read(l)
    const members = order.filter((i) => i !== this.away && active(states[i]))
    const valid = members.length >= 2 && members.every((i) => states[i].effect === states[members[0]].effect)
    const ms = valid ? spread(members.map((i) => states[i].phase)) : null
    const root = members.length ? states[members[0]].reference : -1
    const lead = members.find((i) => states[i].rank === root)
    const agreed = valid && lead != null && members.every((i) => states[i].reference === root)
    const allLit = members.every(
      (i) => !(states[i].options & 4) && states[i].railActive && !states[i].lampReason
    )
    const summary = !valid
      ? '请统一动态灯效'
      : !allLit
        ? '有挂件熄灯'
        : this.link === 'split'
          ? '两组独立'
          : !agreed
            ? '各自跟拍'
            : ms <= 100
              ? '节拍靠拢'
              : '正在追拍'
    return { states, members, ms, agreed, lead, summary }
  }
}

function dial() {
  const ticks = Array.from(
    { length: 40 },
    (_, i) =>
      `<path d="M 0 -119 v ${i % 5 ? 3 : 7}" transform="rotate(${i * 9})" stroke="${i % 5 ? '#315056' : '#82aaa9'}"/>`
  ).join('')
  return `<svg viewBox="-133 -130 266 260" role="img" aria-label="同频相位" class="tempo-dial">
 ${ticks}
 ${order
   .map(
     (i) => `<circle cx="0" cy="0" r="${102 - i * 15}" fill="none" stroke="${ink[i]}" stroke-opacity=".22"/>
 <g data-orbit="${i}"><circle r="11" fill="${ink[i]}" opacity=".12"/><circle r="6.2" fill="${ink[i]}" stroke="#102831" stroke-width="2"/></g>`
   )
   .join('')}
 <text text-anchor="middle" y="-13" class="tempo-label">相差</text>
 <text id="tempo-ms" text-anchor="middle" y="13">—</text>
 <text text-anchor="middle" y="31" class="tempo-label">ms</text></svg>`
}
function scope() {
  return `<div class="tempo-screen">
 <div class="tempo-scale"><span>−8 秒</span><span>−4 秒</span><span>现在</span></div>
 ${order
   .map(
     (i) => `<div class="tempo-track" style="--tint:${ink[i]}">
 <div class="tempo-key"><b>${mark[i]}</b><span data-phase="${i}"></span><span data-route="${i}"></span></div>
 <svg viewBox="0 0 400 43" preserveAspectRatio="none" aria-hidden="true"><path data-level="${i}" /></svg>
 </div>`
   )
   .join('')}</div>`
}
export function rhythmPanel(l) {
  return `<section class="tempo" id="tempo" aria-labelledby="tempo-name">
 <div class="row">
 <h3 id="tempo-name">同频灯光 <span>2 秒一圈</span></h3>
 <div class="actions">
 ${Object.entries(modes)
   .map(([k, v]) =>
     button('sim-arrange', v, '', 'small', `data-layout="${k}" aria-pressed="${l.rhythm.link === k}"`)
   )
   .join('')}
 </div></div>
 <div class="tempo-grid">
 <div class="tempo-left">${dial()}<b id="tempo-summary"></b></div>${scope()}
 </div>
 <div class="tempo-footer"><p id="tempo-info">${e(l.rhythm.reason)}</p>
 <small>圆点从外到内依次为 A、B、C、D。曲线是灯驱动码占各自峰值的比例。这里按理想链路交付广播，不模拟现场丢包。</small></div>
 </section>`
}
function text(el, value) {
  if (el.textContent !== value) el.textContent = value
}
function track(history, i, now) {
  let d = '',
    last
  for (const { at, duty } of history) {
    const level = duty[i]
    if (level == null) {
      last = undefined
      continue
    }
    const x = 400 + (at - now) / 20
    d += (last != null && at - last < 180 ? 'L' : 'M') + x.toFixed(1) + ',' + (39 - 34 * level).toFixed(1)
    last = at
  }
  return d
}
export function paintRhythm(l) {
  const view = $('#tempo')
  if (!view || !l.rhythm) return
  const { states, ms, agreed, lead, summary, members } = l.rhythm.snapshot(l)
  const gap = ms == null ? '暂时无法比较节拍' : members.length + ' 台的相位跨度为 ' + ms + ' 毫秒'
  const clock = $('.tempo-dial', view)
  if (clock.getAttribute('aria-label') !== gap) clock.setAttribute('aria-label', gap)
  text($('#tempo-ms'), String(ms ?? '—'))
  text($('#tempo-summary'), summary + (agreed ? ' · ' + mark[lead] + ' 领拍' : ''))
  text($('#tempo-info'), l.rhythm.reason)
  all('[data-layout]', view).forEach((b) => {
    const current = String(b.dataset.layout === l.rhythm.link)
    if (current !== b.getAttribute('aria-pressed')) b.setAttribute('aria-pressed', current)
  })
  for (const i of order) {
    const s = states[i],
      show = members.includes(i)
    const point = $('[data-orbit="' + i + '"]', view)
    const theta = (s.phase * Math.PI) / 1000,
      r = 102 - i * 15
    point.setAttribute(
      'transform',
      `translate(${(r * Math.sin(theta)).toFixed(1)} ${(-r * Math.cos(theta)).toFixed(1)})`
    )
    point.setAttribute('visibility', show ? 'visible' : 'hidden')
    const src = states.findIndex((v) => v.rank === s.reference)
    const from = src < 0 ? '旧节拍' : mark[src]
    const note = !show
      ? i === l.rhythm.away
        ? '已离开'
        : '未参与'
      : s.options & 4 || !s.railActive
        ? '灯已关'
        : s.hops
          ? `跟随 ${from} · ${(s.referenceAge / 1000).toFixed(1)} s 前`
          : s.profile === 9
            ? '快速入拍'
            : '自主节拍'
    text($('[data-phase="' + i + '"]', view), show ? s.phase + ' ms' : '—')
    text($('[data-route="' + i + '"]', view), note)
    const path = $('[data-level="' + i + '"]', view)
    const d = track(l.rhythm.history, i, l.b.now)
    if (d !== path.getAttribute('d')) path.setAttribute('d', d)
  }
}
