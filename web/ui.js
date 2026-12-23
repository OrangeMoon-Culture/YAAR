export const $ = (selector, root = document) => root.querySelector(selector)
export const all = (selector, root = document) => Array.from(root.querySelectorAll(selector))
export const e = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]
  )
export const attr = e
export const checked = (on) => (on ? ' checked' : '')
export const selected = (on) => (on ? ' selected' : '')
export const muted = (s) => `<span class="muted">${e(s)}</span>`
export const SWATCHES = [
  '#e7eff4',
  '#21b3bc',
  '#f39943',
  '#9162c2',
  '#3a9f75',
  '#e25564',
  '#d4ad38',
  '#5b79c5',
]
export const COLOR_NAMES = ['月白', '冰蓝', '琥珀', '紫藤', '薄荷', '玫红', '柠黄', '钴蓝']
export const TOPICS = ['交换小物', '合影', '盖章', '结伴']
export const MODES_NOTE = [
  '停止收发，保留记录',
  '只广播，可被雷达发现',
  '主动记录附近通行证',
  '跟随同款灯效的节奏',
  '只收发同队信号',
  '播发活动签到编号',
  '独行时停止相遇广播和扫描，不新增相遇、书签或计时记录。',
]
export const MODEL_NAMES = {
  AK50: '明日方舟',
  EF47: '终末地',
  AK50D: '明日方舟 · 侧灯',
  EF47D: '终末地 · 侧灯',
  AK50E: '明日方舟 · 逐光',
  EF47E: '终末地 · 逐光',
}
export const BLANK = '暂无'
export const signals = ['无', '集合', '已就位', '合影', '等一下']
const paths = {
  home: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  journal: 'M4 6a2 2 0 012-2h13v16H6a2 2 0 010-4h13 M4 6v12 M8 4v12 M12 8h4',
  users:
    'M15 20v-2a4 4 0 00-4-4H7a4 4 0 00-4 4v2 M13 7a4 4 0 11-8 0 4 4 0 018 0 M16 4a3.5 3.5 0 010 7 M18 14q4 1 3 6',
  paper: 'M4 4h16v16H4z M7 8h9 M7 11h6 M7 16h4 M15 14h2v2h-2z',
  camera: 'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  lab: 'M3 12h4l3-8 4 16 3-8h4',
  person: 'M16 8a4 4 0 11-8 0 4 4 0 018 0 M4 21v-2q0-5 8-5t8 5v2z',
  compass: 'M22 12a10 10 0 11-20 0 10 10 0 0120 0 M16 8l-3 5-5 3 3-5z',
  bell: 'M4 17h16l-2-3V9a6 6 0 00-12 0v5z M10 20q2 2 4 0 M12 2v1',
  arrow: 'M4 12h16 M14 6l6 6-6 6',
  right: 'M9 5l7 7-7 7',
  down: 'M5 9l7 7 7-7',
  swap: 'M3 8h17l-4-4 M21 16H4l4 4',
  close: 'M5 5l14 14 M5 19L19 5',
  sync: 'M5 6a9 9 0 0115 4 M20 5v5h-5 M19 18a9 9 0 01-15-4 M4 19v-5h5',
  pin: 'M19 10q0 4-7 12-7-8-7-12a7 7 0 1114 0 M14 10a2 2 0 11-4 0 2 2 0 014 0',
  map: 'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16',
  radar: 'M12 2a10 10 0 1010 10 M12 6a6 6 0 106 6 M12 12l8-8 M13 12a1 1 0 11-2 0 1 1 0 012 0',
  bluetooth: 'M5 6l14 12-7 4V2l7 4L5 18',
  battery: 'M3 7h16v10H3z M22 10v4 M6 10v4 M9 10v4 M12 10v4',
  signal: 'M4 18v2 M9 13v7 M14 8v12 M19 3v17',
  chip: 'M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3',
  tune: 'M3 7h4 M11 7h10 M3 17h10 M17 17h4 M11 7a2 2 0 11-4 0 2 2 0 014 0 M17 17a2 2 0 11-4 0 2 2 0 014 0',
  gear: 'M10 2h4l1 3 3-1 2 3-1 3 3 1v3l-3 1 1 3-3 2-3-1-1 3h-3l-1-3-3 1-2-3 1-3-3-1v-3l3-1-1-3 3-2 2 1z M15 12a3 3 0 11-6 0 3 3 0 016 0',
  plus: 'M12 4v16 M4 12h16',
  check: 'M4 13l5 5L20 6',
  circle: 'M22 12a10 10 0 11-20 0 10 10 0 0120 0 M8 12l3 3 5-6',
  clock: 'M22 12a10 10 0 11-20 0 10 10 0 0120 0 M12 6v6l4 2',
  alert: 'M12 3L2 20h20z M12 9v4 M12 16v.4',
  bookmark: 'M6 3h12v18l-6-4-6 4z',
  star: 'M12 2l3 7 7 .5-5.5 5L18 22l-6-4-6 4 1.5-7.5-5.5-5L9 9z',
  heart: 'M12 21C8 17 1 13 2 8Q4 1 12 6 20 1 22 8C23 13 16 17 12 21z',
  medal: 'M6 3l4 7h4l4-7 M10 3l2 3 2-3 M18 15a6 6 0 11-12 0 6 6 0 0112 0 M12 13v4 M10 15h4',
  link: 'M10 14l4-4 M13 7l2-2a4 4 0 016 6l-4 4q-3 3-6 0 M11 17l-2 2a4 4 0 01-6-6l4-4q3-3 6 0',
  eye: 'M2 12q10-15 20 0-10 15-20 0z M15 12a3 3 0 11-6 0 3 3 0 016 0',
  edit: 'M4 16L17 3l4 4L8 20l-5 1z M14 6l4 4 M12 21h9',
  lock: 'M5 10h14v11H5z M8 10V7a4 4 0 018 0v3 M12 14v3',
  upload: 'M12 16V3 M6 9l6-6 6 6 M4 16v4h16v-4',
  download: 'M12 3v13 M6 10l6 6 6-6 M4 16v4h16v-4',
  save: 'M4 3h13l4 4v14H4z M9 3v6h7V3 M8 21v-7h9v7',
  bin: 'M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
  offline: 'M3 3l18 18 M5 7l-2 2 M8 6q7-3 13 3 M6 13q2-2 5-2 M16 12l2 1 M10 17q2-2 4 0 M12 20v.1',
  info: 'M22 12a10 10 0 11-20 0 10 10 0 0120 0 M12 11v6 M12 7v.1',
  exit: 'M10 4H4v16h6 M10 12h11l-5-5 M21 12l-5 5',
  more: 'M4 12h1 M11 12h1 M18 12h1',
  play: 'M6 4l14 8-14 8z',
  stop: 'M8 5v14 M16 5v14',
  light: 'M5 10a7 7 0 1114 0q0 3-4 6H9q-4-3-4-6 M9 19h6 M11 22h2',
  target:
    'M20 12a8 8 0 11-16 0 8 8 0 0116 0 M2 12h4 M18 12h4 M12 2v4 M12 18v4 M13 12a1 1 0 11-2 0 1 1 0 012 0',
  search: 'M17 10a7 7 0 11-14 0 7 7 0 0114 0 M15 15l6 6',
  calendar: 'M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18',
  file: 'M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 17h5',
  badge: 'M5 3h14v18H5z M9 6h6 M13 11a1 1 0 11-2 0 1 1 0 012 0 M9 17q3-5 6 0',
}
export function icon(name, n = 19, cls = '') {
  return `<svg class="ico ${cls}" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name] || paths.info}"/></svg>`
}
export function button(action, label, ico, cls = '', extra = '') {
  return `<button type="button" class="btn ${cls}" data-action="${attr(action)}" ${extra}>${ico ? icon(ico, 17) : ''}${e(label)}</button>`
}
export function tiny(action, label, ico, extra = '', cls = '') {
  return `<button type="button" class="mini ${cls}" aria-label="${attr(label)}" title="${attr(label)}" data-action="${attr(action)}" ${extra}>${icon(ico)}</button>`
}
export function empty(note, ico = 'journal', cta = '') {
  return `<div class="empty">${icon(ico, 28)}<p>${e(note)}</p>${cta}</div>`
}
export function title(text, detail = '', right = '') {
  return `<div class="section-head"><div><h2>${e(text)}</h2>${detail ? `<p>${e(detail)}</p>` : ''}</div>${right}</div>`
}
export function avatar(p, size = 42) {
  return `<span class="avatar" aria-hidden="true" style="--tone:${SWATCHES[p?.color] || '#85959e'};--size:${size}px">${e(Array.from(p?.nickname || '·')[0])}</span>`
}
export function field(label, name, value = '', max = 32, type = 'text', extra = '') {
  return `<label class="field"><span>${e(label)}</span><input type="${type}" name="${name}" value="${attr(value)}" maxlength="${max}" ${extra}></label>`
}
export function toggle(name, label, description, on, extra = '') {
  return `<label class="row toggle"><span><b>${e(label)}</b>${description ? `<small>${e(description)}</small>` : ''}</span><input type="checkbox" name="${name}"${checked(on)} ${extra}></label>`
}
export function swatches(color, name = 'color') {
  return `<div class="swatches">${SWATCHES.map((tone, i) => `<label title="${COLOR_NAMES[i]}"><input type="radio" name="${name}" aria-label="${COLOR_NAMES[i]}" value="${i}" style="--tone:${tone}" ${checked(color === i)}></label>`).join('')}</div>`
}
export function submit(label, ico = 'check') {
  return `<button type="submit" class="btn orange">${icon(ico, 17)}${e(label)}</button>`
}
export function hint(text, ico = 'info', cls = '') {
  return `<p class="hint ${cls}">${icon(ico, 18)}<span>${e(text)}</span></p>`
}
export const pad = (n) => String(n).padStart(2, '0')
export function dateParts(s = Date.now() / 1000) {
  const date = new Date(s * 1000)
  return [
    date.getFullYear(),
    pad(date.getMonth() + 1),
    pad(date.getDate()),
    pad(date.getHours()),
    pad(date.getMinutes()),
  ]
}
export function clock(s) {
  return s ? dateParts(s).slice(3).join(':') : '时间未知'
}
export function date(s, year = false) {
  return s
    ? dateParts(s)
        .slice(year ? 0 : 1, 3)
        .join('.')
    : '日期未知'
}
export function stamp(s) {
  return s ? date(s) + ' ' + clock(s) : '时间未知'
}
export function day(s) {
  return !s ? '未校时' : date(s, true) === date(Date.now() / 1000, true) ? '今天' : date(s)
}
export function kpi(label, value, suffix = '', ico = '') {
  return `<div class="metric"><small>${ico ? icon(ico, 15) : ''}${e(label)}</small><strong>${e(value)}</strong><span>${e(suffix)}</span></div>`
}
export function tabs(choices, active, action) {
  return `<div class="tabs">${Object.entries(choices)
    .map(
      ([k, v]) =>
        `<button data-action="${action}" data-key="${attr(k)}" class="${k === active ? 'active' : ''}" aria-pressed="${k === active}">${e(v)}</button>`
    )
    .join('')}</div>`
}
export function downloadFile(name, body, type = 'application/json') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([body], { type }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 20000)
}
export function renderFile(name, object) {
  downloadFile(name, JSON.stringify(object, null, 2) + '\n')
}
