import { Bench } from './device.js'
import { RULES, MODES, roomFor } from './wire.js'
import { $, all, e, button, checked, hint, icon } from './ui.js'

const tiers = ['普通路过', '话题互补', '自动贴贴、队友、灯塔', '手动贴贴、书签、计时']
const details = [
  '按遇见顺序记录，直到写满。',
  '普通路过留出 256 格，话题互补留出 96 格，自动贴贴等留出 32 格。',
  '只收话题互补的路过。贴贴、队友和灯塔仍按展会规则留位。',
  '只收手动贴贴、书签和计时。配合雷达，见面时才开收发。',
]
const locked =
  '雷达平时不收发。短按左键邀请 15 秒，成功后最多再发 5.7 秒回执。再按左键或短按右键可收起。长按右键两秒重新连接。'
export function ruleNote(rule, mode) {
  if (rule === 3) {
    if (mode === 2) return locked
    if (mode === 0) return '现在暂停。恢复后按需见面或继续独行，长按右键两秒连接。'
    if (mode !== 6) return '当前选择的' + MODES[mode] + '仍会广播。只有切到雷达，才能按需见面。'
  }
  if (mode === 2 && rule === 2) return '雷达持续收发，跳过话题不互补的路过。'
  return ''
}
export function ruleLabel(s) {
  return s?.journal?.hand && s.cfg.mode === 2 ? '按需见面' : RULES[s?.journal?.rule] || ''
}
function advice(s, rule, mode) {
  const slots = roomFor(rule, s.count),
    radar = mode === 2
  const news = [ruleNote(rule, mode)]
  if (rule !== 3 && radar) news.push('断开后持续广播并扫描，短按右键连接。')
  if (mode === 6) news.push('当前独行，所有相遇收发和新增记录都关闭。')
  if (s.storageFault) news.push('存储异常。先同步并检查设备，当前不能新增。')
  else if (!slots[3]) news.push('记录已满，先备份并同步。改规则不会腾出空位。')
  else if (rule === 2 && (!s.cfg.topics || s.cfg.options & 64))
    news.push('话题未选择或已隐藏，当前不会收录普通路过或话题相遇。')
  if (radar && s.cfg.options & 1) {
    if (!slots[2] || s.storageFault) news.push('自动贴贴设置保留，当前不生效。')
    else news.push('自动贴贴已开，靠近时可能直接表达意愿。')
  }
  if (s.journal.rule === 3 && rule !== 3 && mode === 0) news.push('日后用按键恢复，可能重新持续广播。')
  return news.filter(Boolean).join(' ')
}

export function review(s, rule, radar) {
  const mode = radar ? 2 : s.cfg.mode
  return `将保存「${RULES[rule]}」并${radar ? '切到' : '保留'}${MODES[mode]}。${advice(s, rule, mode)}不改已有 ${s.count} 条记录。`
}

function preview(s, rule) {
  const slots = roomFor(rule, s.count)
  return `<div class="reserve-board">
   <div class="reserve-title"><strong>${RULES[rule]}</strong><span>占用 ${s.count} / 1,536</span></div>
   ${slots.map((n, i) => `<div class="reserve-tier"><span>${tiers[i]}</span><progress value="${n}" max="1536" aria-label="${tiers[i]}可用条数"></progress><b>${n}</b></div>`).join('')}
 </div><small>四行共享空间，不能相加。数字是每类单独写入的上限。表达贴贴意愿期间，路过和灯塔不能占最后一格。</small>
 <p class="reserve-note">${e(advice(s, rule, s.cfg.mode))}</p>`
}

