'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const { join } = require('node:path')
const os = require('node:os')
const { spawnSync } = require('node:child_process')
const c = require('./cold.js')
const { evaluate } = require('./check.cjs')

// Test evidence exists only in memory. Never archive a completed FIELD record.
function nominal(p) {
  const s = c.example(p)
  c.set(s, 'A2.P3.P1', '0.33', '0.02')
  c.set(s, 'EMPTY.P2.P4', '102', '2')
  c.set(s, 'END.REVIEW', 'Y')
  return s
}
function mockField(p) {
  const s = nominal(p)
  s.origin = 'FIELD'
  for (const row of p.rows) if (row.type === 'text') c.set(s, row.id, 'unit-test')
  return s
}
for (const model of c.models)
  for (const mode of ['service', 'full']) {
    const p = c.plan(model, mode)
    test(model + ' / ' + mode + ' follows dry-test.csv independently', () => {
      const source = fs.readFileSync(
        join(__dirname, '..', 'hardware', 'fixture', 'coupon', model + '-CAL1', 'dry-test.csv'),
        'utf8'
      )
      const lines = source
        .trim()
        .split(/\r?\n/)
        .filter((t) => t.startsWith(mode + ','))
      const need = lines.flatMap((t) => {
        const [, face, a, b, val] = t.split(',')
        const code = face === 'B' && val === 'ISO' ? 'SEP' : face
        return (face === 'EMPTY' ? [''] : [1, 2, 3]).map((rep) => code + rep + '.' + a + '.' + b)
      })
      assert.deepEqual(
        p.rows
          .filter((r) => r.refs.length === 2)
          .map((r) => r.id)
          .sort(),
        need.sort()
      )
      assert.equal(new Set(p.rows.map((r) => r.id)).size, p.rows.length)
      assert.equal(p.pins.length, (model.endsWith('D') ? 17 : 16) - (mode === 'full' ? 0 : 3))
      for (const r of p.rows) for (const t of r.refs) assert.ok(p.pins.includes(t))
      for (const tag of ['P6', 'P11', 'P12']) {
        assert.equal(p.index.has('GUARD.' + tag), mode === 'full')
        assert.equal(p.pins.includes(tag), mode === 'full')
      }
    })
    test(model + ' / ' + mode + ' example, conservative bounds and no promotion', () => {
      const initial = c.audit(c.parse(c.csv(c.example(p))))
      assert.deepEqual(
        initial.exceptions.map((x) => x.row.id),
        ['EMPTY.P2.P4', 'A2.P3.P1']
      )
      assert.equal(initial.states.empty, 1)
      const d = nominal(p)
      const a = c.audit(d)
      assert.equal(a.status, 'pass')
      assert.equal(a.verified, false)
      assert.equal(evaluate(c.parse(c.csv(d))).coldRecordComplete, false)
      const wrong = c.parse(c.csv(d).replaceAll('EXAMPLE', 'FIELD'))
      assert.equal(c.audit(wrong).status, 'review')
      assert.equal(c.audit(wrong).verified, false)
      const s = mockField(p)
      const out = c.audit(s)
      assert.equal(out.verified, true)
      assert.equal(out.metrics.find((m) => m.id === 'A2.P3.P1').value, '0.35')
      assert.equal(out.metrics.find((m) => m.id === 'EMPTY.P2.P4').value, '100')
      c.set(s, 'FIT.DIA.P1', '1.021', '0.001')
      c.set(s, 'FIT.TIP.P1', '0.5324', '0.001')
      c.set(s, 'MARK3.OFFSET.P1', '0.211', '0.001')
      assert.equal(c.audit(s).metrics.find((m) => m.id === 'MARK3.OFFSET.P1').value, '0.0313')
      c.set(s, 'FIT.DIA.P1', '1.021', '0.001000001')
      assert.equal(c.audit(s).states.review, 4)
      c.set(s, 'A3.P3.P1', '0.351', '0.01')
      assert.equal(c.audit(s).status, 'fail')
      assert.equal(c.audit(s).flags.P3, 'fail')
      assert.equal(c.audit(s).metrics.find((m) => m.title === '大靶回路上界').value, '')
    })
    test(model + ' / ' + mode + ' omit each of ' + p.rows.length + ' rows and each required U', () => {
      const s = mockField(p)
      for (const row of p.rows) {
        const pair = s.entries.get(row.id)
        c.set(s, row.id, '')
        assert.equal(c.audit(s).verified, false, row.id)
        if (row.type === 'measure') {
          c.set(s, row.id, pair[0])
          assert.equal(c.audit(s).verified, false, row.id + ' U')
        }
        c.set(s, row.id, ...pair)
      }
      assert.equal(c.audit(s).verified, true)
    })
    test(model + ' / ' + mode + ' strict CSV identity and round trip', () => {
      const s = c.example(p),
        source = c.csv(s)
      const lines = source.trim().split(/\r?\n/),
        header = lines.shift()
      assert.equal(c.csv(c.parse(source)), source)
      assert.equal(c.csv(c.parse([header, ...lines.slice().reverse()].join('\n'))), source)
      assert.equal(c.audit(c.parse(c.csv(c.fresh(p)))).states.empty, p.rows.length)
      const row = lines[0].split(',')
      for (const [index, newValue] of [
        [0, 'PF1.0'],
        [1, 'FIELD'],
        [2, 'other'],
        [3, 'bogus'],
        [4, 'abc'],
        [5, 'LOG.TECH'],
        [6, '标题'],
        [7, 'GΩ'],
        [8, '≥ 0.001'],
        [9, '=2*2'],
        [9, '+42'],
        [9, '@CSV'],
        [9, '-1+2'],
        [9, '\tABC'],
        [10, '1'],
      ]) {
        const q = row.slice()
        q[index] = newValue
        assert.throws(() => c.parse([header, q.join(','), ...lines.slice(1)].join('\n')))
      }
      for (const t of [
        source.replace('0.35 Ω', '0.36 Ω'),
        source + 'x',
        source.slice(50),
        source.replace(lines[0], lines[1]),
        'x'.repeat(512 * 1024 + 1),
        source.replace('P1 ↔ P2', 'P2 ↔ P1'),
      ])
        assert.throws(() => c.parse(t))
      c.set(s, 'LOG.ID', '+1')
      assert.throws(() => c.csv(s))
    })
  }
