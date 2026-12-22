/* All readings stay on the owner's BLE connection. Times are local in this view
 * and absolute UTC seconds on the wire. */
import { attr, e, dateParts, stamp, hint, button, submit, field } from './ui.js'
import { energyStages, energyReasons } from './wire.js'

export function localMinute(epoch) {
  const [y, mo, d, h, mi] = dateParts(epoch)
  return `${y}-${mo}-${d}T${h}:${mi}`
}
export function readPlan(data, now) {
  const date = data.get('until'),
    reserve = Number(data.get('reserve'))
  const target = new Date(date).getTime() / 1000
  if (
    !Number.isInteger(target) ||
    localMinute(target) !== date ||
    target - now < 300 ||
    target - now > 86400
  )
    throw new Error('请选择 5 分钟到 24 小时内的本地散场时间。跨午夜时请核对日期。')
  if (!Number.isInteger(reserve) || reserve < 10 || reserve > 50)
    throw new Error('请保留 10% 到 50% 的电量')
  return { target, reserve }
}
export function duration(n) {
  if (n <= 0) return '0 分钟'
  if (n >= 24 * 60) return '24 小时以上'
  const h = Math.floor(n / 60),
    m = n % 60
  return [h ? h + ' 小时' : '', m ? m + ' 分钟' : ''].filter(Boolean).join(' ')
}
export function energyNote(h) {
  if (h.usb && h.flow) {
    const text = [
      '',
      '观察接电后的电量 · ' + h.usbCount + ' / 5',
      '接电仍掉电，建议暂停灯效或更换电源',
      '接电后电量正在上升',
      '接电后电量变化很小',
      '接电后趋势不稳定，稍后再看',
    ][h.flow]
    return h.usbHold ? text + ' · 灯光限亮至拔线' : text
  }
  if (h.percent === null || h.usb || h.reason === 9) return energyReasons[h.reason]
  if (!h.target) return '选散场时间和想留的电量'
  if (h.percent <= h.reserve) return '已到预留线，建议补电'
  if (!h.trend) return energyReasons[h.reason]
  if (h.upper > h.budget) return '可能提前到预留线，建议备好电源'
  return '按当前用量，预计能撑到散场'
}
function forecast(h) {
  if (!h.trend || !h.target || h.percent <= h.reserve) return ''
  const [a, b] = h.minutes
  const band =
    b <= 15
      ? '不足 15 分钟'
      : a >= 1440
        ? '超过 24 小时'
        : a === b
          ? duration(a)
          : a === 0
            ? '最多约 ' + duration(b)
            : duration(a) + ' 至 ' + duration(b)
  return `<div class="row time-band"><span>到 ${h.reserve}% 预留线</span><b>${e(band)}</b></div>`
}
export function checkpointNote(h) {
  if (!h) return '旧版固件没有重启恢复功能。'
  if (h.pending || !h.backup) return '时钟或备份写入异常，重启后请重新核对目标与提醒。'
  if (h.stored) return '已读回时钟内存。电池保持连接时，重启可延续有效计划。'
  return '断开手机仍可执行。拔掉电池后需要重新设置。'
}
export function planView(h) {
  if (!h) return hint('这台设备未提供仪表信息。请检查固件版本。', 'chip')
  const min = localMinute(Math.ceil((h.epoch + 301) / 60) * 60),
    max = localMinute(h.epoch + 86400)
  const selected = localMinute(h.target || h.epoch + 21600)
  const label = h.percent === null ? '暂无读数' : Math.round(h.percent) + '%'
  const budget = h.budget === null ? '—' : h.budget > 100 ? '超过 100' : h.budget.toFixed(1)
  return `<form data-form="goal" class="stack">
    <div class="energy-meter">
     <div class="row"><b>${h.demo ? '模拟电量' : '电量估算'} · ${label}</b><span>${energyStages[h.stage]}</span></div>
     <div class="energy-gauge" aria-hidden="true"><i style="width:${h.percent || 0}%"></i>${h.target ? `<em style="left:${h.reserve}%"></em>` : ''}</div>
     <p>${e(energyNote(h))}${h.reason === 1 ? ' · ' + h.count + ' / 11' : ''}</p>
     ${h.usb ? '<small>接电时暂停续航预测。每分钟取样一次，约四分钟后可重读。趋势来自电量计估算，无法测出充电电流。</small>' : ''}
     ${forecast(h)}
     ${h.target ? `<small>${h.restored ? '重启已恢复' : '当前计划'} · ${e(stamp(h.target))} 散场，保留 ${h.reserve}%</small>` : ''}
    </div>
    <div class="plan-fields">
      <label class="field"><span>散场时间 · 本地</span><input type="datetime-local" name="until" required step="60" min="${attr(min)}" max="${attr(max)}" value="${attr(selected < min ? min : selected)}"></label>
      ${field('留电百分比', 'reserve', h.reserve || 20, 2, 'number', 'min="10" max="50" required')}
    </div>
    <p>目标可设在 5 分钟到 24 小时内。持续超预算时，调暗灯光并降低雷达扫描频率。触及预留线后暂停替队友转发。主动贴贴和小队直连保留。到点恢复。</p>
    <div class="actions">${submit(h.target ? '更新计划' : '启用保电', 'battery')}${h.target ? button('cancel-goal', '取消保电', 'close') : ''}${button('energy', '重读', 'sync')}</div>
    ${hint(checkpointNote(h), 'clock')}
    <details><summary>如何估算 · 仅读取挂件数据</summary>
     <dl class="details"><dt>样本数</dt><dd>${h.count} / 11</dd>
      <dt>电量计电压</dt><dd>${h.meter ? h.mv + ' mV · ' + h.age + ' 秒前' : '无读数'}</dd>
      <dt>电量下降速度</dt><dd>${h.observed === null ? '—' : h.observed.toFixed(1) + ' 点/时'}</dd>
      <dt>芯片报告均值</dt><dd>${h.reported === null ? '—' : h.reported.toFixed(1) + ' 点/时'}</dd>
      <dt>每小时可用</dt><dd>${budget} 个百分点</dd>
      <dt>板上时钟</dt><dd>${h.backup ? '已校准' : h.rtc ? '请重新校时' : '无响应'}</dd>
     </dl>
     <p>比较约十分钟的电量变化与同一芯片报告的速率。两者一致时，向下和向上各放宽约四分之一。灯效、温度和人流会改变耗电，续航只能作为参考。${h.demo ? '此处使用合成放电曲线，不能据此判断实物续航。' : ''}</p>
    </details></form>`
}
