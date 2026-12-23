import { layout } from './badge.js'
// Original alignment insert. Coordinates in mm looking at the illuminated face.
export const printEdition = (model) => (model.endsWith('E') ? 'E1' : model.endsWith('D') ? 'D2' : 'C2')
export const passSize = (model) => {
  if (/^AK50[DE]?$/.test(model)) return [50, 100]
  if (/^EF47[DE]?$/.test(model)) return [47, 120]
  throw Error('未知板型')
}
export function windowPoints(model) {
  const [w, h] = passSize(model)
  if (model.endsWith('D')) return []
  const holes = []
  if (!model.endsWith('E'))
    for (const x of [5.5, w - 5.5]) for (let i = 0; i < 5; i++) holes.push([x, 13 + (i * (h - 30)) / 4, 2.49])
  for (const x of [9.5, 13, w - 13, w - 9.5]) holes.push([x, h - 6, 1.31])
  return holes
}
// Face the pass. Index 1 is the upper right (logical pixel 0), continuing clockwise.
// E1 uses side light entrances too. Its bottom status lamps still need apertures.
export function edgeTicks(model) {
  const [w] = passSize(model)
  if (!/[DE]$/.test(model)) return []
  const centers = agendaCenters(model)
  return Array.from({ length: 10 }, (_, i) => ({
    pixel: i,
    right: i < 5,
    x: i < 5 ? w - 1.35 : 1.35,
    y: centers[Math.min(i, 9 - i)],
  }))
}
export function printModels(edition = 'C2') {
  if (edition === 'C2') return ['AK50', 'EF47']
  if (edition === 'D2') return ['AK50D', 'EF47D']
  if (edition === 'E1') return ['AK50E', 'EF47E']
  throw Error('未知垫纸版型')
}
export function drawInsert(canvas, model, scale = 24, caption = '') {
  const ef = /^EF47[DE]?$/.test(model)
  const [w, h] = passSize(model)
  canvas.width = w * scale
  canvas.height = h * scale
  const c = canvas.getContext('2d')
  c.scale(scale, scale)
  const mx = w / 2,
    H = h * 0.47
  const ground = ef ? '#efe9cf' : '#092c34'
  const ink = ef ? '#182d32' : '#ede7d0'
  const aqua = ef ? '#28787b' : '#79d2be'
  const ember = '#ff6829'
  const draw = (col, thick, coords) => {
    c.beginPath()
    c.moveTo(...coords[0])
    for (const p of coords.slice(1)) c.lineTo(...p)
    if (thick === 0) {
      c.closePath()
      c.fillStyle = col
      c.fill()
    } else {
      c.strokeStyle = col
      c.lineWidth = thick
      c.stroke()
    }
  }
  const bar = (x, y, a, b, col = ink) => {
    c.fillStyle = col
    c.fillRect(x, y, a, b)
  }
  const txt = (title, x, y, size, max, col = ink, align = 'left', font = 'Arial', bold = 'bold') => {
    c.font = bold + ' ' + size * 10 + 'px ' + font
    c.fillStyle = col
    c.textAlign = align
    c.textBaseline = 'middle'
    c.save()
    c.translate(x, y)
    c.scale(0.1, 0.1)
    c.fillText(title, 0, 0, max * 10)
    c.restore()
  }
  const dot = (x, y, r, col = ink, s = 0) => {
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    if (s) {
      c.lineWidth = s
      c.strokeStyle = col
      c.stroke()
    } else {
      c.fillStyle = col
      c.fill()
    }
  }
  const hair = (x, y, x2, y2, col = ink, width = 0.095) =>
    draw(col, width, [
      [x, y],
      [x2, y2],
    ])
  const marker = (x, y, d, col) => {
    hair(x - d, y, x + d, y, col, 0.18)
    hair(x, y - d, x, y + d, col, 0.18)
  }
  bar(0, 0, w, h, ground)
  c.globalAlpha = ef ? 0.18 : 0.19
  for (let i = -6; i <= 6; i++) hair(mx + 4 * i, 7.5, mx + 4 * i, h - 9, aqua, 0.08)
  for (let i = 0; i <= h - 17; i += 4) hair(2, 7.5 + i, w - 2, 7.5 + i, aqua, 0.08)
  c.globalAlpha = 1
  // Offset the sun and the terrain from the typographic column in opposite directions.
  const sunX = mx + (ef ? -5 : 5),
    sunY = H - 5.2
  for (let i = 0; i < 4; i++) dot(sunX, sunY, 11.6 + i * 3.55, aqua, i ? 0.11 : 0.23)
  dot(sunX, sunY, 10.55, ember)
  for (let i = 0; i < 82; i++) {
    let a = (i * 2 * Math.PI) / 82
    const ray = (r) => [sunX + Math.cos(a) * r, sunY + Math.sin(a) * r]
    draw(ink, i % 5 ? 0.09 : 0.22, [ray(15.25), ray(i % 5 ? 15.75 : 16.75)])
  }
  for (let k = 0; k < 32; k++) {
    const row = []
    for (let x = -0.5; x <= w + 0.55; x += 0.2) {
      const a = ef ? w - x : x
      const t = a + k * 0.37
      const ridge = 13 * Math.exp(-Math.pow((a - 13.5 - k * 0.58) / 6.8, 2))
      const wave =
        1.35 * Math.sin(0.53 * t + 0.1 * k) + 1.5 * Math.cos(t * 0.26 + k * 0.24) + 0.31 * Math.cos(t * 1.1)
      row.push([x, H + 3.3 + 1.09 * k + wave - ridge])
    }
    draw(ground, 0, [...row, [w + 2, h], [-2, h]])
    draw(k % 5 === 0 ? ink : aqua, k % 5 ? 0.14 : 0.32, row)
  }
  // Instrument marks, model designation, and the light apertures.
  bar(0, 0, w, 7.6, ground)
  bar(2.25, 2.3, 2.8, 2.8, ember)
  for (let i = 0; i < 3; i++) hair(2.5 + i * 0.93, 4.8, 3 + i * 0.93, 2.6, ground, 0.24)
  txt('YAAR', 6, 3.85, 3.35, 17, ink, 'left', 'Arial', '900')
  txt('FIELD UNIT    /    ' + model, w - 2.3, 3.85, 1.69, 26, ink, 'right', 'Consolas')
  hair(2.25, 6.8, w - 2.25, 6.8, ink, 0.16)
  txt(ef ? '02' : '01', 9.4, 14.6, 11.9, 16, ink, 'left', 'Arial', '900')
  bar(25, 10.5, w - 34, 1.4, ember)
  txt(ef ? 'NORTH' : 'DUSK', 25, 14.3, 3.45, w - 34, ink)
  txt('ECHO   /   PASS', 25, 17.6, 1.58, w - 34, ink, 'left', 'Consolas')
  const by = h - 22.7
  bar(0, by, w, 24, ground)
  hair(8.9, by + 1, w - 8.9, by + 1, aqua, 0.15)
  const short = Array.from(caption.trim().replace(/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/g, ''))
    .slice(0, 8)
    .join('')
  txt(
    short || (ef ? 'FAR SIDE' : 'AFTERGLOW'),
    mx,
    h - 16.5,
    5.85,
    w - 19.5,
    ink,
    'center',
    'Arial, "Microsoft YaHei", sans-serif',
    '900'
  )
  txt(
    'Y   /   ' + model + '    +    ' + w + ' × ' + h + '  MM',
    mx,
    h - 11.8,
    1.9,
    w - 17,
    aqua,
    'center',
    'Consolas'
  )
  for (let i = 0; i < 25; i++) bar(mx - 7 + i * 0.55, h - 7.7, i % 3 ? 0.16 : 0.39, 3.1, i % 7 ? ink : ember)
  for (const x of [2.56, w - 2.56]) for (const y of [9.3, h - 3.05]) marker(x, y, 0.91, ink)
  for (const { x, y, pixel, right } of edgeTicks(model)) {
    bar(right ? w - 5.7 : 0, y - 2.05, 5.7, 4.1, ground)
    bar(x - 0.84, y - 0.26, 1.68, 0.52, ember)
    txt(
      String(pixel + 1).padStart(2, '0'),
      right ? w - 3.82 : 3.82,
      y + 0.02,
      1.98,
      2.8,
      ink,
      'center',
      'Consolas'
    )
  }
  for (const [x, y, r] of windowPoints(model)) {
    if (r > 2) dot(x, y, 3.6, ground)
    dot(x, y, r > 2 ? 3.05 : 1.53, aqua, 0.15)
    dot(x, y, r, '#ffffff')
  }
}

