import { Bench, DEFAULT_CFG } from './device.js'
import { edgeTicks, passSize, windowPoints } from './insert.js'
import { $, all, e } from './ui.js'

const hardware = [
  ['AK50E', 1, '明日方舟 · 日用', '5 / 8'],
  ['AK50E', 2, '明日方舟 · 厚卡', '6 / 13'],
  ['EF47E', 1, '终末地 · 日用', '5 / 9'],
  ['EF47E', 2, '终末地 · 厚卡', '6 / 13'],
]
const scenes = [
  ['暗厅', 2000, 0, '经过暗厅 · 2 lx'],
  ['入袋', 100, 0, '放进白包 · 0.1 lx'],
  ['入袋', 550, 0, '半透袋 · 0.55 lx'],
  ['漏光', 100, 900, '额外漏光 · +0.9 lx'],
]
const gains = [100, 300, 650]
const widths = [100, 70, 130]
const enter = 6000,
  exit = 16000,
  end = 24000,
  tick = 25
// A new authenticated, volatile simulator per curve. The two instances
// see the same external field, and integrate their own physical registers.
export async function passage(wasm, board = 0, scene = 0, power = 0, clock = 0, mode = 2) {
  if (
    ![board, scene, power, clock].every(Number.isInteger) ||
    !hardware[board] ||
    !scenes[scene] ||
    !gains[power] ||
    !widths[clock] ||
    ![1, 2].includes(mode)
  )
    throw Error('回光试验参数无效')
  const [model, profile] = hardware[board],
    [, mlx, floor] = scenes[scene],
    gain = gains[power],
    pct = widths[clock]
  const b = await Bench.create(model, null, wasm)
  b.pouch(0, 740000, gain, pct)
  const session = await b.connect(true)
  try {
    await session.configure({ ...DEFAULT_CFG, mode: 3, effect: 2, brightness: 255, options: 0, color: 0 })
    await session.daylight(mode)
  } finally {
    session.close()
  }
  const frames = []
  let fold = -1,
    blank = -1,
    bright = -1,
    rise = -1
  for (let ms = 0; ms <= end; ms += tick) {
    if (ms) b.advance(tick)
    if (ms === enter) b.pouch(profile, mlx, gain, pct, floor)
    if (ms === exit) b.pouch(0, 740000, gain, pct)
    const { pixels, railActive, starts } = b.state(),
      v = b.daylight(),
      u = b.lightbox()
    const sum = pixels.reduce((a, v) => a + v, 0)
    if (ms >= enter && ms < exit && fold < 0 && v.folded) fold = ms - enter
    if (ms >= exit && blank < 0 && !railActive) blank = ms - exit
    if (ms >= exit && blank >= 0 && rise < 0 && railActive) rise = ms - exit
    if (ms >= exit && bright < 0 && sum === 3060) bright = ms - exit
    frames.push({
      ms,
      cap: v.cap,
      folded: v.folded,
      lit: v.lit,
      unstable: v.unstable,
      starts,
      railActive,
      sum,
      pixels,
      ...u,
    })
  }
  return { frames, fold, blank, bright, rise, model, profile, gain, pct, scene, mode }
}

