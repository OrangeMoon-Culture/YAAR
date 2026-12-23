// All drawing and image statistics stay on this page. No EXIF, file names,
// event data, team numbers or identifying marks from a connected pass.
import { previewChannels } from './lab.js'

export function sizeFor(w, h, limit = 1920) {
  if (![w, h, limit].every((x) => Number.isInteger(x) && x > 0)) throw new Error('画面尺寸无效')
  const scale = Math.min(1, limit / Math.max(w, h))
  return [w, h].map((x) => Math.max(1, Math.round(x * scale)))
}

function draw(w, h) {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d', { alpha: false })
  if (!ctx) throw new Error('无法准备画布，请关闭未使用的页面后重试')
  return ctx
}
export function discard(canvas) {
  if (canvas) {
    canvas.width = canvas.height = 0
  }
}
export function snapshot(video) {
  const [w, h] = sizeFor(video.videoWidth, video.videoHeight)
  const c = draw(w, h)
  c.drawImage(video, 0, 0, w, h)
  return c.canvas
}

// Compare the three frames from one scene. Prefer visible details over clipped
// highlights or deep shadows. This simple ranking cannot evaluate expressions.
export function analyze(pixels, w, h) {
  if (w < 3 || h < 3 || !Number.isInteger(w) || !Number.isInteger(h) || pixels.length !== w * h * 4)
    throw new Error('取样尺寸不匹配')
  const y = new Uint8Array(w * h)
  let clipped = 0,
    light = 0,
    detail = 0
  for (let p = 0; p < y.length; p++) {
    const i = p * 4
    const l = (y[p] = (54 * pixels[i] + 183 * pixels[i + 1] + 19 * pixels[i + 2]) >> 8)
    light += l
    if (l < 14 || l > 245) clipped++
  }
  for (let r = 1; r < h - 1; r++)
    for (let col = 1; col < w - 1; col++) {
      const i = r * w + col
      const lap = 4 * y[i] - y[i - 1] - y[i + 1] - y[i - w] - y[i + w]
      detail += Math.min(lap * lap, 16384)
    }
  const mean = light / y.length,
    fraction = clipped / y.length
  const score =
    Math.sqrt(detail / ((h - 2) * (w - 2))) * (1 - fraction) ** 1.5 -
    26 * fraction -
    Math.abs(mean - 125) / 30
  return { score, mean, fraction }
}
export function assessment(frame) {
  const [w, h] = sizeFor(frame.width, frame.height, 240)
  if (w < 3 || h < 3) throw new Error('取景太小，请更换镜头')
  const c = draw(w, h)
  try {
    c.drawImage(frame, 0, 0, w, h)
    return analyze(c.getImageData(0, 0, w, h).data, w, h)
  } finally {
    discard(c.canvas)
  }
}
export function pick(stats) {
  return stats.reduce((best, item, i) => (item.score > stats[best].score ? i : best), 0)
}

function fill(c, color, x, y, w, h, r = 0) {
  c.fillStyle = color
  if (!r) {
    c.fillRect(x, y, w, h)
    return
  }
  c.beginPath()
  c.roundRect(x, y, w, h, r)
  c.fill()
}
function circle(c, color, x, y, r) {
  c.fillStyle = color
  c.beginPath()
  c.arc(x, y, r, 0, 2 * Math.PI)
  c.fill()
}
function label(c, color, text, x, y, size = 19, strong = false, max = 1100) {
  c.fillStyle = color
  c.font = `${strong ? 'bold ' : ''}${size}px Consolas, "Microsoft YaHei", "Noto Sans CJK SC", monospace`
  c.fillText(text, x, y, max)
}
function line(c, color, width, x, y, toX, toY) {
  c.beginPath()
  c.lineWidth = width
  c.strokeStyle = color
  c.moveTo(x, y)
  c.lineTo(toX, toY)
  c.stroke()
}

const coral = '#ff8153',
  mint = '#87ecd0',
  paper = '#fff8e9',
  ink = '#122c34'