// Same coordinates as the optical apertures. A public face without times also
// hides the number of active rows. The separate label is always for the owner.
export function agendaCenters(model) {
  passSize(model)
  return layout(model)
    .dots.slice(0, 5)
    .map(([, y]) => y)
}
export function drawAgendaFace(view, model, rows, show = false, scale = 20) {
  const [w, h] = passSize(model),
    dark = model.startsWith('AK'),
    side = /[DE]$/.test(model)
  const bg = dark ? '#0c2d34' : '#f0ecda',
    ink = dark ? '#f3efdf' : '#15333b',
    marker = dark ? '#89d9cb' : '#25756a',
    stripe = dark ? '#2c5054' : '#cdcfb9',
    orange = '#ff6a30'
  const { rect, text } = tools(view, w, h, scale, bg)
  const c = view.getContext('2d')
  const circle = (x, y, r, col) => {
    c.beginPath()
    c.arc(x, y, r, 0, 2 * Math.PI)
    c.fillStyle = col
    c.fill()
  }
  const mid = w / 2,
    centers = agendaCenters(model)
  rect(2, 1.95, 3.4, 3.4, orange)
  for (let i = 0; i < 3; i++) rect(2.72 + i * 0.82, 2.67, 0.32, 1.94, bg)
  text('YAAR', 6.9, 3.76, 3.45, 14, ink, 'left', 900)
  text('FIELD DAY   /   ' + model, w - 2.25, 3.77, 2.1, 24, ink, 'right', 700, true)
  rect(2, 6.44, w - 4, 0.17, ink)
  const track = show ? 11.6 : mid
  rect(track - 0.33, centers[0], 0.66, centers[4] - centers[0], marker)
  for (let i = 0; i < 5; i++) {
    const y = centers[i],
      r = rows[i]
    if (i < 4) {
      const center = (y + centers[i + 1]) / 2
      if (show) {
        for (let k = 0; k < 12; k++) rect(16 + (k * (w - 26)) / 12, center, (w - 26) / 18, 0.1, stripe)
      } else {
        for (let k = 0; k < 5; k++)
          for (const sign of [-1, 1]) {
            const z = (5 - k) * 0.58
            rect(mid + sign * (3.3 + k * 1.6) - 0.25, center - z / 2, 0.5, z, stripe)
          }
      }
      circle(track, center, 1.1, bg)
      circle(track, center, 0.58, orange)
    }
    rect(2, y - 0.08, w - 4, 0.16, stripe)
    circle(track, y, show ? 3.55 : 5.1, bg)
    circle(track, y, show ? 2.83 : 4.22, show && !r ? stripe : ink)
    text(
      String(i + 1).padStart(2, '0'),
      track,
      y + 0.09,
      show ? 3.45 : 5.25,
      show ? 4.62 : 6.75,
      bg,
      'center',
      900,
      true
    )
    if (show) {
      rect(15.35, y - 5.05, w - 24.15, 10.1, bg)
      if (r) {
        text(r.clock, 15.6, y - 1.85, 4.55, 13.6, ink, 'left', 900, true)
        text(r.date, w - 9.35, y - 1.84, 2.1, w - 39, marker, 'right', 700, true)
        text(r.title || '第 ' + (i + 1) + ' 场', 15.6, y + 2.24, 3.2, w - 25, ink, 'left', 750)
      } else rect(16.1, y - 0.16, 3.6, 0.32, stripe)
    } else {
      for (const sign of [-1, 1])
        for (let k = 0; k < 3; k++) {
          const x = mid + sign * (6.85 + 1.62 * k)
          rect(x - 0.31, y - 1.7 + k * 0.4, 0.62, 3.4 - 0.8 * k, k ? stripe : orange)
        }
    }
  }
  if (!side) {
    text('FIELD    /    05', mid, h - 6, 2.1, w - 30.8, marker, 'center', 700, true)
    for (const x of [2.56, w - 2.56])
      for (const y of [9.3, h - 3.05]) {
        rect(x - 0.78, y - 0.09, 1.56, 0.18, ink)
        rect(x - 0.09, y - 0.78, 0.18, 1.56, ink)
      }
  }
  for (const { x, y, pixel, right } of edgeTicks(model)) {
    rect(right ? w - 5.7 : 0, y - 2.05, 5.7, 4.1, bg)
    rect(x - 0.84, y - 0.26, 1.68, 0.52, orange)
    text(
      String(pixel + 1).padStart(2, '0'),
      right ? w - 3.82 : 3.82,
      y + 0.02,
      1.98,
      2.8,
      ink,
      'center',
      700,
      true
    )
  }
  for (const [x, y, r] of windowPoints(model)) {
    circle(x, y, r > 2 ? 3.3 : 1.68, bg)
    circle(x, y, r > 2 ? 3.05 : 1.53, marker)
    circle(x, y, r > 2 ? 2.9 : 1.4, bg)
    circle(x, y, r, '#fff')
  }
  return view
}
export function drawAgendaLabel(view, model, rows, scale = 20) {
  passSize(model)
  const { rect, text } = tools(view, 40, 38, scale, '#fffef7')
  const ink = '#123039'
  rect(0, 0, 40, 6, ink)
  text('场次', 1.7, 3.09, 2.38, 6, '#fff')
  text('开场', 9.3, 3.09, 2.38, 6, '#fff')
  text('行程    /    ' + model, 38.45, 3.09, 2.3, 20, '#95e0cd', 'right', 750)
  for (let i = 0; i < 5; i++) {
    const r = rows[i],
      y = 9.1 + i * 5.42
    rect(1.6, y - 1.91, 3.82, 3.82, r || !rows.length ? ink : '#dadcd3')
    text(i + 1, 3.51, y + 0.04, 2.9, 2.65, r || !rows.length ? '#fff' : ink, 'center', 800, true)
    if (r) {
      text(r.clock, 6.55, y + 0.1, 3.24, 9.6, ink, 'left', 900, true)
      text(r.title || '第 ' + (i + 1) + ' 场', 16.75, y + 0.09, 2.62, 21.85, ink)
    }
    rect(1.6, y + 2.62, 36.8, 0.13, '#a5b6b2')
  }
  const splitAt = rows.findIndex((r) => r.date !== rows[0].date)
  const dates = !rows.length
    ? '日期   ____  /  ____'
    : rows[0].date + (splitAt > 0 ? '    第 ' + (splitAt + 1) + ' 场起 ' + rows[splitAt].date : '')
  text(dates, 1.65, 35.77, 2.17, 20, ink)
  text('一振出发   两振开场', 38.4, 35.77, 2.03, 16.4, '#944016', 'right', 800)
  return view
}

