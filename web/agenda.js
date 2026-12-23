// Only UTC minutes, lead choices and the haptic-only flag enter the protocol.
// Optional names live in this tab's memory and explicitly requested artwork.
import { $, all, e, attr, button, tiny, hint, submit, toggle, date, clock, stamp, dateParts } from './ui.js'
import { agendaBytes, LEADS, equal } from './wire.js'
import { drawAgendaFace, drawAgendaLabel } from './insert.js'
import { blankPaper, pack, unpack } from './paper.js'

const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || '本地时间'
const digits = (n) => String(n).padStart(2, '0')
export const localMinute = (s) => dateParts(s).slice(0, 3).join('-') + 'T' + clock(s)
export function parseLocal(text) {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(text)) throw Error('请填完整日期和时刻')
  const t = new Date(text).getTime() / 1000
  if (!Number.isSafeInteger(t) || localMinute(t) !== text) throw Error('本地日期或时刻不存在，请检查夏令时')
  // Detect repeated local minutes by trying both offsets from the surrounding days.
  for (const other of [t - 86400, t + 86400]) {
    const delta = new Date(other * 1000).getTimezoneOffset() - new Date(t * 1000).getTimezoneOffset()
    if (delta && localMinute(t + delta * 60) === text)
      throw Error('本地时钟在这里重复，请换一个时刻或用含时区的命令行')
  }
  return t
}
export function shortTitle(value) {
  const text = String(value || '')
    .normalize('NFC')
    .replace(/[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]/g, '')
    .trim()
  const glyphs =
    typeof Intl.Segmenter === 'function'
      ? Array.from(new Intl.Segmenter('zh', { granularity: 'grapheme' }).segment(text), (s) => s.segment)
      : Array.from(text)
  if (glyphs.length > 8 || text.length > 48) throw Error('名称最多 8 个字')
  return text
}
export function upcoming(plan) {
  const mask = plan.skipped | plan.dispatched,
    items = []
  for (const [i, row] of plan.rows.entries()) {
    if (!(mask & (1 << i))) items.push({ index: i, at: row.start, lead: false })
    if (row.lead && !(mask & (1 << (i + 5))))
      items.push({ index: i, at: row.start - row.lead * 60, lead: true })
  }
  return items.sort((a, b) => a.at - b.at || Number(a.lead) - Number(b.lead) || a.index - b.index)
}
export function agendaWarning(a) {
  if (a.error) return '行程记录异常，提醒已停用。请清除后重设。'
  if (a.cleanup) return '旧副本清理尚未完成。请充电后重试保存或清除。'
  if (!a.clock || a.conflict) return '时钟未同步，行程暂停。请检查手机时间并重新连接。'
  if (a.issued > a.epoch) return '设备时间早于写入时间，请检查时钟。'
  if (a.paused) return '挂件已暂停。恢复模式并断开连接后才会提醒。'
  if (!a.motor && (a.dark || !a.lights)) return '当前没有可用的提醒方式。请检查振动设置、供电和诊断。'
  if (!a.backup) return '当前依靠运行时钟，重启后请重新校时。'
  if (!a.motor) return '目前只会亮灯。请在设备设置中开启振动并检查供电。'
  if (!a.lights && !a.dark) return '灯环暂时不可用，当前只能振动。'
  return ''
}
export function agendaSummary(a) {
  const next = upcoming(a)[0],
    warn = agendaWarning(a)
  return {
    title: a.rows.length ? '离线行程 · ' + a.rows.length + ' 场' : '离线行程',
    text:
      warn ||
      (next
        ? '第 ' + (next.index + 1) + ' 场 · ' + stamp(next.at) + ' ' + (next.lead ? '出发' : '开场')
        : a.rows.length
          ? '查看提醒进度'
          : '用五对灯提醒出发和开场'),
    warning: !!warn,
  }
}
export function agendaIssues(rows) {
  const found = []
  for (let i = 1; i < rows.length; i++) {
    const leave = rows[i].start - rows[i].lead * 60
    if (leave < rows[i - 1].start)
      found.push('第 ' + (i + 1) + ' 场要在第 ' + i + ' 场开场前出发，可能赶不上两场。')
  }
  const sorted = upcoming({ rows })
  if (sorted.some((r, i) => i && sorted[i - 1].at === r.at))
    found.push('有提醒撞在同一分钟。先提示开场，再依次提示出发。')
  return found
}
// Preserve in-progress edits if the hardware closes the session after 180 s
// without a command. Never replay a write on reconnect. The user reviews it.
export function interrupted(d, form) {
  const s = d.session?.state
  if (!s?.unit || !s.agenda || !form) return
  d.agendaDraft = { ...readDraft(form, false), unit: s.unit, zone: zone() }
}
export function reconcile(d) {
  const s = d.session?.state
  if (
    !s?.unit ||
    !s.agenda ||
    (d.agendaNames && s.unit !== d.agendaNames.unit) ||
    (d.agendaDraft && (s.unit !== d.agendaDraft.unit || d.agendaDraft.zone !== zone()))
  )
    forgetAgenda(d)
  else namedRows(d)
}
export function forgetAgenda(d, includeDraft = true) {
  d.agendaNames = null
  if (includeDraft) d.agendaDraft = null
  for (const [i, c] of d.paper.cards.entries())
    if (c.agendaUnit) {
      c.image?.close()
      c.raw?.fill(255)
      d.paper.cards[i] = blankPaper().cards[i]
    }
}
export function namedRows(d) {
  const s = d.session.state,
    a = s.agenda,
    cache = d.agendaNames
  const ok =
    cache?.unit === s.unit && cache.issued === a.issued && equal(cache.bytes, agendaBytes(a.rows, a.dark))
  if (!ok && cache) forgetAgenda(d, false)
  return a.rows.map((r, i) => ({
    ...r,
    title: ok ? cache.titles[i] : '',
    date: date(r.start),
    clock: clock(r.start),
  }))
}
export function remember(d, rows) {
  const s = d.session.state,
    a = s.agenda
  const names = rows.map((r) => shortTitle(r.title))
  const bytes = agendaBytes(a.rows, a.dark)
  const old = d.agendaNames
  if (
    old &&
    (old.unit !== s.unit ||
      old.issued !== a.issued ||
      !equal(old.bytes, bytes) ||
      names.some((n, i) => n !== old.titles[i]))
  )
    forgetAgenda(d)
  d.agendaDraft = null
  d.agendaNames = { unit: s.unit, issued: a.issued, bytes, titles: names }
}
export function samples(epoch) {
  const t = Math.floor(epoch / 60) * 60
  return ['北门领号', '舞台合照', '交换小卡', '签售入场', '散场集合'].map((title, i) => ({
    title,
    start: t + [5, 35, 75, 135, 190][i] * 60,
    lead: [3, 10, 15, 20, 5][i],
  }))
}
const blank = (now, lead = 10) => ({ title: '', start: Math.ceil((now + 1800) / 300) * 300, lead })
const stateAt = (a, i) => (a.dispatched & (1 << i) ? '已发起' : a.skipped & (1 << i) ? '已错过' : '待提醒')
const status = (a, i) =>
  '<span class="ag-tag ' +
  (a.dispatched & (1 << i) ? 'sent' : a.skipped & (1 << i) ? 'missed' : '') +
  '">' +
  stateAt(a, i) +
  '</span>'
