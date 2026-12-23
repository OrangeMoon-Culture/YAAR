import { Bench } from './device.js'
import { $, all, e, button, hint, tiny } from './ui.js'
import { previewChannels } from './lab.js'

const range = ['', '5 分钟内', '超过 5 至 15 分钟', '超过 15 分钟', '时间未知']
const beat = ['', '一振', '两振', '三振', '两次分开的振动']
const subjects = ['暂无提醒', '出发', '开场', '倒计时', '时钟失效', '行程异常']

export function nextLabel(n) {
  if (!n) return '先读取挂件'
  const what = (n.row ? '第 ' + n.row + ' 场 · ' : '') + subjects[n.kind]
  if (n.band === 4) return what
  return (
    what +
    ' · ' +
    (n.ms <= 2000 ? '即将提醒' : n.ms < 60000 ? '不到 1 分钟' : '约 ' + Math.ceil(n.ms / 60000) + ' 分钟')
  )
}

export function soloSummary(s) {
  const n = s?.next
  if (!n) return ''
  const available = [n.motor ? '振动' : '', n.lights ? '灯光' : ''].filter(Boolean).join('、')
  return `<div class="solo-snapshot">
    <div><small>读取时的下一次提醒</small>
    <b>${e(nextLabel(n))}</b>
    <small>${available ? '当前可用' + available : '暂无可用输出，请检查振动、灯光、供电与故障'}
    ${n.soloLock ? ' · 重新连接需长按右键' : ''}</small></div>
    ${tiny('solo-refresh', '重新读取下一声', 'sync')}</div>`
}

// This disposable WASM instance has no reference to the connected device's
// storage. Sample each motor request at 5 ms, including the long-gap signal.
export async function lessons(model, wasm) {
  const b = await Bench.create(model, null, wasm)
  const zero = 1800000000
  const rows = (items) => items.map(([minutes, lead]) => ({ start: zero + 60 * minutes, lead }))
  const cases = []
  for (let band = 1; band <= 4; band++) {
    b.boot(false, zero)
    b.configure(0, { mode: 6, timer: 25 })
    const s = await b.connect(true)
    try {
      if (band === 1)
        await s.setAgenda(
          rows([
            [17, 0],
            [18, 0],
            [23, 20],
          ])
        )
      if (band === 2)
        await s.setAgenda(
          rows([
            [1, 0],
            [12, 0],
          ])
        )
    } finally {
      s.close()
    }
    if (band === 2) b.advance(120000)
    if (band === 3) b.press(0, 7)
    b.press(0, 0)
    const spans = []
    let prev = false
    for (let t = 0; t < 750; t += 5) {
      const v = b.state()
      if (v.peek !== band || v.profile || v.count || v.window) throw Error('练习样例未通过固件检查')
      if (v.motor && !prev) spans.push([t, 0])
      if (v.motor) spans.at(-1)[1] += 5
      prev = !!v.motor
      b.advance(5)
    }
    const v = b.state()
    const pattern = []
    for (const [at, length] of spans) {
      if (pattern.length) pattern.push(at - pattern.reduce((a, x) => a + x, 0))
      pattern.push(length)
    }
    const colors = Array.from({ length: 10 }, (_, i) => {
      const rgb = previewChannels(model, v.pixels.slice(i * 3, i * 3 + 3))
      const max = Math.max(...rgb)
      return max ? 'rgb(' + rgb.map((x) => Math.round((255 * x) / max)).join(' ') + ')' : null
    })
    cases.push({ band, row: v.peekRow, lead: v.peekLead, pattern, spans, colors })
  }
  return cases
}