const titles = ['PEAK', 'PORT', 'TIDE', 'DUSK']
function badge(c, i, x, y, state, model, angle) {
  c.save()
  c.translate(x, y)
  c.rotate(angle)
  const tone = [mint, '#ffd075', '#a4c8ff', coral][i]
  const h = [242, 292, 278, 317][i]
  const w = i % 2 ? 120 : 132
  for (const side of [-1, 1]) {
    line(c, '#102d39', 15, 0, -8, side * 70, -540)
    line(c, tone, 2, 0, -8, side * 70, -540)
  }
  fill(c, '#091722', -14, -21, 28, 36, 6)
  fill(c, '#97a6a0', -8, -23, 16, 19, 4)
  c.shadowColor = '#04101894'
  c.shadowBlur = 24
  c.shadowOffsetY = 18
  fill(c, '#071922', -w / 2 - 4, 0, w + 8, h + 5, 12)
  c.shadowColor = 'transparent'
  c.shadowOffsetY = 0
  fill(c, '#1c3943', -w / 2, 1, w, h - 2, 10)
  fill(c, paper, -w / 2 + 16, 23, w - 32, h - 43, 3)
  fill(c, tone, -w / 2 + 16, 23, w - 32, 38)
  fill(c, '#0e2128', -20, 8, 40, 7, 6)
  label(c, ink, `↳ 0${i + 1}`, 20 - w / 2, 50, 20, true)
  c.save()
  c.translate(0, 122 + (h - 242) * 0.45)
  circle(c, ink, 0, 0, 37)
  circle(c, tone, 0, 0, 28)
  if (i === 0 || i === 3) {
    for (let j = -1; j <= 1; j++) line(c, ink, 5, j * 8 - 13, 12, j * 8 + 5, -11)
  } else {
    circle(c, ink, 0, -4, 14)
    for (let j = 0; j < 3; j++) line(c, paper, 4, -24, 3 + 7 * j, 24, 3 + 7 * j)
  }
  c.restore()
  c.textAlign = 'center'
  label(c, ink, titles[i], 0, h - 51, 20, true)
  label(c, '#405359', model, 0, h - 33, 13)
  for (let j = 0; j < 10; j++) {
    const u = j < 5 ? w / 2 - 8 : 8 - w / 2,
      v = 29 + (j < 5 ? j : 9 - j) * ((h - 58) / 4)
    circle(c, '#04171b', u, v, 7)
    const pwm = state?.pixels?.slice(3 * j, 3 * j + 3)
    if (!pwm || !pwm.some(Boolean)) continue
    const rgb = previewChannels(model, pwm)
    const f = 245 / Math.max(1, ...rgb)
    const color = `rgb(${rgb.map((x) => Math.round(Math.min(255, x * f + 10))).join(',')})`
    c.shadowColor = color
    c.shadowBlur = 22
    circle(c, color, u, v, 5.3)
    circle(c, color, u, v, 4)
    c.shadowColor = 'transparent'
  }
  c.restore()
}
// A synthetic rehearsal. The four light strips use actual virtual LP5030 data.
export function harbor(canvas, states = [], ms = 0, frame = 0, reduced = false) {
  const c = canvas.getContext('2d', { alpha: false })
  const t = reduced ? 0 : ms / 1000
  c.save()
  c.scale(canvas.width / 1200, canvas.height / 750)
  const sky = c.createLinearGradient(0, 0, 0, 575)
  for (const [p, color] of [
    [0, '#12253b'],
    [0.32, '#2f6074'],
    [0.63, '#e39b85'],
    [0.81, '#ffb46e'],
    [1, '#d67457'],
  ])
    sky.addColorStop(p, color)
  fill(c, sky, 0, 0, 1200, 750)
  for (let j = 0; j < 48; j++) {
    const x = (j * 857 + 71) % 1200,
      y = (j * 379 + 18) % 222
    circle(c, '#ffecd88f', x, y, j % 3 === 1 ? 1.7 : 1)
  }
  c.shadowColor = '#ffbf8066'
  c.shadowBlur = 78
  circle(c, '#ffce8a', 612, 346, 143)
  c.shadowColor = 'transparent'
  for (let j = 0; j < 12; j++) fill(c, '#e986706b', 391, 367 + j * 11, 410, 1 + j * 0.5)
  for (let k = 0; k < 2; k++) {
    c.beginPath()
    c.moveTo(-5, 600)
    for (let j = -1; j <= 19; j++)
      c.lineTo(j * 70, 402 + k * 83 + 43 * Math.sin(2 + j * 4.75 + k * 2) - Math.abs(9 - j) * 8)
    c.lineTo(1220, 600)
    c.fillStyle = k ? '#254554' : '#925861b0'
    c.fill()
  }
  for (let j = 0; j < 70; j++) {
    const x = j * 18 - 14,
      y = 497 - ((j * 1037) % 63) - Math.max(0, 280 - Math.min(x, 1200 - x)) * 0.29
    fill(c, '#18323e', x, y, 27, 522 - y)
    if (j % 3 === 2) line(c, '#163340', 2, x + 7, y, x + 7, y - 40)
    for (let k = 0; k < 4; k++) fill(c, (j + k) % 3 ? '#e9a975ba' : '#fad39644', x + 4, y + 7 + k * 10, 6, 3)
  }
  for (const x of [294, 905]) {
    fill(c, '#1a3242', x - 8, 210, 16, 340)
    circle(c, coral, x, 207, 4)
    for (let j = -7; j <= 7; j++) line(c, '#183343', 2, x, 218 + Math.abs(j) * 10, x + 43 * j, 474)
  }
  fill(c, '#132838', 0, 467, 1200, 15)
  for (let j = 0; j < 49; j++) circle(c, '#fbda90', j * 25, 465, 2.5)
  const river = c.createLinearGradient(0, 505, 0, 750)
  river.addColorStop(0, '#356679')
  river.addColorStop(1, '#081a28')
  fill(c, river, 0, 505, 1200, 245)
  for (let j = 0; j < 220; j++) {
    const x = ((j * 1177 + 599) % 1200) + Math.sin(j + t * 1.8) * 8,
      y = 510 + ((j * 1489) % 240)
    fill(
      c,
      Math.abs(x - 616) < (y - 320) * 0.46 ? '#f3af7f99' : '#eeeeee23',
      x,
      y,
      6 + ((j * 319) % 43),
      1 + (j % 4)
    )
  }
  const boat = 1020 - t * 39
  fill(c, '#142831', boat, 573, 65, 9, 4)
  fill(c, '#ffc784', boat + 12, 557, 30, 15)
  for (let j = 0; j < 4; j++) fill(c, '#172e35', boat + 14 + j * 7, 560, 4, 7)
  line(c, '#fff5d363', 2, boat + 60, 584, boat + 160, 589)
  const models = ['AK50', 'EF47', 'AK50D', 'EF47D']
  for (let i = 0; i < 4; i++) {
    const swing = Math.sin(t * 1.9 + i) * 0.047
    badge(
      c,
      i,
      [173, 414, 790, 1027][i] + swing * 140,
      [236, 156, 184, 226][i] + Math.sin(t * 2 + i) * 5,
      states[i],
      models[i],
      (i - 1.5) * 0.058 + swing
    )
  }
  fill(c, '#071d27', 0, 644, 1200, 106)
  label(c, paper, '暮 港   /   练习画面', 44, 708, 28, true)
  label(c, mint, 'YAAR   04     +     +     +', 471, 705, 21)
  c.textAlign = 'right'
  label(c, paper, frame ? 'FRAME   0' + frame + ' / 03' : 'NO CAMERA', 1150, 708, 24, true)
  c.restore()
}