function silhouette(model) {
  const [w, h] = passSize(model)
  return `<svg class="tide-tag" aria-hidden="true" viewBox="-9 -4 ${w + 18} ${h + 8}">
    <rect width="${w}" height="${h}" rx="5" fill="#2d4950" stroke="#819fa5" stroke-width=".7"/>
    <rect x="4" y="4" width="${w - 8}" height="${h - 8}" rx="3" fill="#132b32" stroke="#56717a" stroke-width=".5"/>
    <path d="M${w / 2 - 6} 8h12" stroke-linecap="round" stroke-width="2" stroke="#75929a"/>
    <path d="M${w / 2} 24v${h - 48}" stroke="#45646c" stroke-dasharray="1 3"/>
    ${windowPoints(model)
      .map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="#49636b"/>`)
      .join('')}
    ${edgeTicks(model)
      .map(
        ({ pixel, x, y }) => `<g transform="translate(${x} ${y})">
      <rect x="-1.9" y="-3.4" width="3.8" height="6.8" rx="1.5" fill="#071d24" stroke="#63838c" stroke-width=".55"/>
      <g data-tide-led="${pixel}"><circle r="7.6" opacity=".09" fill="#8affee"/><circle r="4.6" opacity=".25" fill="#81fce9"/>
      <rect x="-1.8" y="-3.3" width="3.6" height="6.6" rx="1.5" fill="#d2fff6"/></g>
    </g>`
      )
      .join('')}
    <circle cx="0" cy="${h * 0.2}" r="1.8" fill="#ff9f69"/>
  </svg>`
}
function choice(id, label, options) {
  return `<label><span>${label}</span><select name="tide-${id}" data-tide-field="${id}">${options.map((s, i) => `<option value="${i}">${e(s)}</option>`).join('')}</select></label>`
}
function ordinate(sum, zoom) {
  return 94 - 88 * Math.min(1, sum / (zoom ? 306 : 3060))
}
function curve(row, zoom) {
  return row.frames
    .map(
      ({ ms, sum }, i) =>
        (i ? 'L' : 'M') + ((ms / end) * 480).toFixed(1) + ' ' + ordinate(sum, zoom).toFixed(2)
    )
    .join('')
}
const lx = (mlx) => String(mlx / 1000) + ' lx'
const seconds = (t) => String(t / 1000) + ' 秒'
const duty = (v) => Math.round((v * 1000) / 3060) / 10 + '%'
export async function studio(model = 'AK50E', source = null) {
  const wasm = source || (await (await fetch('/bench.wasm')).arrayBuffer())
  let params = [model === 'EF47E' ? 2 : 0, 0, 0, 0]
  let zoom = false
  let data,
    reference,
    at = 12000,
    points = []
  const html = `<div class="tide stack">
  <div class="tide-settings">
   ${choice(
     0,
     '通行证与前盖',
     hardware.map((v) => v[2])
   )}
   ${choice(
     1,
     '展台往返',
     scenes.map((v) => v[3])
   )}
  </div>
  <section class="sun-card" aria-label="两种模式的输出对照">
   <div class="sun-title"><span class="mono" data-tide-name></span><span class="mono" data-tide-clock></span></div>
   <div class="tide-main">
    <div data-tide-tag></div>
    <div>
     <strong data-tide-stage></strong>
     <small data-tide-state></small>
     <div class="tide-values">
      <span>窗外来光<b data-tide-input></b></span>
      <span>自身回光<b data-tide-return></b></span>
      <span>上次积分<b data-tide-read></b></span>
      <span>点亮侧灯<b data-tide-count></b></span>
     </div>
    </div>
   </div>
   <div class="tide-key">
    <span>遮光熄灯 <b data-tide-active></b></span>
    <span>随光 <b data-tide-base></b></span>
   </div>
   <div class="sun-graph">
    <svg viewBox="0 0 480 100" preserveAspectRatio="none" aria-hidden="true">
     <rect x="120" width="200" height="100" fill="#0b1e27"/>
     <path d="M0 6H480M0 50H480M0 94H480" stroke="#3d6067" stroke-dasharray="4 5" fill="none"/>
     <path d="M120 0V100M320 0V100" stroke="#63838b" fill="none"/>
     <path data-tide-line stroke-width="3.4" stroke="#85f4d5" stroke-linejoin="round" fill="none"/>
     <path data-tide-ref stroke-width="2.1" stroke="#ffad78" stroke-linejoin="round" stroke-dasharray="5 4" fill="none"/>
     <path data-tide-pin stroke="#fdf2de" stroke-width="1"/>
     <circle data-tide-dot fill="#e0fcf4" stroke="#154546" stroke-width="2" r="5"/>
    </svg>
    <input type="range" name="tide-time" min="0" max="${end}" value="${at}" step="${tick}" aria-label="选择试光时刻">
   </div>
   <div class="sun-stops">${['展台', '暗厅', '复测', '返回'].map((name, i) => `<button type="button" data-action="tide-stop" data-n="${i}">${name}</button>`).join('')}</div>
   <div class="tide-inspect"><small data-tide-scale>0–100%</small><button type="button" aria-pressed="false" data-action="tide-zoom">放大低亮段</button></div>
   <div class="tide-report" data-tide-report role="status"></div>
  </section>
  <details open><summary>调整回光与传感器</summary>
  <div class="tide-settings">
   ${choice(
     2,
     '侧灯回光',
     gains.map((x) => x / 100 + ' 倍' + (x === 100 ? ' · 基准' : ' · 压力'))
   )}
   ${choice(
     3,
     '曝光时长',
     widths.map((x) => x + '%' + (x === 100 ? ' · 标称' : ''))
   )}
  </div>
  <p data-tide-info></p></details>
  <small>独立仿真，不读取或修改你的挂件。两条线分别运行固件的亮度控制。示意灯放大了低亮度差异，曲线为十灯 PWM 总量相对月白常亮满档的比例。</small>
  <details><summary>这台试光仪能说明什么</summary>
    <p>在第 6 秒给侧窗施加选定的光照和高反射边界，第 16 秒恢复到展台的 740 lx。侧灯和状态灯按当前输出参与回光。暗厅使用同样的高反射物体，模拟靠近衣物的情况。</p>
    <p>上次积分是最近一个完整曝光周期的光照平均值，模拟每 25 毫秒走一步。感光器量化后还要交叉核对两次曝光。改动曝光时长不会改动固件门槛。</p>
    <p>图中橙点标出感光窗所在侧。装配散射、布料、器件差异和启动电流需实物确认。漏光场景只要侧灯有输出，就额外叠加 0.9 lx。遮光熄灯只管彩灯，状态指示仍可发光。</p>
  </details>
 </div>`
  async function compute(p) {
    const pair = await Promise.all([passage(wasm, ...p, 2), passage(wasm, ...p, 1)])
    params = p
    ;[data, reference] = pair
    const center =
      data.blank < 0 || data.rise < 0
        ? exit + 1000
        : exit + tick * Math.floor((data.rise + data.blank) / (tick * 2))
    points = [3500, 12000, center, 22000]
  }
  await compute(params)
  function seek(root, ms) {
    if (!Number.isInteger(ms) || ms < 0 || ms > end || ms % tick) throw Error('时刻超出试光范围')
    at = ms
    const f = data.frames[ms / tick],
      b = reference.frames[ms / tick],
      k = ms < enter ? 0 : ms < exit ? 1 : ms < exit + Math.max(0, data.bright) ? 2 : 3
    const stage = ['展台', scenes[data.scene][0], data.fold < 0 ? '复测' : '出袋', '回到展台'][k]
    const msg = f.folded
      ? '已遮光 · 等待稳定光线'
      : f.transition === 1
        ? '已见强光 · 正在渐暗'
        : f.transition === 2
          ? '经过明暗分界 · 正在降亮'
          : !f.railActive
            ? '彩灯已关 · 核对来光'
            : f.transition === 3
              ? '亮度上升 · 等待复核'
              : f.unstable
                ? '两次曝光不一致'
                : f.shade === 255
                  ? '保留下三排 · 上两排熄灭'
                  : f.shade
                    ? '上两排降低亮度'
                    : f.cap === 255
                      ? '已到设定亮度'
                      : '正在调光'
    const set = (name, text) => {
      $('[data-tide-' + name + ']', root).textContent = text
    }
    let count = 0
    all('[data-tide-led]', root).forEach((el) => {
      const i = 3 * Number(el.dataset.tideLed),
        n = f.pixels[i] + f.pixels[i + 1] + f.pixels[i + 2]
      if (n) count++
      el.setAttribute('opacity', n ? Math.min(1, 0.47 + 0.53 * Math.sqrt(n / 306)).toFixed(3) : '0')
    })
    set('clock', seconds(ms) + ' / 24')
    set('stage', stage)
    set('state', msg)
    set('input', lx(f.input))
    set('return', lx(f.reflection))
    set('read', ms < 150 ? '待采样' : lx(f.exposure))
    set('count', count + ' / 10')
    set('base', duty(b.sum))
    set('active', duty(f.sum))
    const x = (ms / end) * 480
    $('[data-tide-dot]', root).setAttribute('cx', x)
    $('[data-tide-dot]', root).setAttribute('cy', ordinate(f.sum, zoom))
    $('[data-tide-pin]', root).setAttribute('d', 'M' + x + ' 0V100')
    const slider = $('[name="tide-time"]', root)
    slider.value = ms
    slider.setAttribute(
      'aria-valuetext',
      `${seconds(ms)}，${stage}，${msg}，${count} 颗，遮光输出 ${duty(f.sum)}，随光 ${duty(b.sum)}，回光 ${lx(f.reflection)}`
    )
    all('[data-action="tide-stop"]', root).forEach((el, i) =>
      el.setAttribute('aria-pressed', String(k === i))
    )
  }
  function controls(root) {
    all('[data-tide-field]', root).forEach((el, i) => {
      el.value = params[i]
    })
  }
  function paint(root) {
    controls(root)
    $('[data-tide-name]', root).textContent =
      data.model + ' / ' + (data.profile === 1 ? '日用' : '厚卡') + ' · 月白'
    $('[data-tide-tag]', root).innerHTML = silhouette(data.model)
    $('[data-tide-line]', root).setAttribute('d', curve(data, zoom))
    $('[data-tide-ref]', root).setAttribute('d', curve(reference, zoom))
    const stops = all('[data-action="tide-stop"]', root)
    stops[1].textContent = scenes[data.scene][0]
    stops[2].textContent = data.fold < 0 ? '复测' : '出袋'
    const first =
      data.fold >= 0
        ? '入袋 ' + seconds(data.fold) + '后熄灯'
        : data.scene === 0
          ? '暗厅保留低亮'
          : '入袋 10 秒内没有熄灯'
    const last = data.bright < 0 ? '未恢复满档' : '回到展台 ' + seconds(data.bright) + '后恢复满档'
    $('[data-tide-report]', root).textContent = first + '，' + last + '。'
    const f = data.frames[12000 / tick],
      b = reference.frames[12000 / tick]
    $('[data-tide-info]', root).textContent =
      `第 12 秒，随光回光 ${lx(b.reflection)}，遮光熄灯回光 ${lx(f.reflection)}。采用此版本采样中十灯全开回光最强的一组位置，前方与侧面间距分别为 ${hardware[params[0]][3]} mm。`
    seek(root, at)
  }
  return {
    html,
    paint,
    seek,
    controls,
    zoom(root) {
      zoom = !zoom
      $('[data-action="tide-zoom"]', root).setAttribute('aria-pressed', String(zoom))
      $('[data-tide-scale]', root).textContent = zoom ? '高于 10% 的点贴顶' : '0–100%'
      paint(root)
    },
    jump(root, i) {
      seek(root, points[i])
    },
    async update(root, i, v) {
      const next = params.slice()
      next[i] = v
      await compute(next)
      if ($('.tide', root)) paint(root)
    },
  }
}
