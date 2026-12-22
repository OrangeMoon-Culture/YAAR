// Private grouping is deliberately separate from the anonymous collectible renderer.
import { date, pad, clock, title, tiny, button, icon, empty, hint, e, attr } from './ui.js'

export function localDate(seconds = Date.now() / 1000) {
  const t = new Date(seconds * 1000)
  return t.getFullYear() + '-' + pad(t.getMonth() + 1) + '-' + pad(t.getDate())
}
export function dayRange(iso) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) throw new Error('请选择一天')
  const [y, m, d] = iso.split('-').map(Number)
  const start = new Date(y, m - 1, d).getTime() / 1000
  if (y < 1970 || y > 2099 || localDate(start) !== iso) throw new Error('日期无效')
  return { start, end: new Date(y, m - 1, d + 1).getTime() / 1000 }
}
export function chapters(items) {
  const events = items.filter((e) => e.stamp > 0).sort((a, b) => a.stamp - b.stamp || a.id - b.id)
  const result = []
  let group
  for (const item of events) {
    if (!group || item.kind === 5 || item.stamp - group.end >= 2700) {
      group = { start: item.stamp, end: item.stamp, items: [] }
      result.push(group)
    }
    group.end = item.stamp
    group.items.push(item)
  }
  return result
}
export function totals(items) {
  return {
    meets: items.filter((t) => t.kind >= 1 && t.kind <= 3).length,
    touches: items.filter((t) => t.kind === 2 && t.mutual).length,
    places: items.filter((t) => t.kind === 4 && t.validated).length,
    marks: items.filter((t) => t.kind === 5).length,
  }
}
export async function loadReview(api, iso) {
  const range = dayRange(iso)
  let before
  const items = []
  do {
    const data = await api('history', { limit: 100, ...range, before })
    if (before && data.before && before <= data.before) throw new Error('站点分页错误')
    items.push(...data.items)
    before = data.before
  } while (before)
  return { iso, items, groups: chapters(items), summary: totals(items) }
}
export function review(r) {
  const c = r.summary
  return `<div class="stack">
    <form data-form="review-day" class="row">
      <input aria-label="回看日期" type="date" name="day" value="${attr(r.iso)}" required max="${localDate()}">
      <button type="submit" class="btn">${icon('calendar')}换一天</button>
    </form>
    ${
      r.items.length
        ? `<div class="ticket-layout">
      <canvas id="ticket" width="800" height="800" aria-label="数字票根预览"></canvas>
      <div class="stack">
        ${title('回声票根', c.meets + ' 次相遇 · ' + c.touches + ' 次双向贴贴')}
        <p>图案取自四个汇总数字。导出不含日期、地点、昵称、设备标识或备注。</p>
        ${button('ticket-save', '保存为图片', 'download', 'orange')}
        ${button('ticket-paper', '放到纸卡编辑器', 'paper')}
      </div>
    </div>
    ${title('这一天的片段', '按本机日期，遇到书签或空档至少 45 分钟就另起一段。')}
    ${r.groups
      .map(
        (part, i) => `<details class="box" ${i === 0 ? 'open' : ''}>
      <summary>${clock(part.start)} — ${clock(part.end)} · ${part.items.length} 条</summary>
      ${part.items
        .map(
          (
            t
          ) => `<button class="log-row" data-action="event" data-id="${t.id}">${icon(['', 'radar', 'heart', 'users', 'pin', 'bookmark', 'clock'][t.kind], 16)}
      <span class="log-body"><b>${e(t.peer?.nickname || t.title || ['', '普通相遇', '贴贴', '同队', '灯塔', '书签', '计时'][t.kind])}</b><small>${e(t.note)}</small></span>
      <small>${t.own ? '' : '约'}${clock(t.stamp)}</small>${icon('right', 14)}</button>`
        )
        .join('')}
    </details>`
      )
      .join('')}`
        : empty('这一天没有带时间的记录。试试换个日期。', 'calendar')
    }
    ${hint('时间未校准的记录只在手记中显示，无法归入具体某天。')}
  </div>`
}