test('decimal and uncertainty edges, no binary rounding, no OL waiver', () => {
  const p = c.plan('EF47D', 'full')
  for (const [id, v, u, state] of [
    ['A1.P3.P2', '0.33', '0.02', 'pass'],
    ['A1.P3.P2', '0.33', '0.020000001', 'review'],
    ['A1.P3.P2', '0.350000001', '', 'fail'],
    ['GUARD.P6', '20', '0.1', 'review'],
    ['B3.P1.P3', '0.98', '0.02', 'pass'],
    ['B3.P1.P3', '1', '0.000000001', 'review'],
    ['SEP3.P1.P2', '99.9', '0.1', 'fail'],
    ['MARK2.STROKE.P1', '0.27', '0.010000001', 'review'],
    ['MARK2.STROKE.P1', '1.08', '0.01', 'pass'],
    ['SAFE.VOC', '20', '0.01', 'review'],
    ['SAFE.ISC', '0', '0.1', 'review'],
    ['SAFE.IHI', '0.8', '0.21', 'review'],
    ['SAFE.VHI', '0.49', '0.01', 'pass'],
    ['SAFE.VHI', '0.51', '0.01', 'fail'],
    ['LOG.DAY', '2024-02-29', '', 'pass'],
    ['LOG.DAY', '2025-02-29', '', 'review'],
    ['LOG.TEMP', '-4.2', '0.5', 'pass'],
    ['END.REMOVED', 'N', '', 'fail'],
    ['END.REMOVED', 'true', '', 'review'],
    ['SAFE.SET', 'Y', '1', 'review'],
  ])
    assert.equal(c.inspect(p.index.get(id), v, u).state, state, id + ' ' + v)
  for (const raw of [
    '',
    '1,2',
    '.1',
    'NaN',
    'OL',
    'Inf',
    '>100',
    '1.1.1',
    '0x20',
    '1.',
    '1E3',
    ' 1',
    '2 ',
    '+2',
    '0.0000000001',
    true,
    1,
    1n,
    '０.２',
    '1\n',
    '１',
  ]) {
    assert.notEqual(c.inspect(p.index.get('B3.P1.P3'), raw, '0.01').state, 'pass', String(raw))
    assert.notEqual(c.inspect(p.index.get('B3.P1.P3'), '0.1', raw).state, 'pass', String(raw))
  }
  for (const u of ['0.00', '-2'])
    assert.notEqual(c.inspect(p.index.get('EMPTY.P1.P2'), '110', u).state, 'pass')
})
test('CLI creates once, non-zero on empty, invalid or example, no physical issuance', () => {
  const folder = fs.mkdtempSync(join(os.tmpdir(), 'yaar-pf1-')),
    file = join(folder, '工单.csv')
  const run = (...args) =>
    spawnSync(process.execPath, [join(__dirname, 'check.cjs'), ...args], { encoding: 'utf8' })
  try {
    assert.equal(run('template', 'AK50', 'service', file).status, 0)
    assert.equal(run('template', 'AK50', 'service', file).status, 1)
    assert.equal(run('report', file).status, 2)
    fs.writeFileSync(file, c.csv(nominal(c.plan())))
    const r = run('report', file)
    assert.equal(r.status, 2)
    assert.equal(JSON.parse(r.stdout).coldRecordComplete, false)
    fs.writeFileSync(file, 'garbled')
    assert.equal(run('report', file).status, 1)
  } finally {
    if (fs.existsSync(file)) fs.unlinkSync(file)
    fs.rmdirSync(folder)
  }
})
