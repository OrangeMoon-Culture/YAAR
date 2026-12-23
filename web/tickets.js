// Pocket tickets: no radio dependency, no tracking data, only local raster output.
// All coordinates are physical millimetres on a 42 x 56 face.
import { printTools, pdfPage } from './insert.js'
import { $, all, button, field, tabs } from './ui.js'

const ink = '#122f3a',
  cream = '#fff5da',
  bright = '#ffc277',
  dusk = '#1a505c'
const scenes = ['夜行列车', '风来电站', '望星台', '云上缆车', '海湾大桥', '灯塔渡口']
export const initial = () => ({
  policy: 'trade',
  gift: '自制小卡',
  line: '谢谢相遇',
  index: 0,
  paused: false,
})
const trim = (s, size) =>
  Array.from(
    String(s ?? '')
      .replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]/g, '')
      .trim()
  )
    .slice(0, size)
    .join('')
function clean(d) {
  if (!['trade', 'give'].includes(d.policy)) throw Error('请选择交换方式')
  return { policy: d.policy, gift: trim(d.gift, 8) || '小礼物', line: trim(d.line, 10) }
}
const canvas = () => document.createElement('canvas')
function pen(view, scale, base) {
  const { rect, text } = printTools(view, 42, 56, scale, base)
  const c = view.getContext('2d')
  const begin = (p) => {
    c.beginPath()
    for (let i = 0; i < p.length; i++) c[i ? 'lineTo' : 'moveTo'](...p[i])
  }
  const draw = (p, color = ink, t = 0) => {
    begin(p)
    if (t) {
      c.strokeStyle = color
      c.lineWidth = t
      c.stroke()
    } else {
      c.closePath()
      c.fillStyle = color
      c.fill()
    }
  }
  const dot = (x, y, r, color = ink, t = 0) => {
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    if (t) {
      c.lineWidth = t
      c.strokeStyle = color
      c.stroke()
    } else {
      c.fillStyle = color
      c.fill()
    }
  }
  const line = (a, b, x, y, col = ink, t = 0.2) =>
    draw(
      [
        [a, b],
        [x, y],
      ],
      col,
      t
    )
  const centre = (s, y, h, w, col = ink, heavy = 800, mono = false) =>
    text(s, 21, y, h, w, col, 'center', heavy, mono)
  return { rect, text, c, draw, dot, line, centre }
}
function silhouette(p, i) {
  const { c, rect, line, dot, draw } = p
  if (i === 0) {
    // Elevated railway, sloping noses and carriage windows
    for (const x of [6, 16, 26, 36]) {
      rect(x, 27.8, 0.9, 9, ink)
      draw([
        [x - 1.8, 28],
        [x + 2.8, 28],
        [x + 0.5, 30],
      ])
    }
    line(2.2, 28, 39.3, 28, ink, 0.8)
    draw([
      [5, 27.6],
      [5, 25.5],
      [8.3, 23.3],
      [31.4, 23.3],
      [36.9, 26.6],
      [37.4, 27.6],
    ])
    draw(
      [
        [31.1, 23.9],
        [34.9, 26.1],
        [31.1, 26.1],
      ],
      bright
    )
    for (let j = 0; j < 9; j++) rect(8 + j * 2.55, 24.55, 1.57, 1.07, j % 3 ? cream : '#ce7159')
    line(5, 26.9, 34, 26.9, '#eb8b62', 0.28)
    draw(
      [
        [14, 23.3],
        [13.2, 22.5],
        [16.7, 21.4],
      ],
      ink,
      0.36
    )
    line(4, 21.4, 29, 21.4)
    for (const x of [4, 24]) line(x, 21.4, x, 28)
  } else if (i === 1) {
    for (const [x, y, r] of [
      [7, 25, 5.6],
      [18, 19, 9.4],
      [33, 23, 6.9],
    ]) {
      draw([
        [x - 0.14, y],
        [x + 0.14, y],
        [x + 0.6, 36],
        [x - 0.6, 36],
      ])
      c.save()
      c.translate(x, y)
      c.rotate(0.4 + x / 11)
      for (let j = 0; j < 3; j++) {
        draw([
          [0, 0.1],
          [r * 0.22, -0.66],
          [r, -0.14],
          [r, 0.13],
          [r * 0.23, 0.32],
          [0, 0.32],
        ])
        c.rotate((Math.PI * 2) / 3)
      }
      c.restore()
      dot(x, y, 0.82)
      dot(x, y, 0.35, bright)
    }
  } else if (i === 2) {
    // Observatory dish and truss
    draw([
      [12, 35],
      [17.9, 24],
      [21, 24],
      [26, 35],
    ])
    draw(
      [
        [15, 34],
        [19.5, 26],
        [23, 34],
      ],
      dusk
    )
    dot(19.5, 25.4, 1.6)
    c.save()
    c.translate(20.7, 20.8)
    c.rotate(0.4)
    c.beginPath()
    c.moveTo(-11, 0)
    c.quadraticCurveTo(0, 12, 11, 0)
    c.closePath()
    c.fillStyle = ink
    c.fill()
    for (const k of [-10, -6, 6, 10]) line(k, 0, 0, -6.2, ink, 0.23)
    dot(0, -6.2, 0.68)
    line(-10, 0.8, 10, 0.8, '#efa376', 0.27)
    c.restore()
    rect(8, 31, 12, 4, ink)
    for (let x = 9; x < 16; x += 1.65) rect(x, 32, 0.9, 0.62, bright)
    line(32, 35, 32, 24, ink, 0.42)
    line(30, 26, 34, 26)
    dot(32, 24, 0.48, '#ffb889')
  } else if (i === 3) {
    for (let n = 0; n < 2; n++) {
      const x = 12 + 15 * n,
        y = 23 - 5 * n
      line(3, 22.6 + n * 0.45, 38, 10.95 + n * 0.45, ink, 0.25)
      line(x - 1, y - 2.25, x + 1.4, y - 3.05, ink, 0.84)
      line(x, y - 2.4, x, y, ink, 0.56)
      draw([
        [x - 3.2, y],
        [x + 3.2, y],
        [x + 3.6, y + 4.3],
        [x + 2.7, y + 5],
        [x - 2.7, y + 5],
        [x - 3.6, y + 4.3],
      ])
      for (let k = 0; k < 3; k++) rect(x - 2.7 + 1.9 * k, y + 0.73, 1.53, 2.35, cream)
      line(x - 3.35, y + 3.9, x + 3.35, y + 3.9, '#ff9470', 0.5)
    }
    draw([
      [2, 35],
      [4, 19],
      [7, 35],
    ])
    line(2, 19, 8, 19, ink, 0.9)
    line(6, 19, 6, 22, ink, 0.35)
  } else if (i === 4) {
    for (const x of [10, 32]) {
      rect(x - 0.7, 18, 1.4, 18, ink)
      rect(x - 1, 17.6, 2, 0.58, ink)
      dot(x, 16.9, 0.4, bright)
    }
    for (let x = 3; x <= 39; x += 1) {
      const y = 25.6 - 7.6 * ((x - 21) / 11) ** 2
      const height = x < 10 ? 18 + (10 - x) * 1.3 : x > 32 ? 18 + (x - 32) * 1.3 : y
      if (x % 2 === 1) line(x, height, x, 28.2, ink, 0.22)
      if (x < 39) {
        const to =
          x < 10 ? 18 + (9 - x) * 1.3 : x >= 32 ? 18 + (x - 31) * 1.3 : 25.6 - 7.6 * ((x - 20) / 11) ** 2
        line(x, height, x + 1, to, ink, 0.48)
      }
    }
    line(2, 28.6, 40, 28.6, ink, 1.25)
    for (let x = 3; x < 40; x += 3.6) dot(x, 28.25, 0.28, bright)
  } else if (i === 5) {
    draw(
      [
        [25, 17.55],
        [4, 18],
        [4, 14.85],
      ],
      '#ffeab4'
    )
    draw([
      [20, 36],
      [22.4, 19],
      [27.4, 19],
      [29.4, 36],
    ])
    rect(21.35, 18.65, 7.2, 0.8, ink)
    rect(22.7, 15.8, 4.5, 3, ink)
    rect(23.2, 16.1, 3.45, 2.2, cream)
    line(24.9, 16, 24.9, 18.5, ink, 0.28)
    draw([
      [21.65, 15.97],
      [25, 13.7],
      [28.2, 15.97],
    ])
    draw(
      [
        [21.48, 25.8],
        [27.28, 23],
        [27.65, 25.9],
        [21.17, 29.1],
      ],
      '#fda279'
    )
    line(25, 12.5, 25, 14, ink, 0.35)
    rect(11, 31, 13, 4, ink)
    draw([
      [9.8, 31],
      [13.5, 28.7],
      [19.6, 28.7],
      [21.6, 31],
    ])
    for (let x = 12; x < 18; x += 2) rect(x, 31.7, 1.1, 1.3, bright)
  }
}
// Four common edge layers make the prints tile in *any* order. No tags,
// per-owner marks or network lookups are embedded in the picture.
export function drawScene(view, n, message = '', scale = 16) {
  if (!Number.isInteger(n) || n < 0 || n >= 6) throw Error('夜景编号无效')
  const p = pen(view, scale, ink)
  const { c, rect, draw, dot, line, text } = p
  const sky = c.createLinearGradient(0, 0, 0, 37)
  for (const [y, col] of [
    [0, '#14334b'],
    [0.34, '#585479'],
    [0.64, '#ea8065'],
    [0.92, '#ffce83'],
    [1, '#ffdf9a'],
  ])
    sky.addColorStop(y, col)
  rect(0, 0, 42, 38, sky)
  let seed = 7304 + 317 * n
  const rand = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296
  for (let j = 0; j < 45; j++) {
    const x = 1 + 40 * rand(),
      y = 0.9 + rand() * 17
    dot(x, y, 0.065 + rand() * 0.12, cream)
  }
  for (let j = 0; j < 2; j++) {
    const x = [10, 27, 8, 17, 18, 12][n] + j * 6,
      y = 6 + rand() * 6
    line(x - 0.7, y, x + 0.7, y, cream, 0.13)
    line(x, y - 1, x, y + 1, cream, 0.13)
  }
  const moon = [29, 29, 32, 9, 24, 12][n]
  const my = [16, 15, 13, 15, 19, 21][n]
  dot(moon, my, 4.15, cream)
  // A different illuminated fraction at each station. Clip the shadow so
  // that an approaching crescent never erases stars in the next panel.
  if (n !== 2) {
    c.save()
    c.beginPath()
    c.arc(moon, my, 4.15, 0, 2 * Math.PI)
    c.clip()
    dot(moon + [-2.55, -5.9, 0, 6.7, 4.6, 2.9][n], my - 0.75, 4.22, sky)
    c.restore()
  }
  dot(moon, my, 5.1, '#ffc384', 0.13)
  for (let k = 0; k < 3; k++) {
    const y = my + 2 + k * 0.83
    line(moon - 6 + k, y, moon + 3 + k, y, '#f49b76', 0.25)
  }
  for (let j = 0; j < 2; j++) {
    const h = 27 + j * 4
    const ridge = [
      [0, h],
      [1.4, h],
    ]
    for (let x = 2; x < 41; x += 1.4) ridge.push([x, h - (3 + j) * Math.sin((x + n * 7) / 4) - rand() * 2.55])
    draw([...ridge, [41, h], [42, h], [42, 39], [0, 39]], ['#995b66', '#444360'][j])
  }
  for (let j = 0; j < 25; j++) {
    const w = 0.48 + rand() * 1.86,
      x = 1.5 + rand() * 37
    const y = 27 + rand() * 6.1
    rect(x, y, w, 35 - y, '#274253')
    for (let k = 0; k < Math.min(5, (34 - y) * 1.3); k++) {
      if (rand() > 0.57) rect(x + 0.15, y + 0.5 + k * 0.72, 0.35, 0.27, bright)
    }
  }
  silhouette(p, n)
  rect(0, 34.0, 42, 9, '#175261')
  for (let i = 0; i < 50; i++) {
    const r = rand(),
      x = r < 0.5 ? moon - 3 + rand() * 6 : 1 + rand() * 37
    line(
      x,
      34.4 + Math.floor(i / 5) * 0.7,
      x + 0.2 + rand() * 1.9,
      34.4 + Math.floor(i / 5) * 0.7,
      r < 0.5 ? '#e19867' : '#42747f',
      0.15
    )
  }
  draw([
    [0, 38.3],
    [1.5, 38.3],
    [4, 37 + rand() * 1.5],
    [11, 38.6],
    [16, 39.72],
    [24, 40.14],
    [32, 38.93],
    [39, 37.45],
    [40.5, 38.3],
    [42, 38.3],
    [42, 56],
    [0, 56],
  ])
  line(0, 42, 42, 42, bright, 0.3)
  dot(6.5, 42, 1.17, ink)
  dot(6.5, 42, 0.83, bright, 0.32)
  text('Y  /  0' + (n + 1), 3.5, 4.65, 2.3, 14, cream, 'left', 700, true)
  text(scenes[n], 3.5, 46.2, 3.35, 24, cream, 'left', 800)
  for (let j = 0; j < 6; j++) rect(29.7 + j * 1.48, 45.55, 0.85, 1.65, j === n ? bright : '#38646d')
  if (message) text(trim(message, 10), 3.5, 51.5, 2.5, 35, '#b8ded9', 'left', 600)
  else line(3.5, 52.2, 38.5, 52.2, '#77a197', 0.22)
  return view
}
const rules = {
  trade: ['只互换', '先问一下吧', 'SWAP', '#094d54', '#9ce4c4'],
  give: ['可领取', '不用回礼', 'GIFT', '#742f1b', '#ffcf95'],
  out: ['发完啦', '谢谢相遇', 'CLOSED', '#293b54', '#e3e4dc'],
  rest: ['休息中', '稍后再聊', 'BREAK', '#462c4c', '#ffcf99'],
}
export function drawOffer(view, kind, caption = '', scale = 16) {
  const p = pen(view, scale, '#fff9ec')
  const { rect, centre, dot, line, draw } = p
  const [label, footer, en, bg, fg] = rules[kind]
  rect(0, 0, 42, 27, bg)
  for (let x = 0; x < 42; x += 4) rect(x, 0, 2, 0.97, fg)
  centre('Y / ' + en, 6.6, 2.55, 23, fg, 800, true)
  centre(label, 17.25, 8, 24.15, '#fffaed')
  for (let i = 0; i < 4; i++) {
    const x = 10 + i * 7.3
    dot(x, 27, 0.95, '#fff9ec')
  }
  centre(kind === 'rest' || kind === 'out' ? footer : trim(caption, 8) || '小礼物', 33.1, 3.75, 24.2, bg)
  line(9, 38, 33, 38, bg, 0.19)
  if (kind === 'trade' || kind === 'give') {
    centre(footer, 43.4, 3.14, 24, bg, 650)
    if (kind === 'trade') {
      for (const [x, y, d] of [
        [10.8, 44, 1],
        [31.2, 43, -1],
      ]) {
        line(x - 1.55 * d, y, x + 1.55 * d, y, bg, 0.35)
        line(x + 0.6 * d, y - d, x + 1.55 * d, y, bg, 0.35)
      }
    }
  } else if (kind === 'rest') {
    for (const x of [19.5, 22.5]) rect(x - 0.8, 41, 1.6, 5.2, bg)
  } else {
    draw(
      [
        [17.5, 43],
        [20.1, 45.2],
        [24.5, 41.5],
      ],
      bg,
      0.85
    )
  }
  rect(0, 50, 42, 6, bg)
  for (let i = 0; i < 23; i++) rect(3.3 + 1.56 * i, 52, 0.58, 1.85, fg)
  return view
}

