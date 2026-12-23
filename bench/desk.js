'use strict'
;(() => {
  const c = globalThis.YaarCold,
    by = (id) => document.getElementById(id)
  const ns = 'http://www.w3.org/2000/svg'
  const el = (tag, txt = '', attrs = {}, svg = false) => {
    const e = svg ? document.createElementNS(ns, tag) : document.createElement(tag)
    for (const [key, value] of Object.entries(attrs)) e.setAttribute(key, value)
    if (txt) e.textContent = txt
    return e
  }
  const ink = (tag, attrs, txt) => el(tag, txt, attrs, true)
  const line = (a, b) => {
    const e = el('div', '', { class: 'row' })
    e.append(el('span', a), el('b', b))
    return e
  }
  const pick = (parent, text, value) => parent.append(el('option', text, { value }))
  const modeName = (mode) => (mode === 'service' ? '常用' : '高阻专项')
  const stageName = (phase) => (phase.cycle ? '第 ' + phase.cycle + ' 轮 · ' : '') + phase.title
  const tag = (s) => (s.origin === 'EXAMPLE' ? '合成示例' : '实测工单')
  let s,
    phase,
    active,
    report,
    dirty = false,
    ticket = 0
  let items = new Map()
  function tell(str = '') {
    by('message').textContent = str
    by('message').hidden = !str
    if (str) by('message').scrollIntoView({ block: 'nearest' })
  }
  const canReplace = () =>
    !(dirty || (s?.origin === 'FIELD' && s.entries.size)) ||
    confirm('这会替换当前窗口的记录。请先保存需要保留的工单。继续吗？')
  function start(next) {
    ticket++
    s = next
    dirty = false
    tell()
    const { p } = s,
      demo = s.origin === 'EXAMPLE'
    by('desk').classList.toggle('demo', demo)
    by('origin').textContent = demo ? '合成示例 · 禁作实测' : '本地工单 · 未自动保存'
    by('example').textContent = demo ? '退出示例' : '查看示例'
    by('save').textContent = demo ? '保存示例' : '保存工单'
    for (const b of by('models').children) b.setAttribute('aria-pressed', String(p.model === b.textContent))
    for (const b of by('build').children) b.setAttribute('aria-pressed', String(p.mode === b.dataset.mode))
    by('phase').replaceChildren()
    for (const item of p.phases) pick(by('phase'), stageName(item), item.id)
    by('pin').replaceChildren()
    pick(by('pin'), '跳至针位', '')
    for (const ref of p.pins) pick(by('pin'), ref + ' · ' + p.board.pins[ref].net, ref)
    by('rev').textContent = `PF1   /   CAL1    ·    ${p.model.endsWith('D') ? 'D2' : 'C2'}`
    by('name').textContent = p.model + ' 针位图'
    by('count').textContent = p.pins.length + ' 针'
    report = c.audit(s)
    const row = report.exceptions[0]?.row || report.next?.row || p.rows[0]
    show(row.phase, row, false)
  }
  function summary() {
    const { p } = s
    const { states, status, title, metrics } = report
    by('result').textContent = title
    by('result').dataset.state = status
    by('progress').max = p.rows.length
    by('progress').value = states.pass
    by('ratio').textContent = states.pass + ' / ' + p.rows.length
    by('statusTotals').replaceChildren(
      ...['pass', 'empty', 'review', 'fail'].map((k) => {
        const item = el('span', c.words[k], { 'data-state': k })
        item.append(el('b', String(states[k])))
        return item
      })
    )
    by('jump').disabled = !report.exceptions.length
    by('pending').disabled = !report.next
    by('bounds').replaceChildren(
      ...metrics.map((m) => line(m.title, m.id ? m.value + ' ' + m.unit + '  ·  ' + m.id : '待全组符合'))
    )
    for (const [idx, ph] of p.phases.entries()) {
      const done = ph.rows.filter((r) => report.byId.get(r.id).state === 'pass').length
      by('phase').options[idx].textContent =
        `${String(idx + 1).padStart(2, '0')}   ${stageName(ph)}     ${done}/${ph.rows.length}`
    }
  }
  function draw() {
    const p = s.p,
      { w, h, pins } = p.board
    const map = ink('svg', { viewBox: '0 0 332 430', 'aria-hidden': 'true' })
    const scale = Math.min(3.84, 380 / h)
    const x0 = (332 - w * scale) / 2,
      y0 = (428 - h * scale) / 2
    const strip = ink('pattern', { id: 'graph', width: 16, height: 16, patternUnits: 'userSpaceOnUse' })
    strip.append(ink('circle', { cx: 8, cy: 8, r: 0.9, fill: '#80b0a6', opacity: 0.36 }))
    const defs = ink('defs', {})
    defs.append(strip)
    map.append(
      defs,
      ink('rect', { x: 3, y: 3, width: 326, height: 424, fill: 'url(#graph)' }),
      ink('rect', {
        x: x0,
        y: y0,
        width: w * scale,
        height: h * scale,
        rx: 10,
        fill: '#0f4146',
        stroke: '#72aca5',
        'stroke-width': 1.3,
      }),
      ink('path', {
        d: `M 158 ${y0 + h * scale - 1}v-7h16v7`,
        stroke: '#a8cec7',
        'stroke-width': 2,
        fill: 'none',
      })
    )
    const label = ink('text', { x: 166, y: y0 + h * scale + 17, 'text-anchor': 'middle' }, 'USB')
    map.append(label)
    const hot = active?.refs || []
    const points = Object.entries(pins).map(([ref, { xy }]) => ({
      ref,
      x: x0 + xy[0] * scale,
      y: y0 + xy[1] * scale,
    }))
    for (const dir of [-1, 1]) {
      const side = points.filter((t) => (dir < 0 ? t.x < 166 : t.x >= 166)).sort((a, b) => a.y - b.y)
      let prev = -15
      for (const t of side) {
        t.ly = Math.max(t.y, prev + 27)
        prev = t.ly
      }
      let bottom = 413
      for (const t of side.reverse()) {
        t.ly = Math.min(t.ly, bottom)
        bottom = t.ly - 27
      }
      for (const { x, y, ly, ref } of side) {
        const fitted = p.pins.includes(ref),
          on = hot.includes(ref)
        const color = !fitted ? '#83a7a7' : on ? '#ffcf72' : report.flags[ref] ? '#ffa18c' : '#a9d4ca'
        const g = ink('g', { class: (fitted ? 'signal' : '') + (on ? ' hot' : '') })
        const tx = 166 + dir * 136,
          mid = tx - dir * 27
        const [mmX, mmY] = pins[ref].xy
        g.append(
          ink('title', {}, `${ref}   ${pins[ref].net}   (${mmX}, ${mmY}) mm${fitted ? '' : ' · 空置'}`),
          ink('path', {
            d: `M${x} ${y}L${mid} ${ly}H${tx - dir * 16}`,
            stroke: color,
            'stroke-width': on ? 2 : 1,
            'stroke-dasharray': fitted ? 'none' : '3 3',
            fill: 'none',
            opacity: on ? 1 : 0.6,
          }),
          ink('rect', {
            x: tx - 22,
            y: ly - 12,
            width: 44,
            height: 24,
            rx: 5,
            fill: on ? '#275055' : 'transparent',
            stroke: on ? color : 'none',
          }),
          ink('text', { x: tx, y: ly + 5, 'text-anchor': 'middle' }, ref),
          ink('circle', {
            cx: x,
            cy: y,
            r: on ? Math.min(4.5, scale) : Math.min(3, scale - 0.6),
            fill: fitted ? color : '#0f4146',
            stroke: on ? '#062f34' : color,
            'stroke-width': on ? 1 : 0.7,
          })
        )
        if (!fitted)
          g.append(ink('path', { d: `M ${x - 5} ${y + 5} l 10 -10`, stroke: color, 'stroke-width': 1.5 }))
        if (fitted) g.addEventListener('click', () => gotoPin(ref))
        map.append(g)
      }
    }
    by('chart').replaceChildren(map)
    const detail = by('selected')
    detail.replaceChildren()
    if (hot.length) {
      for (const ref of hot) {
        const { net, xy } = pins[ref]
        detail.append(line(ref + '  ' + net, xy.join('  /  ')))
      }
      if (active.phase.kind === 'GUARD') detail.append(el('div', '其余所有已装针并联'))
      else if (hot.length === 1) detail.append(el('strong', 'P 针尾 · ' + active.phase.title))
    } else {
      detail.append(
        el('strong', p.mode === 'service' ? '空置 P6、P11、P12' : '全针 · 另做 20 GΩ 专项'),
        el('div', '点针号定位相关项。读 P 针尾，避开 TP 方孔。')
      )
    }
  }

  function focusDetail() {
    if (!active) {
      by('detail').textContent = phase.help
      draw()
      return
    }
    const val = report.byId.get(active.id)
    by('detail').textContent = active.id + ' · ' + val.note + (active.guide ? '　' + active.guide : '')
    by('detail').dataset.state = val.state
    draw()
  }
  function activate(row) {
    if (!row || !items.has(row.id)) return
    if (active) items.get(active.id)?.tr.classList.remove('active')
    active = row
    items.get(row.id).tr.classList.add('active')
    focusDetail()
  }
  function refresh(row) {
    const r = report.byId.get(row.id),
      target = items.get(row.id)
    if (!target) return
    const { status, v, u } = target
    status.textContent = c.words[r.state]
    status.dataset.state = r.state
    status.title = r.note
    for (const field of [v, u])
      if (field) field.setAttribute('aria-invalid', String(['fail', 'review'].includes(r.state)))
  }
  function makeRow(r) {
    const saved = report.byId.get(r.id)
    const tr = el('tr', '', { 'data-id': r.id })
    const title = el('td', r.title)
    if (r.type === 'measure') title.append(el('span', c.limit(r), { class: 'desc' }))
    const label = `${stageName(phase)}，${r.title}`
    let v, u
    const cv = el('td'),
      status = el('td')
    if (r.type === 'check') {
      v = el('select', '', { 'aria-label': label })
      pick(v, '请选择', '')
      pick(v, '确认', 'Y')
      pick(v, '不满足', 'N')
      if (!['Y', 'N', ''].includes(saved.v)) pick(v, '无效项', saved.v)
    } else {
      v = el('input', '', {
        type: 'text',
        autocomplete: 'off',
        maxlength: 64,
        'aria-label': label + '，' + c.limit(r),
      })
      if (r.type === 'date') v.placeholder = 'YYYY-MM-DD'
      if (r.type === 'measure') v.inputMode = 'decimal'
    }
    v.name = r.id
    v.value = saved.v
    cv.append(v)
    tr.append(title, cv)
    if (r.type === 'measure') {
      const cu = el('td')
      u = el('input', '', {
        inputmode: 'decimal',
        autocomplete: 'off',
        maxlength: 19,
        'aria-label': label + '，绝对不确定度 ' + r.unit,
      })
      u.value = saved.u
      u.name = r.id + '.U'
      cu.append(u)
      tr.append(cu)
    } else cv.colSpan = 2
    tr.append(status)
    function edit() {
      ticket++
      c.set(s, r.id, v.value, u?.value || '')
      dirty = true
      by('origin').textContent = tag(s) + ' · 有未保存改动'
      tell()
      report = c.audit(s)
      refresh(r)
      summary()
      activate(r)
    }
    for (const field of [v, u]) {
      if (!field) continue
      field.addEventListener('focus', () => activate(r))
      field.addEventListener('input', edit)
      field.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' || event.isComposing || r.type === 'check') return
        event.preventDefault()
        if (field === v && u) {
          u.focus()
          u.select()
          return
        }
        const rows = [...items.keys()],
          index = rows.indexOf(r.id)
        if (index + 1 < rows.length) items.get(rows[index + 1]).v.focus()
        else by('next').disabled ? by('pending').focus() : by('next').focus()
      })
    }
    tr.addEventListener('click', (e) => {
      if (e.target.closest('input,select')) return
      v.focus()
    })
    items.set(r.id, { tr, v, u, status })
    refresh(r)
    return tr
  }
  function show(next, row, focus = false, keep = false) {
    phase = next
    const index = s.p.phases.indexOf(phase)
    by('phase').value = phase.id
    by('prev').disabled = index === 0
    by('next').disabled = index === s.p.phases.length - 1
    by('hint').textContent = phase.help
    if (!keep) by('filter').value = 'all'
    const f = by('filter').value
    const rows = phase.rows.filter((q) => {
      const state = report.byId.get(q.id).state
      return f === 'all' || (f === 'open' ? state !== 'pass' : ['review', 'fail'].includes(state))
    })
    items = new Map()
    active = null
    by('list').replaceChildren(...rows.map(makeRow))
    by('position').textContent = rows.length + ' / ' + phase.rows.length + ' 项'
    by('blank').hidden = !!rows.length
    by('box').scrollTop = 0
    summary()
    if (!rows.length) {
      focusDetail()
      return
    }
    const q = row && items.has(row.id) ? row : rows[0]
    activate(q)
    const item = items.get(q.id)
    if (focus) {
      item.v.focus({ preventScroll: true })
      item.tr.scrollIntoView({ block: 'nearest' })
    } else if (q !== rows[0]) {
      const box = by('box')
      box.scrollTop +=
        item.tr.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientHeight / 2
    }
  }
  function jump(candidates) {
    if (!candidates.length) return
    const next = candidates.find((r) => s.p.rows.indexOf(r) > s.p.rows.indexOf(active)) || candidates[0]
    show(next.phase, next, true)
  }
  function gotoPin(ref) {
    if (!ref) return
    const related = s.p.rows.filter((r) => r.refs.includes(ref))
    const flags = related.filter((r) => ['review', 'fail'].includes(report.byId.get(r.id).state))
    const same = related.filter((r) => r.phase === phase)
    jump(flags.length ? flags : same.length ? same : related)
    by('pin').value = ''
  }
  for (const model of c.models) {
    const button = el('button', model)
    button.addEventListener('click', () => {
      if (s.p.model !== model && canReplace()) start(c.fresh(c.plan(model, s.p.mode)))
    })
    by('models').append(button)
  }
  for (const button of by('build').children) {
    button.addEventListener('click', () => {
      if (button.dataset.mode !== s.p.mode && canReplace())
        start(c.fresh(c.plan(s.p.model, button.dataset.mode)))
    })
  }
  by('phase').onchange = () => show(s.p.phases[by('phase').selectedIndex])
  by('prev').onclick = () => show(s.p.phases[s.p.phases.indexOf(phase) - 1])
  by('next').onclick = () => show(s.p.phases[s.p.phases.indexOf(phase) + 1])
  by('filter').onchange = () => show(phase, null, false, true)
  by('pin').onchange = () => gotoPin(by('pin').value)
  by('pending').onclick = () => jump(report.out.filter((r) => r.state !== 'pass').map((r) => r.row))
  by('jump').onclick = () => jump(report.exceptions.map((r) => r.row))
  by('example').onclick = () => {
    if (canReplace()) start(s.origin === 'EXAMPLE' ? c.fresh(s.p) : c.example(s.p))
  }
  by('reset').onclick = () => {
    if (canReplace()) start(c.fresh(s.p))
  }
  by('zoom').onclick = () => {
    const open = document.querySelector('aside').classList.toggle('large')
    by('zoom').setAttribute('aria-expanded', String(open))
    by('zoom').textContent = open ? '缩小图' : '放大图'
  }
  by('how').onclick = () => by('intro').showModal()
  by('close').onclick = () => by('intro').close()
  function save(template) {
    try {
      const raw = c.csv(template ? c.fresh(s.p) : s)
      const path = URL.createObjectURL(new Blob([raw], { type: 'text/csv;charset=utf-8' }))
      const name = template
        ? 'template'
        : s.origin + '-' + new Date().toISOString().slice(0, 19).replaceAll(':', '')
      const a = el('a', '', { href: path, download: ['PF1', s.p.model, s.p.mode, name].join('-') + '.csv' })
      a.click()
      setTimeout(() => URL.revokeObjectURL(path), 10000)
      tell()
      if (!template) {
        by('origin').textContent = tag(s) + ' · 请核对下载文件'
        dirty = false
      }
    } catch (e) {
      tell(e.message)
    }
  }
  by('save').onclick = () => save(false)
  by('template').onclick = () => save(true)
  by('import').onclick = () => by('upload').click()
  by('upload').onchange = async () => {
    const input = by('upload'),
      file = input.files[0]
    input.value = ''
    if (!file) return
    const id = ++ticket
    try {
      if (file.size > 512 * 1024) throw Error('文件过大')
      const raw = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
      if (id !== ticket) return
      const next = c.parse(raw)
      if (canReplace()) start(next)
    } catch (e) {
      if (id === ticket) tell('导入未应用。' + e.message)
    }
  }
  window.addEventListener('beforeunload', (e) => {
    if (!dirty) return
    e.preventDefault()
    e.returnValue = true
  })

  let excerpt = false
  function printLayout() {
    report = c.audit(s)
    const root = by('report'),
      { p } = s
    const text = (t) => root.append(el('p', t))
    const heading = (t) => root.append(el('h2', t))
    function grid(header, rows) {
      const table = el('table'),
        head = el('thead'),
        body = el('tbody')
      function row(data, tag, parent) {
        const tr = el('tr')
        tr.append(...data.map((v) => el(tag, String(v))))
        parent.append(tr)
      }
      const line = el('tr')
      line.append(
        el('th', [s.p.model, modeName(s.p.mode), tag(s), id('ID')].join('  /  '), {
          colspan: header.length,
          class: 'folio',
        })
      )
      head.append(line)
      row(header, 'th', head)
      for (const item of rows) row(item, 'td', body)
      table.append(head, body)
      root.append(table)
    }
    root.replaceChildren(el('h1', 'YAAR · PF1 / CAL1  ·  ' + tag(s)))
    text(
      [p.model, modeName(p.mode), p.pins.length + ' 针', c.version, new Date().toLocaleString()].join(
        '   /   '
      )
    )
    heading(report.title)
    text(
      '只覆盖断电夹具筛查。不可作为主板、电芯、上电、生产或佩戴批准。' +
        (s.origin === 'EXAMPLE' ? '全部数据均为合成示例。' : '')
    )
    const id = (key) => report.byId.get('LOG.' + key).v || '未填'
    root.dataset.source = s.origin
    text(excerpt ? '摘要与异常' : '逐项详表')
    text(
      `工单 ${id('ID')}  ·  操作 ${id('TECH')}  ·  日期 ${id('DAY')}  ·  夹具 ${id('HEAD')}  ·  校验板 ${id('BOARD')}`
    )
    text(
      '状态　' +
        Object.entries(report.states)
          .map(([k, n]) => c.words[k] + ' ' + n)
          .join('　')
    )
    root.append(el('small', 'Inputs SHA-256   ' + p.stamp))
    heading('整组最差值')
    grid(
      ['指标', '读数边界', '限制项'],
      report.metrics.map((m) => [m.title, m.id ? m.value + ' ' + m.unit : '未完整符合', m.id || '—'])
    )
    if (report.exceptions.length) {
      heading('越限与复核')
      grid(
        ['编号', '项目', '判定', '原因'],
        report.exceptions.map((r) => [r.row.id, r.row.title, c.words[r.state], r.note])
      )
    }
    if (excerpt) {
      const missing = p.phases
        .map((ph) => [stageName(ph), ph.rows.filter((r) => report.byId.get(r.id).state === 'empty').length])
        .filter((t) => t[1])
      if (missing.length) text('待填　' + missing.map(([label, count]) => label + ' × ' + count).join('　'))
      text('摘要未附逐项读数，须与原工单和测量证据一起存档。')
    } else
      for (const ph of p.phases) {
        heading(stageName(ph) + '  ·  ' + tag(s) + '  ·  ' + p.model)
        grid(
          ['项目编号', '内容', '限值', '记录', '± U', '判定'],
          ph.rows.map((row) => {
            const r = report.byId.get(row.id)
            return [row.id, row.title, c.limit(row), r.v || '—', r.u || '—', c.words[r.state]]
          })
        )
      }
    text('工单仅汇总填入的记录，未连接仪表。原始证据和复核签章另附。')
  }
  window.addEventListener('beforeprint', printLayout)
  window.addEventListener('afterprint', () => {
    excerpt = false
    by('report').replaceChildren()
  })
  by('shortPrint').onclick = () => {
    excerpt = true
    window.print()
  }
  by('print').onclick = () => window.print()
  start(c.fresh(c.plan()))
})()