// The rear faces component side F. Left on this label is the two-rib key, SW2.
export const legends = {
  daily: [
    ['连接', '计时', '雷达'],
    ['见下方', '翻页', '同频灯'],
    '信标翻页 · 雷达贴贴 · 同频换灯',
    '双键短按  书签    /    长按  暂停或恢复',
  ],
  team: [
    ['连接', '等一下', '退出'],
    ['集合', '已就位', '退出'],
    '进入小队后使用 · 退出回原模式',
    '双键短按  合影    /    长按  暂停或恢复',
  ],
}

function tools(canvas, w, h, scale, background) {
  canvas.width = Math.round(w * scale)
  canvas.height = Math.round(h * scale)
  const c = canvas.getContext('2d')
  c.scale(scale, scale)
  const rect = (x, y, a, b, col) => {
    c.fillStyle = col
    c.fillRect(x, y, a, b)
  }
  const text = (value, x, y, size, max, ink, align = 'left', weight = 700, mono = false) => {
    c.save()
    c.translate(x, y)
    c.scale(0.1, 0.1)
    c.fillStyle = ink
    c.font =
      weight +
      ' ' +
      size * 10 +
      'px ' +
      (mono ? 'Consolas,monospace' : 'Arial,"Microsoft YaHei","PingFang SC",sans-serif')
    c.textBaseline = 'middle'
    c.textAlign = align
    c.fillText(value, 0, 0, max * 10)
    c.restore()
  }
  rect(0, 0, w, h, background)
  return { rect, text }
}