function folded(d, i) {
  const scale = 16
  const piece = canvas()
  piece.width = 42 * scale
  piece.height = 112 * scale
  const kind = i < 6 ? d.policy : i === 6 ? 'out' : 'rest'
  const c = piece.getContext('2d')
  const front = drawOffer(canvas(), kind, d.gift, scale)
  c.drawImage(front, 0, 0)
  c.translate(piece.width, piece.height)
  c.rotate(Math.PI)
  c.drawImage(i < 6 ? drawScene(canvas(), i, d.line, scale) : front, 0, 0)
  return piece
}

export function ticketParts(input = initial()) {
  const d = clean(input)
  const order = permutation(input.order)
  const header = canvas(),
    footer = canvas()
  const h = printTools(header, 186, 16, 16, '#fff')
  h.rect(0, 0.15, 2, 13.4, dusk)
  h.text('回声折票', 5, 4.1, 5.0, 36, ink)
  h.text('YAAR    /    T6', 44, 4.1, 2.85, 35, dusk, 'left', 700, true)
  h.text('单面实际大小 100%   ·   裁八条   ·   彩色朝外对折', 5, 11.25, 3.1, 112, ink)
  h.text('先量两端刻线间距    50 mm', 161, 4.35, 3, 49, ink, 'center', 700)
  h.rect(136, 10, 50, 0.17, ink)
  for (let i = 0; i < 6; i++) h.rect(136 + i * 10 - (i === 5 ? 0.15 : 0), 8.35, 0.15, 3.4, ink)
  const f = printTools(footer, 186, 18, 16, '#fff')
  f.rect(0, 0, 186, 0.3, dusk)
  f.text('01   沿四角黑线裁出 42 × 112 mm，橙线为折位。', 0, 4.55, 3.05, 91, ink)
  f.text('02   宽槽里先放“发完啦”，前叠六张，折边向下。', 95, 4.55, 3.05, 91, ink)
  f.text('03   窄槽单独插“休息中”，厚度不超过 0.6 mm。取票时捏住夹子向上推。', 0, 10, 3.05, 91, ink)
  f.text('04   每发一份带走一张，把背面的街景拼在一起。', 95, 10, 3.05, 91, ink)
  f.text('不含电子识别。夹内状态和设备话题各自独立。请先征得对方同意。', 0, 15.6, 2.65, 150, dusk)
  f.text('T6 / 42 × 56', 186, 15.6, 2.65, 34, dusk, 'right', 700, true)
  return [
    { id: 'header', view: header, x: 12, y: 10, w: 186, h: 16 },
    ...Array.from({ length: 8 }, (_, i) => ({
      id: 'ticket-' + i,
      view: folded(d, i < 6 ? order[i] : i),
      x: 12 + (i % 4) * 48,
      y: 31 + 121 * (i >> 2),
      w: 42,
      h: 112,
      inset: 0,
      cut: true,
      fold: 56,
    })),
    { id: 'notes', view: footer, x: 12, y: 269, w: 186, h: 18 },
  ]
}
export const ticketPDF = (d) => pdfPage(ticketParts(d))

