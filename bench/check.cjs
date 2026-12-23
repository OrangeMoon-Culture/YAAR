#!/usr/bin/env node
/* Both the browser and CLI evaluate the original cells, never a cached status. */
'use strict'
const fs = require('node:fs')
const c = require('./cold.js')
function evaluate(s) {
  const { p, origin } = s,
    a = c.audit(s)
  const cell = ({ row, v, u, state, note }) => ({
    id: row.id,
    title: row.title,
    unit: row.unit,
    v,
    u,
    state,
    note,
  })
  return {
    format: c.version,
    origin,
    model: p.model,
    configuration: p.mode,
    inputs: p.stamp,
    coldRecordComplete: a.verified,
    title: a.title,
    scope: '仅 PF1 冷态记录，不能授权上电或判定主板合格。',
    totals: a.states,
    worst: a.metrics,
    exceptions: a.exceptions.map(cell),
    missing: a.out.filter((r) => r.state === 'empty').map((r) => r.row.id),
  }
}
module.exports = { evaluate }
if (require.main === module) {
  const [op, ...args] = process.argv.slice(2)
  try {
    if (op === 'template' && args.length === 3) {
      const [model, mode, path] = args
      fs.writeFileSync(path, c.csv(c.fresh(c.plan(model, mode))), { flag: 'wx' })
    } else if (op === 'report' && args.length === 1) {
      if (fs.statSync(args[0]).size > 512 * 1024) throw Error('文件过大')
      const s = c.parse(fs.readFileSync(args[0], 'utf8')),
        summary = evaluate(s)
      console.log(JSON.stringify(summary, null, 2))
      process.exitCode = summary.coldRecordComplete ? 0 : 2
    } else
      throw Error(
        '使用 node bench/check.cjs template AK50 service 空表.csv 或 node bench/check.cjs report 工单.csv'
      )
  } catch (e) {
    console.error(e.message)
    process.exitCode = 1
  }
}