export function drawLegend(canvas, model, mode = 'daily', scale = 24) {
  passSize(model)
  const team = mode === 'team'
  const [sw2, sw1, context, both] = legends[mode]
  const bg = '#172e38',
    white = '#f6f2df',
    muted = '#a3c6c7',
    accent = team ? '#85e5d2' : '#ff8143'
  const { rect, text } = tools(canvas, 40, 38, scale, bg)
  rect(0, 0, 40, 0.52, accent)
  text('Y / ' + model, 1.7, 3.2, 2.3, 16, white, 'left', 800, true)
  text(team ? '组队操作' : '日常操作', 38.2, 3.2, 2.55, 18, accent, 'right', 850)
  rect(1.6, 5.55, 36.8, 0.12, '#65838b')
  for (const x of [2.1, 3.75, 36.9]) rect(x, 7.05, 0.98, 2.9, accent)
  text('双纹', 6, 8.55, 2.25, 8.5, white)
  text('单纹', 34.9, 8.55, 2.25, 8.5, white, 'right')
  text('背面', 20, 8.55, 1.9, 10, muted, 'center')
  for (let i = 0; i < 3; i++) {
    const y = 13.3 + 4.2 * i
    text(sw2[i], 7.2, y, 2.65, 11.3, white, 'center')
    text(['单击', '双击', '按 2 秒'][i], 20, y, 2.15, 10, muted, 'center')
    text(sw1[i], 32.8, y, 2.65, 11.3, white, 'center')
  }
  text(context, 20, 26.4, 2.15, 36.7, muted, 'center')
  rect(1.6, 29, 36.8, 0.12, '#65838b')
  text(both, 20, 31.7, 2.25, 36.6, white, 'center')
  text('已绑定  /  断开配置后使用', 20, 35.65, 1.92, 35.9, accent, 'center')
  return canvas
}