export function permutation(values) {
  if (values === undefined) return [0, 1, 2, 3, 4, 5]
  if (
    !Array.isArray(values) ||
    values.length !== 6 ||
    new Set(values).size !== 6 ||
    ![...values].every((i) => Number.isInteger(i) && i >= 0 && i < 6)
  )
    throw Error('需要六张不同的夜景')
  return [...values]
}
export function advanceTicket(d, action, key) {
  if (action === 't-offer') {
    if (!d.paused) d.index = d.index === 6 ? 0 : d.index + 1
  } else if (action === 't-hold') d.paused = !d.paused
  else if (action === 't-policy') {
    if (!['give', 'trade'].includes(key)) throw Error('请选择交换方式')
    d.policy = key
  } else if (action === 't-order') {
    const i = Number(key)
    if (!Number.isInteger(i) || i < 0 || i > 5) throw Error('折票顺序无效')
    if (d.selected == null) d.selected = i
    else {
      const prev = d.selected
      ;[d.order[i], d.order[prev]] = [d.order[prev], d.order[i]]
      d.selected = null
    }
  }
  return d.paused ? 'rest' : d.index === 6 ? 'out' : d.policy
}
const studios = new WeakMap()
export function studio(s, page = 0) {
  const has = !!(s?.bound && s.cfg.topics & 17)
  return `<div class="t-studio stack">
 <div class="t-build">
  <div class="t-play">
   <div class="t-rack">
     <div class="t-cassette"><canvas data-offer role="img"></canvas></div>
   </div>
   <div class="t-counter" role="status"></div>
   <div class="t-actions">${button('t-offer', '递出一张', 'arrow', 'small')}${button('t-hold', '插休息牌', 'stop', 'small')}</div>
  </div>
  <div class="stack t-edit">
    <div><h3>一张 A4，六份相遇</h3><p>递出一份无料时，把最前面的折票一起送给对方。最后一张取走，“发完啦”就露出来了。</p></div>
    ${tabs({ trade: '只互换', give: '可领取' }, 'trade', 't-policy')}
    ${field('这次带了什么', 'gift', '自制小卡', 8, 'text', 'autocomplete="off" placeholder="最多 8 个字"')}
    ${field('背面留一句话', 'line', '谢谢相遇', 10, 'text', 'autocomplete="off" placeholder="留空可手写"')}
    <small>仅在这里排版。文字会印在纸上，请避开个人信息。</small>
    ${button('t-print', '下载 A4 折票', 'download', 'orange wide')}
  </div>
 </div>
 <div class="t-collection">
   <div class="t-summary"><h3>把夜景接起来</h3><small data-reorder role="status">点两张交换位置，打印顺序随之改变。</small></div>
   <div class="t-scenes" role="group" aria-label="六张夜景的打印顺序">
    ${scenes.map((_, i) => `<button type="button" data-action="t-order" data-key="${i}"><canvas aria-hidden="true"></canvas></button>`).join('')}
   </div>
 </div>
 <details class="t-help"><summary>怎么装折票和休息牌</summary>
 <p>单面打印，比例 100%，先核对 50 mm 刻度。依四角裁成 42 × 112 mm，沿橙色标记对折，印面朝外。六张票加底牌，合计厚度不超过 3.8 mm，超出就分批。</p>
 <p>夹子宽槽里，最靠后放“发完啦”，前面叠六张，折边朝下。窄槽单独插“休息中”，厚度不超过 0.6 mm。托住夹子，向上推一张。也可以不用夹子，直接摆在桌上。</p>
 <p>演练不记录发放次数。关闭这里就会清空填写内容。</p></details>
 <div class="t-connect"><small>纸夹不会改动挂件。${has ? '发完了可单独收起交换话题。' : '纸牌、电子纸与蓝牙话题互相独立。'}</small>
 <div class="actions">${button('t-paper', '做配套电子纸', 'paper', 'small')}
 ${has ? button('t-close', '收起交换话题', 'signal', 'small') : ''}</div>
 </div>
 <div data-confirm-paper hidden>
  <p>替换纸卡编辑器里 ${page ? 'B' : 'A'} 页的草稿，离开本次折票设计。挂件上的内容保持不变。</p>
  <div class="actions">${button('t-back', '保留折票设计', null, 'small')}${button('t-apply', '使用此草稿', 'check', 'small orange')}</div>
 </div>
 <div data-confirm-topic hidden>
  <p>将清除这台${s?.unit ? '已关联' : ''}挂件中“交换小物”的提供和寻找两项。其他配置保留。断开连接后生效。</p>
  <div class="actions">${button('t-cancel', '取消', null, 'small')}${button('t-clear', '确认收起', 'check', 'small orange')}</div>
 </div>
 <small data-topic-result role="status"></small>
 </div>`
}