export function sheet(frames, selected, demo) {
  if (frames.length !== 3 || !frames[selected]) throw new Error('需要完整的三张照片')
  // A vertical strip for landscape photos or horizontal strip for portrait shots.
  // Always preserve the entire field so no one standing at the edge is cut off.
  const frame = frames[0]
  const tall = frame.height > frame.width
  const scale = 1040 / Math.max(frame.width, frame.height)
  const w = Math.max(1, Math.round(frame.width * scale)),
    h = Math.max(1, Math.round(frame.height * scale))
  const xStep = tall ? w + 34 : 0,
    yStep = tall ? 0 : h + 53
  const W = Math.max(980, w + 112 + 2 * xStep),
    H = h + 332 + 2 * yStep
  const left = (W - w - 2 * xStep) / 2
  const c = draw(W, H)
  fill(c, '#f9f4e6', 0, 0, W, H)
  fill(c, ink, 0, 0, W, 163)
  fill(c, coral, 0, 0, 18, 163)
  label(c, mint, 'YAAR     /     SELF TIMER            VOL. 03', 58, 53, 21, true)
  label(c, paper, demo ? '暮港   ·   排练票根' : '全员入镜', 53, 122, 46, true)
  c.textAlign = 'right'
  label(c, paper, demo ? 'SIMULATION' : 'CONTACT SHEET', W - 51, 100, 28, true)
  c.textAlign = 'left'
  for (let i = 0; i < 3; i++) {
    const x = left + xStep * i,
      y = 196 + yStep * i
    fill(c, ink, x - 5, y - 5, w + 10, h + 10)
    const original = frames[i]
    const k = Math.min(w / original.width, h / original.height)
    c.drawImage(
      original,
      x + (w - k * original.width) / 2,
      y + (h - k * original.height) / 2,
      k * original.width,
      k * original.height
    )
    fill(c, i === selected ? coral : ink, x - 5, y + h + 12, 28, 22)
    label(c, ink, '0' + (i + 1) + (i === selected ? '   /   PICK' : ''), x + 35, y + h + 32, 20, true)
  }
  for (let j = 0; j < W; j += 22) fill(c, '#6a8080', j, H - 77, 11, 2)
  label(c, ink, demo ? 'VIRTUAL   /   NO CAMERA' : '离线连拍   ·   三连票根', 51, H - 29, 23, true)
  c.textAlign = 'right'
  label(c, ink, '08  +  03     /     YAAR', W - 51, H - 29, 21)
  return c.canvas
}