// Compile a single A4 page offline. Only artwork enters the PDF. The caption never
// becomes a PDF operator, URL, filename, DOM fragment, cache key or server request.
const sheetInk = '#193641',
  sheetSub = '#40636b',
  accent = '#d34917'
const canvas = () => document.createElement('canvas')
function banner(edition, plan) {
  const [ak, ef] = printModels(edition)
  const part = canvas()
  const { rect, text } = tools(part, 178, 23, 16, '#fff')
  rect(0, 0, 178, 0.6, sheetInk)
  rect(0, 3.5, 5.8, 5.8, accent)
  for (let i = 0; i < 3; i++) rect(1.16 + i * 1.48, 4.55, 0.62, 3.6, '#fff')
  text('YAAR', 8.45, 6.75, 7, 25, sheetInk, 'left', 900)
  text(plan ? '行程垫纸与随身提示贴' : '换卡垫纸与背面操作贴', 36.25, 6.45, 5, 82, sheetInk)
  text(
    edition === 'E1'
      ? 'E1    /    1 : 1    +    A4'
      : edition === 'D2'
        ? 'FD2    /    D2     +    A4'
        : 'FA1  ·  FA2    /    C2    +    A4',
    178,
    6.6,
    3,
    55,
    accent,
    'right',
    700,
    true
  )
  text('明日方舟   /   ' + ak, 42, 18.05, 3.55, 75, sheetInk, 'center')
  text('终末地   /   ' + ef, 136, 18.05, 3.55, 75, sheetInk, 'center')
  rect(0, 12, 178, 0.12, sheetSub)
  return part
}
function notes(edition, plan) {
  const part = canvas()
  const { rect, text } = tools(part, 178, 52, 16, '#fff')
  rect(0, 0, 178, 0.45, sheetInk)
  text('01    校准与裁切', 0, 6.5, 3.95, 81, sheetInk)
  text(plan ? '02    随身提醒' : '02    按场景选择操作贴', 94, 6.5, 3.95, 82, sheetInk)
  const lines = [
    [
      'A4 单面，按实际大小 100% 打印。',
      '先量下方横线和右侧竖线，再沿四角裁切线修边。',
      '上排为薄垫纸，置于透明卡背面，图案朝外。',
      edition === 'E1'
        ? '四个白孔留透光。橙线对准侧灯，侧窗避胶。'
        : edition === 'D2'
          ? '橙线对准两列侧灯。换纸后重新检查厚度和余量。'
          : '白色圆窗要透光。换纸后重新检查卡厚和余量。',
    ],
    [
      plan ? '灯从上往下对应第 1 至 5 场。核对日期和场次。' : '下排每个型号各有日常和组队两张，按需选一张。',
      plan ? '行程贴含私密信息，可放入钱包或贴在背面。' : '从电子纸面看，左为双纹，右为单纹。',
      '用无金属、可移除的薄贴，放在屏幕下方居中。',
      '避开螺钉和接缝。暂停时先按住双键两秒恢复。',
    ],
  ]
  for (const [i, rows] of lines.entries()) {
    for (const [j, t] of rows.entries())
      text(t, i * 94, 13 + j * 5.25, 3.06, i ? 77 : 82, sheetSub, 'left', 550)
  }
  text('100 mm', 50, 38, 3, 29, accent, 'center', 700, true)
  rect(0, 42, 100, 0.22, sheetInk)
  for (let j = 0; j <= 10; j++) rect(j * 10 - 0.07, 40.85, 0.14, 2.65, sheetInk)
  text('50 mm', 171, 44, 3, 24, accent, 'right', 700, true)
  rect(175.1, 1, 0.22, 50, sheetInk)
  for (let j = 0; j <= 5; j++) rect(173.95, 1 + j * 10 - 0.07, 2.65, 0.14, sheetInk)
  text(
    'YAAR   /   ' + edition + '     •     1 : 1      /      mm',
    0,
    49,
    2.78,
    93,
    sheetSub,
    'left',
    600,
    true
  )
  text(
    plan ? '操作贴与行程贴均为  40 × 38 mm' : '日常操作贴与组队操作贴均为  40 × 38 mm',
    170,
    49,
    2.75,
    75,
    sheetSub,
    'right',
    600
  )
  return part
}