const lessonNames = ['3 分钟', '10 分钟', '25 分钟', '无提醒']
const panels = new WeakMap()
function signal(item, hidden) {
  const { band, row, lead, spans, colors } = item
  const from =
    band === 4 ? '无可用时间' : row ? '第 ' + row + ' 场 · ' + (lead ? '出发' : '开场') : '独立倒计时'
  const phrase =
    band === 4
      ? '底部一对灯。未设置、全部结束或时间失效时请检查行程。'
      : (row ? '左侧第 ' + row + ' 格是场次' : '左列亮满代表倒计时') + '，右侧亮 ' + band + ' 格。'
  return `<div class="solo-screen" aria-live="polite">
    <div class="solo-face" aria-hidden="true">
    ${colors.map((x, i) => `<i data-solo-pixel="${i}" class="${x && !hidden ? 'on' : ''}" style="grid-column:${i < 5 ? 3 : 1};grid-row:${i < 5 ? i + 1 : 10 - i}${x && !hidden ? ';--lit:' + x : ''}"></i>`).join('')}
    <span>${hidden ? '?' : band === 4 ? '—' : String(band).padStart(2, '0')}</span></div>
    <div class="solo-detail">
      <small>${hidden ? '辨认这段节奏' : '练习 · ' + e(from)}</small>
      <strong>${hidden ? '还有多久？' : e(range[band])}</strong>
      <div class="solo-track" role="img" aria-label="${e(beat[band])}">
      ${spans.map(([t, d]) => `<i style="left:${t / 7}%;width:${d / 7}%"></i>`).join('')}</div>
      <p>${hidden ? '按下方时间作答。' : e(beat[band] + '。' + phrase)}</p>
    </div></div>`
}
export function lessonBody(s) {
  return `<div class="stack solo-practice">
  <p>断开连接后，独行模式停止相遇广播和扫描。握住挂件，短按左键，查下一次出发、开场或倒计时。</p>
  <div data-solo-real>${soloSummary(s)}</div>
  <div class="solo-sheet">
  <div data-solo-signal></div>
  <div class="solo-picks" role="group" aria-label="选择练习时长">${lessonNames.map((label, i) => button('solo-pick', label, null, 'small', `data-index="${i}"`)).join('')}</div>
  <div class="actions">${button('solo-feel', '用手机试振', 'lab', 'small')}${button('solo-quiz', '猜一段节奏', 'play', 'small')}</div>
  <div data-solo-answer hidden><div class="solo-picks" role="group" aria-label="选择剩余时间">
   ${['≤ 5 分钟', '5 至 15 分钟', '> 15 分钟', '未知'].map((label, i) => button('solo-answer', label, null, 'small', `data-index="${i}"`)).join('')}
  </div></div>
  <p role="status" class="solo-note"></p>
  </div>
  <small>练习使用独立的模拟挂件。仅点击“用手机试振”会调用本机振动，不会改写设备或行程。手机的触感与挂件不同。</small>
  ${hint('从其他模式进入独行，先长按双键暂停，再长按左键。独行时长按双键可暂停或恢复。长按右键两秒开启 90 秒配置窗口。', 'lock')}
  ${s?.next ? button('configure', '前往设备设置', 'tune', 'wide') : ''}
  </div>`
}
export function startLesson(el, items) {
  panels.set(el, { items, index: 0, quiz: false })
  lessonAction(el, 'solo-pick', 0)
}
export function lessonAction(el, action, index) {
  const state = panels.get(el)
  if (!state) return
  const label = $('.solo-note', el)
  if (action === 'solo-feel') {
    const pattern = state.items[state.index].pattern
    let ok = false
    try {
      ok = !!navigator.vibrate?.([...pattern])
    } catch {}
    label.textContent = ok
      ? '已向手机请求振动。如果没有感到，请看节奏条。'
      : '浏览器未提供振动，请看上方节奏条。'
    return
  }
  if (action === 'solo-quiz') {
    state.index = crypto.getRandomValues(new Uint8Array(1))[0] % 4
    state.quiz = true
    label.textContent = '看高亮的时间条，或点“用手机试振”后作答。'
  } else if (action === 'solo-answer') {
    if (!state.quiz) return
    state.quiz = false
    label.textContent =
      (index === state.index ? '答对了。' : '再试一次。') +
      beat[state.index + 1] +
      '表示' +
      range[state.index + 1] +
      '。'
  } else {
    if (!Number.isInteger(index) || !state.items[index]) return
    state.index = index
    state.quiz = false
    label.textContent = '每条色块代表一振，刻度横跨 0.7 秒。'
  }
  $('[data-solo-signal]', el).innerHTML = signal(state.items[state.index], state.quiz)
  $('[data-solo-answer]', el).hidden = !state.quiz
  $('.solo-picks', el).hidden = state.quiz
  all('[data-action="solo-pick"]', el).forEach((b, i) =>
    b.setAttribute('aria-pressed', String(!state.quiz && i === state.index))
  )
  if (action === 'solo-quiz') $('[data-action="solo-answer"]', el)?.focus()
  if (action === 'solo-answer') $('[data-action="solo-quiz"]', el)?.focus()
}