// The only inputs are public counts. No timestamp, geographical hint, note, tag or EID enters the image.
export function ticket(canvas, { meets, touches, places, marks }, mono = false) {
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const ink = mono ? '#000' : '#122b32',
    paper = mono ? '#fff' : '#f1ede1',
    ember = mono ? ink : '#f8652c'
  const line = (x, y, u, v, w = 1, c = ink) => {
    ctx.beginPath()
    ctx.strokeStyle = c
    ctx.lineWidth = w
    ctx.moveTo(x, y)
    ctx.lineTo(u, v)
    ctx.stroke()
  }
  const word = (s, x, y, size, style = 700, color = ink, max = 180) => {
    ctx.fillStyle = color
    ctx.font = style + ' ' + size + 'px Arial, "Microsoft YaHei",sans-serif'
    ctx.textBaseline = 'middle'
    ctx.textAlign = 'left'
    ctx.fillText(s, x, y, max)
  }
  const disk = (x, y, r, c) => {
    ctx.fillStyle = c
    ctx.beginPath()
    ctx.arc(x, y, r, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.save()
  ctx.scale(canvas.width / 200, canvas.height / 200)
  ctx.fillStyle = paper
  ctx.fillRect(0, 0, 200, 200)
  ctx.strokeStyle = ink
  ctx.lineWidth = mono ? 2 : 1
  ctx.strokeRect(5, 5, 190, 190)
  word('YAAR', 12, 17, 13, 900)
  word('回声票根', 132, 17, 12, 800)
  line(5, 28, 195, 28)
  ctx.save()
  ctx.beginPath()
  ctx.rect(6, 29, 188, 90)
  ctx.clip()
  ctx.fillStyle = ink
  ctx.fillRect(5, 28, 190, 92)
  const seed = meets * 11 + touches * 23 + marks * 53 + places * 17
  disk(135 + (seed % 27), 61, 22, mono ? paper : ember)
  for (let i = 0; i < 21; i++) {
    ctx.beginPath()
    const y = 59 + i * 3.85
    ctx.moveTo(0, y)
    for (let u = 0; u <= 202; u += 2) {
      const wave = Math.cos(u / 19 + seed / 13 + i * 0.13) * 7 + Math.sin(u / 7 + i / 3 + seed) * 2
      const peak = 24 * Math.exp(-((u - 50 - i * 2) ** 2) / 530)
      ctx.lineTo(u, y + wave - peak + Math.cos(seed * 0.11 + u / 37) * 5)
    }
    ctx.lineTo(202, 150)
    ctx.lineTo(0, 150)
    ctx.closePath()
    ctx.fillStyle = ink
    ctx.fill()
    ctx.strokeStyle = i % 4 ? paper : mono ? paper : '#93dbcc'
    ctx.lineWidth = mono ? 1.3 : i % 4 ? 0.45 : 1.1
    ctx.stroke()
  }
  ctx.restore()
  word(String(meets).padStart(2, '0'), 12, 140, 32, 900, ember, 80)
  word('次相遇', 137, 141, 15, 700)
  line(11, 158, 189, 158, 1)
  for (const [i, [name, n]] of [
    ['贴贴', touches],
    ['灯塔', places],
    ['书签', marks],
  ].entries()) {
    const x = 13 + 60 * i
    word(name, x, 171, 11, 600)
    word(String(n), x + 29, 171, 13, 900, ink, 25)
  }
  for (let x = 12, i = 0; x < 188; i++) {
    const w = 1 + ((seed * i + 2 * i * i) % 5)
    ctx.fillStyle = i % 5 ? ink : ember
    ctx.fillRect(x, 184, Math.min(w, 188 - x), 4)
    x += w + 2
  }
  ctx.restore()
}