export function partsOnPage(caption = '', edition = 'C2', plan = null) {
  const parts = []
  const add = (id, view, x, y, w, h, cut = false) => parts.push({ id, view, x, y, w, h, cut })
  add('heading', banner(edition, plan), 16, 12, 178, 23)
  for (const [i, model] of printModels(edition).entries()) {
    const cx = 58 + 94 * i
    const [w, h] = passSize(model)
    const front = canvas()
    if (plan) drawAgendaFace(front, model, plan.rows, plan.show, 20)
    else drawInsert(front, model, 20, caption)
    add(model, front, cx - w / 2, 101 - h / 2, w, h, true)
    for (const [j, mode] of ['daily', plan ? 'agenda' : 'team'].entries()) {
      const label =
        mode === 'agenda'
          ? drawAgendaLabel(canvas(), model, plan.rows)
          : drawLegend(canvas(), model, mode, 20)
      add(model + '-' + mode, label, cx - 43 + 46 * j, 174, 40, 38, true)
    }
  }
  add('notes', notes(edition, plan), 16, 223, 178, 52)
  return parts
}

const u8 = (t) => new TextEncoder().encode(t)
async function raster(view) {
  const { width: w, height: h } = view
  if (typeof CompressionStream === 'function') {
    // Strip alpha against the opaque white/ink background. Process one part at a time.
    const rgba = view.getContext('2d').getImageData(0, 0, w, h).data
    const rgb = new Uint8Array(w * h * 3)
    for (let i = 0, j = 0; i < rgba.length; i += 4) {
      rgb[j++] = rgba[i]
      rgb[j++] = rgba[i + 1]
      rgb[j++] = rgba[i + 2]
    }
    const out = new Blob([rgb]).stream().pipeThrough(new CompressionStream('deflate'))
    return ['FlateDecode', new Uint8Array(await new Response(out).arrayBuffer())]
  }
  // Some engines defer every toBlob callback to a separate idle period.
  // Encode a single cropped piece at a time and yield between them.
  const uri = view.toDataURL('image/jpeg', 0.99)
  const head = 'data:image/jpeg;base64,'
  if (!uri.startsWith(head)) throw Error('浏览器不能编码此次打印所需的 JPEG')
  const binary = atob(uri.slice(head.length))
  const jpg = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) jpg[i] = binary.charCodeAt(i)
  await new Promise((resolve) => setTimeout(resolve, 0))
  return ['DCTDecode', jpg]
}