const details = (a) =>
  '<div class="ag-state"><span>' +
  e(zone()) +
  ' · ' +
  e(stamp(a.epoch)) +
  '</span><span>' +
  [a.dark ? '仅振动' : a.lights ? '灯光' : '', a.motor && !a.dark ? '振动' : ''].filter(Boolean).join(' + ') +
  '</span></div>'

export function overview(d, verified = false) {
  const s = d.session.state,
    a = s.agenda,
    rows = namedRows(d),
    warn = agendaWarning(a)
  const next = upcoming(a)[0]
  const when = next
    ? '第 ' + (next.index + 1) + ' 场  ' + stamp(next.at) + '  ' + (next.lead ? '出发' : '开场')
    : '本次行程已结束'
  return `<div class="stack ag-overview">
 ${details(a)}
 ${verified ? hint('已逐项回读。配置连接期间暂停提示，断开后生效。', 'check') : ''}
 ${warn ? hint(warn, 'alert', 'warn') : ''}
 ${
   a.error || !rows.length
     ? ''
     : `
 <section class="ag-schedule">
 <div class="ag-next"><small>${next ? '下一次提醒' : '行程进度'}</small><b>${e(when)}</b></div>
 <ol>${rows
   .map(
     (r, i) => `<li>
  <span class="ag-pin">${digits(i + 1)}</span>
  <div class="ag-stop"><b>${e(r.title || '第 ' + (i + 1) + ' 场')}</b><small>${e(r.date)} · ${r.lead ? '提前 ' + r.lead + ' 分钟' : '仅开场'}</small></div>
  <div class="ag-line">${r.lead ? `<span>${date(r.start - r.lead * 60) === r.date ? '' : e(date(r.start - r.lead * 60)) + ' '}${clock(r.start - r.lead * 60)} 出发</span>${status(a, i + 5)}` : '<span>不提前提醒</span>'}</div>
  <div class="ag-line"><span>${r.clock} 开场</span>${status(a, i)}</div>
 </li>`
   )
   .join('')}</ol></section>
 ${agendaIssues(rows)
   .map((t) => hint(t, 'clock', 'warn'))
   .join('')}
 <div class="actions">
 ${button('disconnect', a.paused ? '断开连接' : '断开并启用', 'bluetooth', 'orange')}
 ${button('agenda-edit', '编辑行程', 'edit')}
 ${s.next ? button('solo', '查下一声', 'offline') : ''}
 ${d.version?.demo && next ? button('agenda-try', '去试验台演练', 'lab') : ''}
 </div>
 <small>已发起指固件已提交提醒。连接、暂停、低电或忙碌持续 45 秒时可能错过。已发起和已错过的项目不会因重启而重复。</small>
 <details class="ag-art"><summary>制作行程贴和电子纸草稿</summary>
 <div class="stack">
 <div class="ag-preview">
  <canvas id="ag-face" aria-label="正面行程垫纸"></canvas>
  <div><canvas id="ag-label" aria-label="自用行程贴"></canvas>
   <small>背贴 40 × 38 mm<br>可单独收入钱包</small></div>
  <div><canvas id="ag-paper" aria-label="电子纸单色行程草稿"></canvas>
   <small>电子纸 200 × 200</small></div>
 </div>
 ${toggle('agPublic', '把时间和名称也印在正面', '默认正面只印序号，行程贴和电子纸草稿始终含详情。', false)}
 <div class="actions">${button('agenda-print', '下载 A4 裁切图', 'download', 'orange')}${button('agenda-paper', '放入纸卡编辑器', 'paper')}</div>
 <small>图纸在本机生成，打印请用实际大小。电子纸需要另行写入和刷新。</small></div></details>
 <small>名称只在本标签页临时保留，刷新或切换挂件后需要重新填写。</small>`
 }
 <div class="actions">
 ${button('agenda-clear', '清除行程', 'bin', 'small danger')}
 ${button('agenda', '重新读取', 'sync', 'small')}
 </div>
 </div>`
}
export function editRow(r, i) {
  return `<div class="ag-edit-row">
  <b class="ag-pin">${digits(i + 1)}</b>
  <label class="field ag-time"><span>第 ${i + 1} 场 · 开场</span><input type="datetime-local" name="agTime${i}" value="${attr(r.local ?? localMinute(r.start))}" step="60" required></label>
  <label class="field ag-lead"><span>提前提醒</span><select name="agLead${i}" aria-label="第 ${i + 1} 场提前提醒">${LEADS.map((n) => `<option value="${n}" ${n === r.lead ? 'selected' : ''}>${n ? n + ' 分钟' : '不提前'}</option>`).join('')}</select></label>
  <label class="field ag-title"><span>本地名称 · 可选</span><input name="agName${i}" aria-label="第 ${i + 1} 场本地名称" autocomplete="off" spellcheck="false" maxlength="48" placeholder="最多 8 个字" value="${attr(r.title)}"></label>
  ${tiny('agenda-remove', '移除第 ' + (i + 1) + ' 场', 'close', 'data-row="' + i + '"')}
  <small class="ag-depart"></small></div>`
}
export function editor(d) {
  const s = d.session.state,
    a = s.agenda,
    now = a.epoch || Math.floor(Date.now() / 1000)
  const has = a.rows.length > 0,
    draft = d.agendaDraft,
    rows = draft?.rows || (has ? namedRows(d) : [blank(now)])
  const warn = agendaWarning(a)
  return `<form class="stack ag-form" data-form="agenda" autocomplete="off">
  <div class="ag-intro"><b>从上往下，一对灯对应一场</b><small>出发时慢呼吸，振一次。开场时常亮，振两次。</small>
  <span>${e(zone())} · 挂件 ${e(stamp(a.epoch))}</span></div>
  ${warn ? hint(warn, 'alert', 'warn') : ''}
  ${draft ? hint('上次编辑时连接中断。这里恢复的是同一台挂件的临时草稿。请核对后再写入，也可以先读取设备进度。', 'info', 'warn') + button('agenda-abandon', '舍弃草稿，读取设备', 'sync', 'small') : ''}
  <div class="ag-fields">${rows.map(editRow).join('')}</div>
  <div class="actions">
   ${button('agenda-add', '再加一场', 'plus', 'small')}
   ${button('agenda-sort', '按时间排好', 'clock', 'small')}
   ${has ? button('agenda-future', '只留未开场的', 'arrow', 'small') : button('agenda-sample', '填入五场示例', 'star', 'small')}
  </div>
  <p class="ag-notice" role="status"></p>
  ${toggle('agDark', '行程只振动', '关闭本次提醒的灯光。请先在设备设置中启用振动。', draft?.dark ?? a.dark)}
  <small>最多五场，限今后 48 小时，首尾相隔不超过 24 小时。最早一次提醒至少留出 15 秒。名称只在当前标签页使用，不会随提醒写入挂件或上传。</small>
  <div class="actions end">
   ${button(has && !draft ? 'agenda' : 'close', draft ? '关闭' : has ? '返回进度' : '取消')}
   ${submit(has ? '替换整份行程' : '写入并核对')}
  </div>
 </form>`
}
export function readDraft(form, strict = true) {
  const data = new FormData(form)
  const rows = all('.ag-edit-row', form).map((_, i) => {
    const local = data.get('agTime' + i),
      lead = Number(data.get('agLead' + i)),
      title = data.get('agName' + i)
    if (!strict) return { local, lead, title }
    try {
      return { start: parseLocal(local), lead, title: shortTitle(title) }
    } catch (err) {
      throw Error('第 ' + (i + 1) + ' 场 · ' + err.message)
    }
  })
  return { rows, dark: data.has('agDark') }
}
export function validate(plan, a, config) {
  const { rows, dark } = plan
  if (!rows.length) throw Error('请添加至少一场')
  if (a.error || !a.clock || a.conflict) throw Error(agendaWarning(a))
  if (dark && !(config.options & 2)) throw Error('请先在设备设置中开启振动')
  const unchanged = equal(agendaBytes(rows, dark), agendaBytes(a.rows, a.dark))
  if (!unchanged) agendaBytes(rows, dark, a.epoch)
  return unchanged
}
export function live(form, s) {
  const elements = all('.ag-edit-row', form)
  const notice = $('.ag-notice', form)
  $('[data-action="agenda-add"]', form).disabled = elements.length >= 5
  $('[data-action="agenda-sort"]', form).disabled = elements.length < 2
  elements.forEach((row, i) => {
    $('button', row).disabled = elements.length === 1
    const slot = $('.ag-depart', row)
    try {
      const t = parseLocal($('input[type="datetime-local"]', row).value),
        lead = Number($('select', row).value)
      slot.textContent = lead ? stamp(t - lead * 60) + ' 出发' : '仅在开场时提醒'
    } catch {
      slot.textContent = '检查日期和时刻'
    }
  })
  let text = ''
  try {
    const draft = readDraft(form)
    validate(draft, s.agenda, s.cfg)
    text = agendaIssues(draft.rows).join(' ')
  } catch (err) {
    text = err.message
  }
  notice.hidden = !text
  notice.textContent = text
}
export function adjust(form, action, id, s) {
  let rows = readDraft(form, false).rows,
    idx = 0
  if (action === 'agenda-add') {
    if (rows.length >= 5) return
    idx = rows.length
    const t = parseLocal(rows[idx - 1].local)
    rows.push(blank(t, rows[idx - 1].lead))
  } else if (action === 'agenda-remove') {
    if (rows.length <= 1) return
    rows.splice(id, 1)
    idx = Math.min(id, rows.length - 1)
  } else if (action === 'agenda-sort') {
    rows = readDraft(form).rows.sort((a, b) => a.start - b.start)
  } else if (action === 'agenda-future') {
    const cut = s.agenda.epoch + 15
    rows = readDraft(form).rows.filter((r) => r.start >= cut)
    for (const r of rows) if (r.start - 60 * r.lead < cut) r.lead = 0
    if (!rows.length) rows = [blank(s.agenda.epoch)]
  } else if (action === 'agenda-sample') rows = samples(s.agenda.epoch)
  $('.ag-fields', form).innerHTML = rows.map(editRow).join('')
  live(form, s)
  $('[name="agTime' + idx + '"]', form).focus()
}