export function editor(s) {
  const j = s.journal
  const skipped = tiers.filter((_, i) => j.held & (1 << i))
  return `<div class="stack reserve-edit">
 <p>已保存 <b>${ruleLabel(s)}</b> · 断开后${MODES[s.cfg.mode]}。变更规则不会删除或补回此前的记录。</p>
 ${skipped.length ? hint('开机、清空或换规则后曾拦下这些类别的写入请求。' + skipped.join('、') + '。这是类别提示，不是人数。', 'journal') : ''}
 <fieldset class="reserve-pick"><legend>预览收录规则</legend>
 ${RULES.map(
   (label, i) => `<label><input type="radio" name="reserve-rule" value="${i}"${checked(i === j.rule)}>
 <span><strong>${label}</strong><small>${details[i]}</small></span></label>`
 ).join('')}
 </fieldset>
 <div class="stack reserve-preview" aria-live="polite">${preview(s, j.rule)}</div>
 <div class="reserve-save">
 ${button('collection-review', '仅保存规则', 'save', '', 'data-radar="0"')}
 ${button('collection-review', '保存并切到雷达', 'radar', 'orange', 'data-radar="1"')}
 </div>
 ${button('crowd', '先在拥挤展馆试一遍', 'play', 'wide')}
 <small>规则只控制本机写入。邀请与回执发出时，附近其他雷达仍可能记下相遇。需完全停止相遇收发时请选择独行或暂停。</small>
 </div>`
}
export function updateEditor(root, s) {
  const rule = Number($('[name="reserve-rule"]:checked', root).value)
  $('.reserve-preview', root).innerHTML = preview(s, rule)
  const keep = $('[data-radar="0"]', root),
    jump = $('[data-radar="1"]', root)
  keep.disabled = rule === s.journal.rule
  keep.hidden = s.cfg.mode === 2
  jump.disabled = keep.disabled && s.cfg.mode === 2
  jump.textContent = rule === 3 ? '开启按需见面' : s.cfg.mode === 2 ? '保存规则到雷达' : '保存并切到雷达'
}