const pt = (mm) => +((mm * 72) / 25.4).toFixed(5)
export { tools as printTools }
export async function printSheet(caption = '', edition = 'C2', plan = null) {
  return pdfPage(partsOnPage(caption, edition, plan))
}
export async function pdfPage(parts) {
  const index = parts.map((_, i) => '/I' + i + ' ' + (i + 5) + ' 0 R').join(' ')
  const body = [
    '<< /Type /Catalog /Pages 2 0 R /ViewerPreferences << /PrintScaling /None >> >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' +
      pt(210) +
      ' ' +
      pt(297) +
      '] /Resources << /XObject << ' +
      index +
      ' >> >> /Contents 4 0 R >>',
    null,
  ]
  let ops = ''
  function stream(data, head = '') {
    return new Blob(['<< ' + head + ' /Length ' + data.length + ' >>\nstream\n', data, '\nendstream'])
  }
  for (const [i, p] of parts.entries()) {
    const { view, x, y, w, h, cut } = p
    const [filter, bytes] = await raster(view)
    body.push(
      stream(
        bytes,
        '/Type /XObject /Subtype /Image /Width ' +
          view.width +
          ' /Height ' +
          view.height +
          ' /BitsPerComponent 8 /ColorSpace /DeviceRGB /Filter /' +
          filter
      )
    )
    ops += 'q ' + pt(w) + ' 0 0 ' + pt(h) + ' ' + pt(x) + ' ' + pt(297 - y - h) + ' cm /I' + i + ' Do Q\n'
    if (!cut) continue
    ops += '0.12 0.19 0.22 RG 0.31 w\n'
    const inset = p.inset ?? (p.id.includes('-') ? 0 : 0.05)
    const line = (a, b, c, d) => pt(a) + ' ' + pt(297 - b) + ' m ' + pt(c) + ' ' + pt(297 - d) + ' l S\n'
    for (const dx of [-1, 1])
      for (const dy of [-1, 1]) {
        const X = x + (dx < 0 ? inset : w - inset),
          Y = y + (dy < 0 ? inset : h - inset)
        ops += line(X + dx * 0.65, Y, X + dx * 2.6, Y)
        ops += line(X, Y + dy * 0.65, X, Y + dy * 2.6)
      }
    if (p.fold) {
      // Side ticks only. A full-width line would spoil the keepsake.
      ops += '0.89 0.32 0.13 RG 0.54 w\n'
      for (const dx of [-1, 1]) {
        const a = x + (dx > 0 ? w : 0)
        ops += line(a + dx * 0.45, y + p.fold, a + dx * 2.45, y + p.fold)
      }
    }
  }
  body[3] = stream(u8(ops))
  const chunks = [u8('%PDF-1.4\n%'), new Uint8Array([200, 201, 202, 203, 10])]
  let offset = chunks[0].length + chunks[1].length,
    records = '0000000000 65535 f \n'
  for (const [i, entry] of body.entries()) {
    const obj = new Blob([String(i + 1) + ' 0 obj\n', entry, '\nendobj\n'])
    records += String(offset).padStart(10, '0') + ' 00000 n \n'
    offset += obj.size
    chunks.push(obj)
  }
  chunks.push(
    'xref\n0 ' +
      (body.length + 1) +
      '\n' +
      records +
      'trailer\n<< /Size ' +
      (body.length + 1) +
      ' /Root 1 0 R >>\nstartxref\n' +
      offset +
      '\n%%EOF\n'
  )
  return new Blob(chunks, { type: 'application/pdf' })
}