export function drawAgendaPaper(canvas, rows) {
  canvas.width = canvas.height = 200
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const write = (v, x, y, size, max, center = false) => {
    ctx.font = 'bold ' + size + 'px Arial, "Microsoft YaHei", sans-serif'
    ctx.textBaseline = 'middle'
    ctx.textAlign = center ? 'center' : 'left'
    ctx.fillText(String(v), x, y, max)
  }
  ctx.fillStyle = 'white'
  ctx.fillRect(0, 0, 200, 200)
  ctx.fillStyle = 'black'
  ctx.fillRect(0, 0, 200, 30)
  ctx.fillStyle = 'white'
  write('行程', 7, 16, 19, 40)
  const changed = rows.findIndex((r) => r.date !== rows[0].date)
  write(
    rows[0].date + (changed > 0 ? '   第 ' + (changed + 1) + ' 场起 ' + rows[changed].date : ''),
    58,
    16,
    15,
    136
  )
  for (const [i, r] of rows.entries()) {
    const y = 47 + i * 33
    ctx.fillStyle = 'black'
    ctx.fillRect(4, y - 10, 20, 20)
    if (i < 4) ctx.fillRect(5, y + 16, 190, 1)
    write(r.clock, 30, y + 1, 20, 55)
    write(r.title || '第 ' + (i + 1) + ' 场', 90, y + 1, 17, 106)
    ctx.fillStyle = 'white'
    write(i + 1, 14, y + 1, 16, 18, true)
  }
  const raw = pack(ctx.getImageData(0, 0, 200, 200).data)
  ctx.putImageData(new ImageData(unpack(raw), 200, 200), 0, 0)
  return raw
}
export function paint(d) {
  if (!$('#ag-face')) return
  const rows = namedRows(d),
    model = d.session.state.model
  drawAgendaFace($('#ag-face'), model, rows, $('[name="agPublic"]').checked, 10)
  drawAgendaLabel($('#ag-label'), model, rows, 10)
  drawAgendaPaper($('#ag-paper'), rows)
}