// Four disposable instances. In each, #1 is the wearer and #2/#3 are
// peers. No account, pairing, device storage or external connection here.
export class Crowd {
  static async create(model = 'AK50', wasm = null) {
    const source = wasm || (await (await fetch('/bench.wasm')).arrayBuffer())
    const benches = await Promise.all(RULES.map(() => Bench.create(model, null, source)))
    return new Crowd(benches)
  }
  constructor(benches) {
    this.benches = benches
    this.reset()
  }
  reset(count = 1800, every = 12, scene = 'pair') {
    if (
      !['pair', 'alone', 'third'].includes(scene) ||
      ![count, every].every((n) => Number.isInteger(n) && n >= 0 && n <= 6000)
    )
      throw Error('演练参数超出范围')
    this.time = 0
    this.started = false
    this.scene = scene
    this.count = count
    this.every = every
    this.echoes = RULES.map(() => false)
    this.benches.forEach((b, i) => {
      // Keep even the disposable primary NOR stable. Only peers 1–3
      // are reinitialised as participants when a rehearsal restarts.
      b.boot(true, 1800000000)
      for (let k = 1; k <= 3; k++) b.configure(k, { mode: 2, topics: k === 1 ? 16 : 1 })
      b.visitors(1, i, count, every)
      b.advance(1000)
      b.link(1, 2, -39)
      if (scene === 'third') b.link(1, 3, -40)
    })
    return this.rows()
  }
  step(ms) {
    if (!Number.isInteger(ms) || ms < 0 || ms > 22000) throw Error('请选择有效的演练时长')
    if (!this.started) {
      for (const b of this.benches) {
        b.press(1, 0)
        if (this.scene !== 'alone') b.press(2, 0)
        if (this.scene === 'third') b.press(3, 0)
      }
      this.started = true
    }
    const end = Math.min(22000, this.time + ms)
    while (this.time < end) {
      const dt = Math.min(250, end - this.time)
      this.benches.forEach((b, i) => {
        b.advance(dt)
        if (b.state(1).echoed && b.state(2).echoed) this.echoes[i] = true
      })
      this.time += dt
    }
    return this.rows()
  }
  cancel() {
    const b = this.benches[3],
      v = b.state(1)
    if (!v.armed && !v.confirmed) throw Error('按需见面尚未开始或已经结束')
    b.press(1, 1)
    return this.rows()
  }
  rows() {
    return this.benches.map((b, i) => {
      const v = b.state(1),
        t = b.tally(1)
      return {
        ...t,
        count: v.count,
        profile: v.profile,
        left: v.encounterLeft,
        armed: !!v.armed,
        confirmed: !!v.confirmed,
        echoed: this.echoes[i],
        target: !!v.target,
      }
    })
  }
}
const trials = new WeakMap()
export function classroom(s) {
  return `<div class="stack reserve-demo">
   <p>散场了，刚好遇到想交换无料的人。四台挂件还能记下这次贴贴吗？</p>
   <div class="reserve-knobs">
   <label>临时编号数<select name="ambient">
   <option value="240">240 · 刚入场</option>
   <option value="1535">1,535 · 最后一格</option>
   <option selected value="1800">1,800 · 人流高峰</option>
   <option value="4800">4,800 · 多日展会</option></select></label>
   <label>互补话题占比<select name="match"><option value="0">没有</option><option selected value="12">每 12 个中有 1 个</option><option value="3">每 3 个中有 1 个</option></select></label>
   <label>此刻的选择<select name="encounter"><option value="pair">双方都按左键</option>
   <option value="alone">只有我愿意</option><option value="third">第三人同时靠近</option></select></label></div>
   <div class="reserve-clock"><strong>${icon('clock', 17)} 见面后 <span data-elapsed>0.00</span> 秒</strong>
   ${button('crowd-reset', '重新演练', 'sync', 'small')}</div>
   <div class="reserve-grid" aria-live="polite" aria-atomic="true"></div>
   <div class="reserve-moves">
    ${button('crowd-step', '前进 1 秒', 'play', '', 'data-step="1000"')}
    ${button('crowd-step', '前进 6 秒', 'arrow', 'orange', 'data-step="6000"')}
    ${button('crowd-step', '看到结束', null, '', 'data-step="22000"')}
   </div>
   <div data-hand-role></div>
   ${button('crowd-cancel', '收起按需邀请或回执', 'stop', 'wide')}
   <details><summary>演练条件和限制</summary><p>后台先送入合成信标，再让附近同伴按选择行动。模拟信号强度为 −39 dBm，第三人为 −40 dBm。使用固件相遇算法，未模拟丢包、射频干扰和人体遮挡。双点表示收到对方的回执，成为好友仍需双方同步确认。</p></details>
   ${s?.journal ? button('collection', '查看挂件收录设置', 'tune', 'wide') : hint('独立演练不写入档案。要保存规则，请连接已绑定的 1.11.0 或更新版本挂件。', 'offline')}
 </div>`
}
function paint(el, c) {
  const rows = c.rows(),
    hand = rows[3]
  $('[data-elapsed]', el).textContent = (c.time / 1000).toFixed(2)
  $('.reserve-grid', el).innerHTML = rows
    .map((r, i) => {
      const status = r.echoed
        ? '双方收到回执'
        : r.touch
          ? '本机已记录'
          : r.count === 1536
            ? '已满，未记录'
            : r.target
              ? '选中对方'
              : r.armed
                ? '等待确认'
                : c.started
                  ? '未贴贴'
                  : '余 ' + (1536 - r.count) + ' 格'
      return `<section class="reserve-result ${r.touch ? 'landed' : ''}">
    <div><b>${i === 3 ? '按需见面' : RULES[i]}</b><strong>${status}</strong></div>
    <div class="reserve-track" aria-hidden="true"><i style="width:${(100 * r.walk) / 1536}%"></i><i style="width:${(100 * r.topics) / 1536}%"></i></div>
    <small>路过 ${r.walk}　话题 ${r.topics}　贴贴 ${r.touch}</small>
   </section>`
    })
    .join('')
  const during = hand.armed || hand.confirmed
  $('[data-hand-role]', el).textContent = during
    ? '按需见面正在' + (hand.armed ? '邀请，剩余 ' : '回执，剩余 ') + (hand.left / 1000).toFixed(2) + ' 秒。'
    : hand.touch
      ? '按需见面已停止收发。成功记录仍保留。'
      : !c.started
        ? '按需见面待机时没有扫描和相遇广播。点击前进开始。'
        : '按需见面已停止收发，未记下贴贴。'
  $('[data-action="crowd-cancel"]', el).disabled = !during
  all('[data-action="crowd-step"]', el).forEach((node) => (node.disabled = c.time >= 22000))
}
export function mount(el, c) {
  trials.set(el, c)
  paint(el, c)
}
export function move(el, action, step) {
  const c = trials.get(el)
  if (!c) throw Error('请重新打开演练')
  if (action === 'crowd-step') c.step(step)
  else if (action === 'crowd-cancel') c.cancel()
  else
    c.reset(
      Number($('[name="ambient"]', el).value),
      Number($('[name="match"]', el).value),
      $('[name="encounter"]', el).value
    )
  paint(el, c)
}