export function mount(el, link) {
  const d = { ...initial(), order: permutation(), link, unit: link?.state?.unit, selected: null }
  studios.set(el, d)
  return paint(el)
}
export function entry(el) {
  const d = studios.get(el)
  if (!d) throw Error('请重新打开折票工坊')
  d.gift = $('[name=gift]', el).value
  d.line = $('[name=line]', el).value
  return d
}
export function paint(el, action, key) {
  const d = entry(el)
  const kind = advanceTicket(d, action, key)
  const paper = $('[data-confirm-paper]', el)
  if (action === 't-paper' || action === 't-back') {
    paper.hidden = action === 't-back'
    if (!paper.hidden) {
      if (!$('[data-confirm-topic]', el).hidden) paint(el, 't-cancel')
      $('[data-action="t-back"]', el).focus()
    } else $('[data-action="t-paper"]', el).focus()
    return
  }
  if (action === 't-close') paper.hidden = true
  const clear = $('[data-action="t-close"]', el)
  const confirm = $('[data-confirm-topic]', el)
  if (action === 't-close' || action === 't-cancel') {
    confirm.hidden = action === 't-cancel'
    clear.hidden = !confirm.hidden
    ;(confirm.hidden ? clear : $('[data-action="t-cancel"]', el)).focus()
    return
  }
  const sig = drawOffer($('[data-offer]', el), kind, d.gift, 11)
  const label = rules[kind][0]
  sig.setAttribute('aria-label', label + (kind === 'out' || kind === 'rest' ? '' : ' · ' + clean(d).gift))
  $('.t-counter', el).textContent = '演练 · ' + label + ' · 余 ' + (6 - d.index) + ' 张'
  const offer = $('[data-action="t-offer"]', el)
  offer.disabled = d.paused
  offer.textContent = d.index === 6 ? '重新装票' : '递出一张'
  const hold = $('[data-action="t-hold"]', el)
  hold.setAttribute('aria-pressed', String(d.paused))
  hold.textContent = d.paused ? '取下休息牌' : '插休息牌'
  all('[data-action="t-policy"]', el).forEach((b) => {
    b.classList.toggle('active', b.dataset.key === d.policy)
    b.setAttribute('aria-pressed', String(b.dataset.key === d.policy))
  })
  all('[data-action="t-order"]', el).forEach((b, i) => {
    const n = d.order[i]
    if (b.dataset.scene !== String(n) || b.dataset.message !== d.line) {
      drawScene($('canvas', b), n, d.line, 8)
      b.dataset.scene = String(n)
      b.dataset.message = d.line
    }
    b.setAttribute('aria-pressed', String(i === d.selected))
    b.setAttribute('aria-label', i + 1 + ' · ' + scenes[n])
  })
  $('[data-reorder]', el).textContent =
    d.selected == null
      ? '点两张交换位置，打印顺序随之改变。'
      : '选中“' + scenes[d.order[d.selected]] + '”。再点一次可取消。'
}
export function paperDraft(input) {
  const d = clean(input)
  return {
    type: 'trade',
    heading: '回声折票',
    main: d.gift,
    lines: '请先看纸夹正面\n发完或休息时\n我们下次再见',
    foot: d.line || 'YAAR / T6',
    inverse: false,
  }
}
// Never set or infer social permission from a paper count, even if a user
// opens this while paired. A separate, confirmed, read-back checked removal.
export async function stopTrading(original, current, unit) {
  if (!unit || !original || original !== current() || original.closed) throw Error('请重新连接原来的挂件')
  const latest = await original.info()
  if (!latest.bound || latest.unit !== unit || original !== current() || latest.job || latest.reboot)
    throw Error('设备或连接状态已改变，请重新确认')
  if (!(latest.cfg.topics & 17)) return latest
  const saved = await original.configure({ ...latest.cfg, topics: latest.cfg.topics & ~17 })
  if (
    original !== current() ||
    !saved.bound ||
    saved.unit !== unit ||
    saved.cfg.topics !== (latest.cfg.topics & ~17)
  )
    throw Error('交换话题未能核对，请重连原设备检查')
  return saved
}
