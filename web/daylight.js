import { $, all, e, button, hint } from './ui.js'
import { Bench, DEFAULT_CFG } from './device.js'
export const names = ['手动', '随光', '遮光熄灯']
const stops = [
  ['展台', 740, 0, 2.5],
  ['放映厅', 2, 4, 7],
  ['包里', 0.1, 8, 11.5],
  ['回到展台', 740, 12, 17],
]
const notes = [
  '只用设备设置中的亮度，仍受电源和保电限制。',
  '暗处自动降亮。常亮时不根据反光调高亮度，要等灯效结束后再测。',
  '持续暗下来可熄彩灯。1.13 起，同频灯效会收起上两排，重见强光后可短暂熄灯复测。',
]
export function description(v) {
  if (!v) return '仅适用于 E1'
  if (v.fault) return '感光窗无响应或配置异常'
  if (!v.mode) return '手动亮度 · 停止采样'
  if (v.saturated) return '光线过强 · 已禁止自动增亮'
  if (v.unstable) return '两次曝光不一致 · 暂不增亮'
  if (v.folded) return '遮光熄灯中 · 等待稳定光线'
  if (v.lit) return '灯光可能反射到侧窗 · 仅允许调低'
  if (!v.running) return '等待灯效或电源就绪'
  if (!v.fresh) return '正在核对两次曝光'
  if (v.strong) return '侧窗处于强光中'
  return '侧窗约 ' + v.lux + ' lx'
}
function readout(v, brightness) {
  const light = v.clean && v.folded ? (v.strong ? ' · 强光' : ' · 约 ' + v.lux + ' lx') : ''
  return `<span><b>${e(description(v) + light)}</b><small>${v.fresh ? '本次采样距读取时 ' + v.age + ' ms' : '当前没有可用读数'} · 彩灯上限 ${Math.min(v.cap, brightness)} / 255</small></span>`
}
function stage(at) {
  return stops.findLastIndex(([, , t]) => at >= t)
}
// Disposable simulator with real register reads, authenticated policy change,
// LED current limiter and converter. No path to a connected badge or its NOR.
export async function trace(model, brightness, mode, issue = 0, wasm = null) {
  if (
    !['AK50E', 'EF47E'].includes(model) ||
    !Number.isInteger(brightness) ||
    brightness < 1 ||
    brightness > 255 ||
    ![0, 1, 2].includes(mode) ||
    ![0, 1, 2, 3, 4].includes(issue)
  )
    throw Error('试光条件无效')
  const b = await Bench.create(model, null, wasm)
  const s = await b.connect(true)
  await s.configure({ ...DEFAULT_CFG, mode: 3, effect: 2, brightness, options: 0, color: 1 })
  await s.daylight(mode)
  s.close()
  const frames = []
  let sum = 0
  for (let i = 0; i <= 360; i++) {
    const at = i / 20,
      k = stage(at)
    const bad = at >= 4 && at < 12
    b.ambient(stops[k][1], bad && issue <= 3 ? issue : 0, issue === 4 ? 12 : 0)
    if (i) b.advance(50)
    const state = b.state(),
      v = b.daylight()
    const codes = state.pixels.reduce((a, c) => a + c, 0)
    frames.push({ k, at, v, codes, starts: state.starts, rail: state.railActive })
    if (i) sum += codes
  }
  return { frames, sum, mode, issue }
}
export async function studio(status, simulated, wasm = null) {
  const linked = !!status?.daylight
  const model = status?.model === 'EF47E' ? 'EF47E' : 'AK50E'
  const br = linked ? status.cfg.brightness : 176
  const bin = wasm || (await (await fetch('/bench.wasm')).arrayBuffer())
  const routes = new Map()
  let mode = linked ? status.daylight.mode : 2,
    issue = 0
  let at = 230
  let live = status?.daylight
  async function get(m, k) {
    const index = m * 10 + k
    if (!routes.has(index)) routes.set(index, trace(model, br, m, k, bin))
    return routes.get(index)
  }
  const [baseline, opening] = await Promise.all([get(0, 0), get(mode, issue)])
  let row = opening
  const max = Math.max(1, ...baseline.frames.map((f) => f.codes))
  function html() {
    return `<div class="sun-room stack">
    ${
      linked
        ? `<div class="sun-live"><div><span class="mono">${model} · ${simulated ? '模拟挂件' : '连接中'} · 已选<span data-sun-mode>${names[live.mode]}</span></span>
      <div data-sun-live role="status">${readout(live, br)}</div></div>
      ${button('sun-read', '重新读取', 'sync', 'small')}</div>`
        : hint('在独立的 AK50E 上试光。连接逐光版挂件后可以保存模式。', 'chip')
    }
    <div class="sun-controls" role="group" aria-label="预览感光模式">
      ${names.map((name, i) => button('sun-mode', name, null, '', `data-n="${i}" aria-pressed="${i === mode}"`)).join('')}
    </div>
    <p data-sun-note></p>
    <div class="sun-card">
      <div class="sun-title"><span>18 秒试光 · 模拟常亮</span><span class="mono">${model} / ${br}</span></div>
      <div class="sun-top"><div><b data-sun-place></b><small data-sun-status></small></div>
       <div class="sun-value"><strong data-sun-value></strong><small>相对灯光输出</small></div></div>
      <div class="sun-graph">
       <svg viewBox="0 0 540 112" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 6H540M0 56H540M0 106H540" stroke="#45646b" fill="none" stroke-dasharray="4 4"/>
        <path d="M120 0V112M240 0V112M360 0V112" stroke="#66868b" fill="none"/>
        <path data-sun-area fill="#55d7bc" fill-opacity=".14"/>
        <path data-sun-line stroke="#82eed7" stroke-width="3" fill="none" stroke-linejoin="round"/>
        <path data-sun-pin stroke="#ff9a60" stroke-width="2"/>
        <circle data-sun-dot r="5" stroke="#13282d" stroke-width="2" fill="#ff985a"/>
       </svg>
       <input type="range" min="0" max="360" step="1" value="${at}" aria-label="拖动查看各时刻的模拟灯光" name="sun-time">
      </div>
      <div class="sun-stops">${stops.map(([name, , , t]) => `<button type="button" data-action="sun-step" data-point="${20 * t}">${name}</button>`).join('')}</div>
      <div class="sun-footer"><span data-sun-diff></span><span class="mono" data-sun-clock></span></div>
    </div>
    <div class="sun-row"><label for="sun-issue">模拟干扰</label><select id="sun-issue">
      ${['无干扰', '中途断线', '读数卡住', '传感器饱和', '侧灯漏光 12 lx'].map((name, i) => `<option value="${i}">${name}</option>`).join('')}
    </select></div>
    <small data-sun-help></small>
    ${linked ? `<div class="sun-actions">${button('sun-apply', '保存到挂件', 'check', 'orange wide')}</div>` : ''}
    ${button('tide-demo', '落潮 · 查看十灯回光对照', 'light', 'wide', 'data-sun-back="1" data-model="' + model + '"')}
    <details><summary>怎样看读数和排查故障</summary>
      <p>从电子纸面看，感光窗在左侧上方，位于前两颗侧灯之间。移开衣领或胶带后重新读取。显示的是传感器收到的近似照度，不能当照度计使用。</p>
      <p>不存光照历史。遮光也可能来自黑暗环境。熄灯仅影响彩灯，振动、状态灯、充电指示及诊断试灯仍由各自设置控制。调光失效时可切回手动。</p>
      <p>拖动图下的滑块查看模拟输出。曲线按十颗灯的 PWM 码总和归一化，比较同色同亮度的手动常亮。结果不代表续航、肉眼明暗或实物照度。</p>
    </details>
   </div>`
  }
  function seek(root, n) {
    if (!Number.isInteger(n) || n < 0 || n > 360) throw Error('试光时刻无效')
    at = n
    const f = row.frames[n],
      value = Math.round((100 * f.codes) / max),
      desc = description(f.v)
    const [place, lx] = stops[f.k]
    const x = n * 1.5
    const set = (k, v) => {
      $('[data-sun-' + k + ']', root).textContent = v
    }
    set('place', place + ' · ' + lx + ' lx')
    set('status', desc)
    set('value', value + '%')
    set('clock', f.at.toFixed(2) + ' s')
    $('[data-sun-pin]', root).setAttribute('d', 'M' + x + ' 0V112')
    const dot = $('[data-sun-dot]', root)
    dot.setAttribute('cx', x)
    dot.setAttribute('cy', 106 - (100 * f.codes) / max)
    const input = $('[name="sun-time"]', root)
    input.value = n
    input.setAttribute('aria-valuetext', `${f.at} 秒，${place}，相对输出 ${value}%，${desc}`)
    all('[data-action="sun-step"]', root).forEach((el, k) =>
      el.setAttribute('aria-pressed', String(f.k === k))
    )
  }

  function paint(root) {
    $('#sun-issue', root).value = String(issue)
    const line = row.frames
      .map((f, i) => (i ? 'L' : 'M') + i * 1.5 + ' ' + (106 - (100 * f.codes) / max).toFixed(2))
      .join('')
    $('[data-sun-line]', root).setAttribute('d', line)
    $('[data-sun-area]', root).setAttribute('d', line + 'V106H0Z')
    const saving = Math.round(100 * (1 - row.sum / baseline.sum))
    $('[data-sun-diff]', root).textContent = !mode
      ? '手动常亮基准'
      : issue
        ? '干扰测试 · 观察曲线变化'
        : '灯光输出总量比手动少 ' + saving + '%'
    $('[data-sun-note]', root).textContent = notes[mode]
    $('[data-sun-help]', root).textContent =
      issue && !mode
        ? '手动模式不依赖感光窗。切到随光或遮光熄灯后再比较。'
        : [
            '点地点或拖动滑块查看模拟结果。只比较灯光输出，不能据此推算整机续航。',
            '第 4 至 12 秒模拟断线，自动模式会关闭彩灯，等待重试和校验。',
            '第 4 至 12 秒两档曝光读到同一亮值。读数不可信，限制亮度。',
            '第 4 至 12 秒传感器饱和。常亮时不会用这次读数提高上限。',
            '模拟侧灯发光时有 12 lx 漏进感光窗。即使收入包内，也可能达不到熄灯条件。',
          ][issue]
    all('[data-action="sun-mode"]', root).forEach((el, k) =>
      el.setAttribute('aria-pressed', String(mode === k))
    )
    if (linked) {
      $('[data-sun-mode]', root).textContent = names[live.mode]
      $('[data-sun-live]', root).innerHTML = readout(live, br)
      const btn = $('[data-action="sun-apply"]', root)
      btn.disabled = mode === live.mode
      btn.textContent = btn.disabled
        ? '已使用' + names[mode]
        : '将「' + names[mode] + '」保存到' + (simulated ? '模拟挂件' : model)
    }
    seek(root, at)
  }
  return {
    html: html(),
    paint,
    seek,
    async update(root, next = mode, fault = issue) {
      const data = await get(next, fault)
      mode = next
      issue = fault
      row = data
      paint(root)
    },
    get model() {
      return model
    },
    get selected() {
      return mode
    },
    get issue() {
      return issue
    },
    refresh(root, value) {
      live = value
      paint(root)
    },
  }
}
