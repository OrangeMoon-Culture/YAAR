/* Independent offline PF1 cold-fixture acceptance record. Never drives hardware. */
'use strict'
;((build) => {
  if (typeof module === 'object') module.exports = build(require('./catalog.js'))
  else globalThis.YaarCold = build(globalThis.YaarFixtures)
})((catalog) => {
  const version = 'PF1.1'
  const models = Object.keys(catalog)
  const stageHelp = {
    LOG: ['本次记录', '只用本地工单号和设备编号。不要写姓名、密钥或账号。换仪表、换针或返工后新建记录。'],
    SAFE: [
      '隔离与量程',
      '移走主板和调试器。只记录仪表含精度与瞬态的输出上界，先在夹具外核对。请勿用蜂鸣档和高压兆欧表。',
    ],
    FIT: ['机构与靶面', '在热平衡及无毛刺状态下量取。主板始终离台。A 面检查校验板大靶，不代表主板焊盘合格。'],
    EMPTY: [
      '空夹具绝缘',
      '夹具内不放任何板。量 P 针尾对 P 针尾，含引线、夹具及守卫残余误差。仪表显示 OL 时保留待复核。',
    ],
    GUARD: [
      '高阻专项',
      '仅空夹具。撤走其他表笔，逐一将待测针与其余已装针并联端做隔离测量。记录零点、稳定时间和量程。',
    ],
    A: [
      '大靶接触',
      '表笔离开后再装片。校验板 A 面向上，USB 标记朝下。先查 P3，再逐针四线测量。填扣除线阻后的值。',
    ],
    MARK: [
      '针痕与行程',
      '保持 A 面方向，用光学设备跟踪压合全程。每针填夹紧压缩量和最坏径向偏移。不能直接量出的项保持空白。',
    ],
    B: [
      '小靶组内',
      '移走表笔，松盖并垂直取板，左右翻到 B 面。USB 标记仍朝下。先看压痕再测同组针，不能沿板面拖针。',
    ],
    SEP: [
      '小靶组间',
      '保持 B 面，不移动校验板。先撤干电路表，改用受限绝缘仪。测组间代表针尾，两次装夹之间完全退出。',
    ],
    END: [
      '撤板与复核',
      '移走表笔，完全松开，垂直取出校验板并清空夹具。结论只覆盖本次 PF1 冷态筛查。不能授权上电。',
    ],
  }
  function insist(ok, why) {
    if (!ok) throw new Error(why)
  }
  function plan(model = 'AK50', mode = 'service') {
    insist(models.includes(model) && ['service', 'full'].includes(mode), '型号或装针配置不存在')
    const board = catalog[model],
      full = mode === 'full'
    const pins = Object.keys(board.pins).filter((k) => full || !board.pins[k].dnp)
    const phases = [],
      rows = [],
      index = new Map()
    let phase
    function section(kind, cycle = 0) {
      const [title, help] = stageHelp[kind]
      phase = { kind, cycle, title, help, id: cycle ? kind + cycle : kind, rows: [] }
      phases.push(phase)
    }
    function add(key, title, type = 'check', extra = {}) {
      const id = phase.id + '.' + key
      insist(!index.has(id), id)
      const row = { id, phase, title, type, unit: type === 'check' ? '确认' : '记录', refs: [], ...extra }
      index.set(id, row)
      phase.rows.push(row)
      rows.push(row)
    }
    function value(key, title, unit, min, max, refs = [], guide = '', opts = {}) {
      add(key, title, 'measure', { unit, min, max, refs, guide, ...opts })
    }
    function pairs(test, unit, min, max) {
      for (const [a, b] of board.plans[mode][test]) {
        value(
          a + '.' + b,
          a + ' ↔ ' + b,
          unit,
          min,
          max,
          [a, b],
          min ? '填线缆与夹具合成的绝缘电阻。' : '填四线读数，含接触和回路。'
        )
      }
    }
    section('LOG')
    for (const [key, title] of [
      ['ID', '本地工单号'],
      ['TECH', '操作者代号'],
      ['HEAD', 'PF1 夹具编号'],
      ['BOARD', 'CAL1 板号'],
      ['METER', '四线仪表及校准记录号'],
      ['GUARD', '绝缘仪表及校准记录号'],
      ['OPT', '光学及量规记录号'],
    ])
      add(key, title, 'text')
    add('DAY', '实测日期', 'date')
    value('TEMP', '室温', '°C', null, null, [], '仅记环境，不设放行温区。需按热平衡状态复验配合。', {
      signed: true,
    })
    value('HUM', '相对湿度', '%RH', '0', '100')
    section('SAFE')
    add('OFF', '主板、电源、电芯、USB、模拟器与调试器均已撤走')
    add('SET', '同一型号成套，实装针数与图一致，针尾无连锡')
    add('CAL', '仪表校准有效，四线归零，核算过本次测量的不确定度')
    add('PROBE', '确认使用 P 针尾，未接 TP 读孔，输出限压限流已验证')
    value('VOC', '干电路开路电压', 'mV', null, '20', [], '正值上界，含开关瞬态。', { positive: true })
    value('ISC', '干电路限流', 'mA', null, '1', [], '正值上界。', { positive: true })
    value('VHI', '绝缘测试限压', 'V', null, '0.5', [], '正值上界，含开关瞬态。', { positive: true })
    value('IHI', '绝缘测试限流', 'µA', null, '1', [], '正值上界。', { positive: true })
    section('FIT')
    add('FLAT', '基面、孔边及探针已清洁，无卡阻，无顶起')
    add('SOLDER', '焊针工具及针座尺寸已按装配卡逐项复验')
    for (const k of [1, 2]) {
      value('POST' + k, '长导柱 ' + k + ' 直径', 'mm', '2.017', '2.023')
      value('SHIFT' + k, '长导柱 ' + k + ' 轴漂', 'mm', null, '0.008')
      value('PF' + k, '针板导向孔 ' + k, 'mm', '2.061', '2.069')
      value('CAL' + k, '校验板导向孔 ' + k, 'mm', '2.08', '2.12')
    }
    for (let k = 1; k <= 8; k++)
      value('STOP' + k, '止挡 ' + k + ' 高度', 'mm', '6.765', '6.795', [], '从左上起顺时针编号。')
    value('FACE', '基面误差总和', 'mm', null, '0.02')
    value('HEAD', '针板厚度', 'mm', '1.92', '2.08')
    value('BASE', '校验板厚度', 'mm', '1.12', '1.28')
    value('PFW', '针板夹紧空载翘曲', 'mm', null, '0.035')
    value('CALW', '校验板座上残余翘曲', 'mm', null, '0.03')
    value('HEIGHT', '校验板局部垫高误差绝对值上界', 'mm', null, '0.035')
    for (const p of pins) {
      const measure = (k, label, min, max) => value(k + '.' + p, p + ' · ' + label, 'mm', min, max, [p])
      measure('DIA', 'A 靶可用内径', '1.02', null)
      measure('TIP', '针尖外径', '0.4318', '0.5334')
      measure('LAND', 'A 靶位置偏差', null, '0.032')
      measure('TRAVEL', '针尖轨迹偏差', null, '0.048')
    }

    section('EMPTY')
    add('NONE', '夹具内为空，已屏蔽、守卫并重新验零')
    pairs('EMPTY', 'MΩ', '100', null)
    if (full) {
      section('GUARD')
      add('ZERO', '零点与漂移记录号', 'text')
      add('RANGE', '量程和稳定时间记录号', 'text')
      add('SENSE', '已验证几十皮安级测量能力，夹具内为空')
      for (const p of pins.filter((t) => board.pins[t].dnp))
        value(p, p + ' ↔ 其余针并联', 'GΩ', '20', null, [p], '该针独立，其他全部已装针短接为另一端。含线缆。')
    }
    for (let rep = 1; rep <= 3; rep++) {
      section('A', rep)
      add('PLACE', '已完整重新装夹，A 面向上，方向与止挡无误')
      pairs('A', 'Ω', null, '0.35')
      section('MARK', rep)
      for (const p of pins) {
        value('STROKE.' + p, p + ' · 压缩量', 'mm', '0.26', '1.09', [p])
        value(
          'OFFSET.' + p,
          p + ' · 针靶中心偏差',
          'mm',
          null,
          '0.212',
          [p],
          '径向最大值。与靶面直径、针尖直径一起计算最小边缘余量。'
        )
      }
      add('FREE', '所有针回弹正常，无擦阻焊、滑移或卡滞')
      section('B', rep)
      add('PLACE', '已重新装夹 B 面，显微检查压痕及方向合格')
      pairs('B', 'Ω', null, '1')
      section('SEP', rep)
      add('SWITCH', '干电路表已撤走，绝缘仪已复验，仍为本轮 B 面')
      pairs('SEP', 'MΩ', '100', null)
    }
    section('END')
    add('STABLE', '三次独立重装未出现不稳定、异常变形或漏电')
    add('REMOVED', '表笔和校验板已移除，夹具已清空')
    add('REVIEW', '已复核原始证据、单位和记录完整性')
    return { model, mode, pins, board, rows, phases, index, stamp: board.inputs }
  }

  // Nine fixed decimal places. Refuse ambiguous locale and floating point conversions.
  const scale = 1000000000n
  function decimal(s) {
    if (typeof s !== 'string' || !/^-?[0-9]{1,9}(?:\.[0-9]{1,9})?$/.test(s)) return null
    const [a, b = ''] = s.replace('-', '').split('.')
    return (s[0] === '-' ? -1n : 1n) * (BigInt(a) * scale + BigInt(b.padEnd(9, '0')))
  }
  function display(n) {
    if (n < 0n) return '-' + display(-n)
    return String(n / scale) + ('.' + String(n % scale).padStart(9, '0')).replace(/0+$/, '').replace(/\.$/, '')
  }
  function limit(r) {
    if (r.type !== 'measure') return r.unit
    const a = r.min,
      b = r.max
    if (a !== null && b !== null) return a + ' – ' + b + ' ' + r.unit
    return (a !== null ? '≥ ' + a + ' ' : b !== null ? '≤ ' + b + ' ' : '') + r.unit
  }
  const words = { pass: '符合', fail: '越限', review: '复核', empty: '待填' }
  function inspect(row, v = '', u = '') {
    const result = (state, note, extra = {}) => ({ state, note, ...extra })
    if (v === '' && u === '') return result('empty', '尚未记录')
    if (typeof v !== 'string' || typeof u !== 'string' || (row.type !== 'measure' && u !== ''))
      return result('review', '字段类型不匹配')
    const yes = result('pass', '已记录')
    const ask = (note) => result('review', note)
    switch (row.type) {
      case 'date': {
        const d = /^20\d\d-\d\d-\d\d$/.test(v) && new Date(v + 'T00:00:00Z')
        if (!d || !Number.isFinite(+d) || d.toISOString().slice(0, 10) !== v)
          return ask('需有效日期 YYYY-MM-DD')
        if (v > localDay()) return ask('日期晚于本机日期')
        return yes
      }
      case 'text':
        return /^[\p{L}\p{N}][\p{L}\p{N} ._/-]{0,47}$/u.test(v)
          ? yes
          : ask('编号以字母、汉字或数字开头，可夹空格、点、下划线、短横线和斜杠，最多 48 字')
      case 'check':
        return v === 'Y' ? yes : v === 'N' ? result('fail', '现场条件不满足') : ask('需 Y 或 N')
      case 'measure':
        break
      default:
        return ask('未知字段')
    }
    const n = decimal(v),
      d = decimal(u),
      lo = decimal(row.min),
      hi = decimal(row.max)
    if (n === null || (!row.signed && n < 0n) || (row.positive && n <= 0n))
      return ask('输入有效十进制读数，最多九位小数，用半角小数点')
    if ((lo !== null && n < lo) || (hi !== null && n > hi)) return result('fail', '读数已超出 ' + limit(row))
    if (d === null || d <= 0n) return ask('缺少正的绝对不确定度 U，与读数同单位')
    const left = n - d,
      right = n + d
    const interval = display(left) + ' … ' + display(right) + ' ' + row.unit
    if ((lo !== null && left < lo) || (hi !== null && right > hi) || (row.positive && left <= 0n))
      return ask(interval + ' 跨出限值')
    return result('pass', interval, { left, right })
  }
  function localDay() {
    const now = new Date()
    return new Date(+now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  }

  function fresh(p, origin = 'FIELD') {
    insist(['FIELD', 'EXAMPLE'].includes(origin), '记录来源未知')
    return { p, origin, entries: new Map() }
  }
  function set(s, id, v, u = '') {
    insist(s.p.index.has(id), '未知检查项 ' + id)
    insist(typeof v === 'string' && typeof u === 'string', '输入应为字符串')
    if (v === '' && u === '') s.entries.delete(id)
    else s.entries.set(id, [v, u])
  }
  function worst(list, side) {
    return list.reduce(
      (a, b) => (a === null || (side === 'left' ? b[side] < a[side] : b[side] > a[side]) ? b : a),
      null
    )
  }
  function audit(s) {
    const p = s.p,
      byId = new Map(),
      states = { pass: 0, fail: 0, review: 0, empty: 0 }
    const out = p.rows.map((row) => {
      const [v = '', u = ''] = s.entries.get(row.id) || []
      const item = { row, v, u, ...inspect(row, v, u) }
      if (s.origin === 'FIELD' && row.type === 'text' && v.toUpperCase().startsWith('SAMPLE-')) {
        item.state = 'review'
        item.note = '实测记录禁止示例编号'
      }
      byId.set(row.id, item)
      return item
    })
    const metrics = []
    for (const q of p.pins) {
      const a = byId.get('FIT.DIA.' + q),
        b = byId.get('FIT.TIP.' + q)
      for (const rep of [1, 2, 3]) {
        const c = byId.get('MARK' + rep + '.OFFSET.' + q)
        if (c.state !== 'pass') continue
        if (a.state !== 'pass' || b.state !== 'pass') {
          c.state = 'review'
          c.note = '先核对 ' + q + ' 的靶面与针尖直径'
          continue
        }
        const twice = a.left - b.right - 2n * c.right
        if (twice <= 2n * decimal('0.01')) {
          c.state = 'review'
          c.note = '边缘余量不足 0.01 mm'
          continue
        }
        c.edge = twice / 2n
        c.note += ' · 边缘至少 ' + display(c.edge) + ' mm'
      }
    }
    for (const r of out) states[r.state]++
    const exceptions = out.filter((r) => ['review', 'fail'].includes(r.state))
    const next = out.find((r) => r.state !== 'pass')
    const status = states.fail ? 'fail' : states.review ? 'review' : states.empty ? 'empty' : 'pass'
    const verified = status === 'pass' && s.origin === 'FIELD'
    const flags = Object.fromEntries(
      p.pins.map((q) => {
        const hits = exceptions.filter((r) => r.row.refs.includes(q))
        return [q, hits.some((r) => r.state === 'fail') ? 'fail' : hits.length ? 'review' : '']
      })
    )
    function metric(title, select, key, unit) {
      const all = out.filter((r) => select(r.row))
      if (!all.length) return
      const good = all.filter((r) => r.state === 'pass')
      const value = all.length === good.length ? worst(good, key === 'right' ? 'right' : 'left') : null
      let critical = value
      if (key === 'edge' && value) critical = good.reduce((a, b) => (a.edge < b.edge ? a : b))
      metrics.push({ title, id: critical?.row.id || '', unit, value: critical ? display(critical[key]) : '' })
    }
    for (const [kind, title, key, unit] of [
      ['EMPTY', '空夹具绝缘下界', 'left', 'MΩ'],
      ['GUARD', '高阻绝缘下界', 'left', 'GΩ'],
      ['A', '大靶回路上界', 'right', 'Ω'],
      ['B', '组内回路上界', 'right', 'Ω'],
      ['SEP', '组间绝缘下界', 'left', 'MΩ'],
    ])
      metric(title, (r) => r.phase.kind === kind && r.type === 'measure', key, unit)
    metric('最小针靶边距', (r) => r.id.includes('.OFFSET.'), 'edge', 'mm')
    const verdict = {
      fail: '发现越限，停止并排查',
      review: '存在待复核项',
      empty: '记录未完成',
      pass: '冷态记录符合筛查条件',
    }[status]
    const title = (s.origin === 'EXAMPLE' ? '合成示例 · ' : '') + verdict
    return { out, states, byId, exceptions, next, status, flags, verified, title, metrics }
  }

  // Deliberately constrained CSV dialect. Reject formulas, quoted fields, and extra headers.
  const header = 'format,origin,model,configuration,inputs_sha256,step,item,unit,requirement,value,uncertainty'
  function prefix(s, row) {
    const p = s.p
    return [version, s.origin, p.model, p.mode, p.stamp, row.id, row.title, row.unit, limit(row)]
  }
  function exportable(row, v, u) {
    if (row.type !== 'measure' && u !== '') return false
    const clean = (t) => t.length <= 64 && !/[,;"\u0000-\u001f\u007f]/u.test(t)
    return [v, u].every(
      (t) => clean(t) && (!t || decimal(t) !== null || /^[\p{L}\p{N}][\p{L}\p{N} ._/-]*$/u.test(t))
    )
  }
  function csv(s) {
    return (
      '\uFEFF' +
      [
        header,
        ...s.p.rows.map((row) => {
          const [v = '', u = ''] = s.entries.get(row.id) || []
          insist(exportable(row, v, u), '检查 ' + row.id + ' 的录入字符。不能导出公式、控制符或含单位的数值。')
          return [...prefix(s, row), v, u].join(',')
        }),
      ].join('\r\n') +
      '\r\n'
    )
  }
  function parse(raw) {
    insist(typeof raw === 'string' && raw.length <= 512 * 1024, '文件过大或编码错误')
    const lines = raw
      .replace(/^\uFEFF/, '')
      .replace(/\r\n/g, '\n')
      .replace(/\n$/, '')
      .split('\n')
    insist(lines.shift() === header && lines.length > 0, '需 UTF-8 原版检查模板，表头不可更改')
    const [, origin, model, mode] = lines[0].split(',')
    const p = plan(model, mode),
      s = fresh(p, origin)
    insist(lines.length === p.rows.length, '清单长度错误。保留所有项目，未测项留空')
    const seen = new Set()
    for (const [lineNo, line] of lines.entries()) {
      const cells = line.split(','),
        id = cells[5],
        row = p.index.get(id),
        where = '第 ' + (lineNo + 2) + ' 行'
      insist(cells.length === 11 && row && !seen.has(id), where + ' 的项目重复或格式不符')
      seen.add(id)
      insist(
        prefix(s, row).every((value, i) => value === cells[i]),
        where + ' 的来源、版本、项目、单位或门限不匹配'
      )
      const [v, u] = cells.slice(-2)
      insist(exportable(row, v, u), where + ' 含公式或不允许的字符')
      set(s, id, v, u)
    }
    return s
  }
  function example(p) {
    const s = fresh(p, 'EXAMPLE')
    for (const r of p.rows) {
      if (r.type === 'check') set(s, r.id, 'Y')
      if (r.type === 'date') set(s, r.id, localDay())
      if (r.type === 'text') set(s, r.id, 'SAMPLE-' + r.id)
      if (r.type === 'measure') {
        const a = decimal(r.min),
          b = decimal(r.max)
        const v =
          a !== null && b !== null
            ? (a + b) / 2n
            : a !== null
              ? a + a / 10n
              : b !== null
                ? b / 2n
                : 23n * scale
        set(
          s,
          r.id,
          display(v),
          r.unit === 'MΩ' ? '2' : r.unit === 'GΩ' ? '1' : r.unit === 'mm' ? '0.001' : '0.01'
        )
      }
    }
    set(s, 'A2.P3.P1', '0.34', '0.02')
    set(s, 'EMPTY.P2.P4', '71', '2')
    set(s, 'END.REVIEW', '')
    return s
  }
  return {
    catalog,
    version,
    models,
    plan,
    inspect,
    limit,
    display,
    decimal,
    words,
    fresh,
    set,
    audit,
    parse,
    csv,
    example,
  }
})
