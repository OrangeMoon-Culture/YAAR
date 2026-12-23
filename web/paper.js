import { e, button, tiny, field, title, toggle, tabs, hint, icon } from './ui.js'
import { screenText } from './controls.js'

const N = 200
export const blankPaper = () => ({
  page: 0,
  cards: [
    {
      type: 'meet',
      heading: '散场集合',
      main: '17:30',
      lines: '北门 · 咖啡车旁\n等 10 分钟再走',
      foot: 'TEAM 04',
      inverse: false,
    },
    {
      type: 'route',
      heading: '今天的路线',
      main: '',
      lines: 'A12   交换小卡\nB07   盖章打卡\nC18   领取新刊\n北门   合照',
      foot: 'FIELD NOTES',
      inverse: false,
    },
  ],
})

export function pack(rgba, reverse = false, dither = false) {
  if (rgba.length !== N * N * 4) throw new Error('必须是 200 × 200 的像素')
  const out = new Uint8Array(5000)
  const light = new Float32Array(N * N)
  for (let i = 0; i < N * N; i++) {
    const a = rgba[4 * i + 3] / 255
    light[i] =
      a * (0.2126 * rgba[4 * i] + 0.7152 * rgba[4 * i + 1] + 0.0722 * rgba[4 * i + 2]) + 255 * (1 - a)
  }
  for (let i = 0; i < N * N; i++) {
    const white = light[i] >= 138
    if (white !== reverse) out[i >> 3] |= 1 << (7 - (i & 7))
    if (dither) {
      const err = (light[i] - (white ? 255 : 0)) / 16
      const x = i % N
      if (x + 1 < N) light[i + 1] += err * 7
      if (i + N < N * N) {
        if (x) light[i + N - 1] += err * 3
        light[i + N] += err * 5
        if (x + 1 < N) light[i + N + 1] += err
      }
    }
  }
  return out
}
export function unpack(raw) {
  if (raw.length !== 5000) throw new Error('每张纸卡需要 5,000 字节')
  const rgba = new Uint8ClampedArray(N * N * 4)
  for (let i = 0; i < N * N; i++) {
    const shade = raw[i >> 3] & (128 >> (i & 7)) ? 255 : 0
    rgba[4 * i] = rgba[4 * i + 1] = rgba[4 * i + 2] = shade
    rgba[4 * i + 3] = 255
  }
  return rgba
}
function fit(ctx, text, x, y, max, size, bold = 700, center = false) {
  ctx.textAlign = center ? 'center' : 'left'
  let s = String(text || '').trim()
  do {
    ctx.font = bold + ' ' + size + 'px Arial, "Microsoft YaHei", "PingFang SC", sans-serif'
    size--
  } while (ctx.measureText(s).width > max && size > 11)
  if (ctx.measureText(s).width > max) {
    const chars = Array.from(s)
    while (chars.length && ctx.measureText(chars.join('') + '…').width > max) chars.pop()
    s = chars.join('') + '…'
  }
  ctx.fillText(s, x, y)
}
// Rotate packed bits directly. Neither interpolation nor a different threshold
// should change a single pixel in a round trip through a downloaded bitmap.
export function rotatePaper(src, turns = 0) {
  if (!(src instanceof Uint8Array) || src.length !== 5000 || !Number.isInteger(turns))
    throw new Error('需要完整点阵和整数圈数')
  const q = ((turns % 4) + 4) % 4
  if (!q) return src.slice()
  const out = new Uint8Array(5000)
  for (let i = 0; i < 40000; i++) {
    if (!(src[i >> 3] & (128 >> (i & 7)))) continue
    const x = i % N,
      y = Math.floor(i / N)
    const to = q === 1 ? x * N + (199 - y) : q === 2 ? 39999 - i : (199 - x) * N + y
    out[to >> 3] |= 128 >> (to & 7)
  }
  return out
}
export function twoWay(src) {
  const rev = rotatePaper(src, 2)
  rev.set(src.subarray(0, 2500))
  return rev
}
function bidirectional(ctx, card, page) {
  ctx.fillRect(0, 0, 200, 21)
  ctx.fillStyle = '#fff'
  fit(ctx, card.heading, 7, 11, 157, 14)
  fit(ctx, page ? 'B' : 'A', 178, 11, 15, 14)
  ctx.fillStyle = '#000'
  fit(ctx, card.main, 100, 43, 186, 38, 900, true)
  const lines = card.lines
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .slice(0, 2)
  lines.forEach((s, i) => fit(ctx, s, 100, lines.length === 1 ? 79 : 70 + i * 18, 187, 16, 700, true))
  ctx.fillRect(0, 98, 200, 2)
}
export function drawCard(canvas, card, page) {
  const ctx = canvas.getContext('2d', { willReadFrequently: true, alpha: false })
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, N, N)
  ctx.fillStyle = '#000'
  ctx.textBaseline = 'middle'
  let result
  if (card.type === 'raw') {
    result = card.raw.slice()
    if (card.inverse) result = result.map((b) => b ^ 255)
  } else if (card.type === 'image') {
    if (card.image) {
      const { width: w, height: h } = card.image
      const ratio = Math.min(N / w, N / h)
      ctx.drawImage(card.image, (N - w * ratio) / 2, (N - h * ratio) / 2, w * ratio, h * ratio)
    }
  } else {
    if (card.type === 'meet' && card.twoWay) {
      bidirectional(ctx, card, page)
      result = twoWay(pack(ctx.getImageData(0, 0, N, N).data, !!card.inverse))
    } else {
      ctx.fillRect(0, 0, N, 31)
      ctx.fillStyle = '#fff'
      fit(ctx, card.heading, 9, 16, 144, 17)
      fit(ctx, '0' + (1 + page), 166, 16, 28, 16)
      ctx.fillStyle = '#000'
      const lines = card.lines
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean)
      if (card.type === 'meet') {
        fit(ctx, card.main, 100, 75, 182, 53, 800, true)
        ctx.fillRect(10, 108, 180, 2)
        lines.slice(0, 2).forEach((l, i) => fit(ctx, l, 100, 128 + i * 26, 180, i ? 15 : 21, 700, true))
      } else if (card.type === 'trade') {
        fit(ctx, card.main, 10, 61, 180, 30)
        ctx.fillRect(10, 85, 180, 2)
        lines.slice(0, 3).forEach((l, i) => fit(ctx, l, 10, 103 + i * 25, 180, 18, 600))
      } else {
        lines.slice(0, 5).forEach((l, i) => {
          const y = 48 + i * 27
          ctx.fillRect(10, y - 6, 13, 13)
          ctx.fillStyle = '#fff'
          ctx.fillRect(12, y - 4, 9, 9)
          ctx.fillStyle = '#000'
          fit(ctx, l, 31, y, 160, 17, 600)
        })
      }
      ctx.fillRect(9, 175, 182, 2)
      fit(ctx, 'Y /', 9, 188, 33, 13, 900)
      fit(ctx, card.foot, 37, 188, 154, 13, 700)
    }
  }
  if (!result)
    result = pack(ctx.getImageData(0, 0, N, N).data, !!card.inverse, card.type === 'image' && !!card.dither)
  if (card.turn) result = rotatePaper(result, card.turn)
  ctx.putImageData(new ImageData(unpack(result), N, N), 0, 0)
  return result
}

function displayReceipt(s, demo) {
  const r = s.display
  if (!r) return hint('旧版固件没有逐页回执。保存后请主动刷新并核对实物，或先升级到 1.4.0。', 'alert', 'warn')
  const label = (r.page ? 'B' : 'A') + ' 页' + (r.white ? '全白图' : '画面')
  const detail =
    r.stage === 0
      ? r.restored
        ? '上次确认过' + label + '。本次开机尚未刷新。'
        : '没有可用的刷新回执，屏上可能仍有旧图。'
      : r.stage === 3
        ? label + (demo ? '模拟刷新已完成。' : '驱动已完成刷新流程。请目视核对实际画面及残影。')
        : r.stage === 4
          ? '刷新未确认。请检查电源、接线与模块，核对后重新请求。'
          : label + ' · ' + screenText[r.stage] + '。'
  const delay = [1, 5].includes(r.stage) && r.remaining > 0
  const pending = delay ? '保护间隔还剩约 ' + Math.ceil(r.remaining / 1000) + ' 秒。重读状态可更新。' : ''
  const buttonHtml = delay && demo ? button('paper-skip', '模拟等到间隔结束', 'clock', 'small') : ''
  return `<div class="screen-receipt" role="status">${hint(detail + pending, r.stage === 3 ? 'check' : 'paper', r.stage === 4 ? 'warn' : '')}${buttonHtml}</div>`
}
export function paper(d) {
  const { cards, page } = d.paper,
    c = cards[page],
    s = d.session?.state
  const shapes = { meet: '集合牌', route: '路线单', trade: '交换卡', image: '本地图片' }
  if (c.type === 'raw') shapes.raw = '点阵'
  const lines = c.type === 'meet' ? 2 : c.type === 'trade' ? 3 : 5
  return `<div class="columns studio">
   <section class="panel stack">
    ${title('卡片内容', '只在此页面排版。离开前记得写卡或下载。')}
    ${c.type === 'raw' && c.meeting ? hint('见面码 ' + c.meeting.code.slice(-5) + ' · ' + c.meeting.until + ' 前互递。写入时联网核对，过期需另刷白屏。', 'swap') : ''}
    ${tabs(shapes, c.type, 'paper-type')}
    <form data-form="paper" class="stack">
     ${
       ['raw', 'image'].includes(c.type)
         ? `<p>${c.type === 'raw' ? '当前显示设备回读或导入的原始点阵。' : '选择一张图片，保持比例缩放并转成二值点阵。'}</p>
       ${c.type === 'image' ? toggle('dither', '模拟灰度', '用稀疏黑点保留阴影细节。', c.dither) : ''}`
         : field('标题', 'heading', c.heading, 18) +
           (c.type !== 'route'
             ? field(c.type === 'meet' ? '集合时间' : '我带来了', 'main', c.main, 18)
             : '') +
           `<label class="field"><span>正文，最多 ${lines} 行</span><textarea name="lines" rows="${Math.max(lines, 3)}" maxlength="200">${e(c.lines)}</textarea></label>
      <small>超长行会在预览中省略，请在写入前核对。</small>` +
           (c.type === 'meet' && c.twoWay ? '' : field('页脚', 'foot', c.foot, 28))
     }
     <label class="upload btn">${icon('upload', 17)}导入图片或 5,000 字节点阵
      <input type="file" id="art-file" accept="image/png,image/jpeg,image/webp,.bin"></label>
     ${c.type === 'meet' ? toggle('twoWay', '双向集合牌', '上下各排一份，翻转 180° 仍可读。此版省略页脚。', !!c.twoWay) : ''}
     ${toggle('inverse', '反转黑白', '', c.inverse)}
    </form>
    ${hint('屏幕断电后仍显示最后一张。避免写手机号、订单号、个人住址等敏感内容。', 'lock')}
    <section class="liner-block stack">
      ${title('纸质配件', '为两种尺寸打印灯位垫纸和背面操作贴。')}
      ${button('liners', '制作垫纸与操作贴', 'file')}
      ${button('tickets', '制作无料交换折票', 'swap')}
    </section>
   </section>
   <div class="right-stack">
    <section class="panel stack preview">
     ${tabs({ 0: '卡片 A', 1: '卡片 B' }, String(page), 'paper-page')}
     <button type="button" class="screen-wrap" data-action="paper-zoom" aria-label="放大预览"><canvas id="paper-canvas" width="200" height="200" aria-label="200 像素黑白卡片预览"></canvas></button>
     <div class="row paper-angles"><small class="mono" id="paper-size">200 × 200 / ${90 * (c.turn || 0)}°</small>
      ${button('paper-turn', '顺时针转 90°', 'sync', 'small')}</div>
     <div class="actions equal">
       ${button('png', '保存 PNG', 'download', 'small')}
       ${button('bin', '导出点阵', 'file', 'small')}
     </div>
     ${button(s?.bound ? 'write-paper' : 'connect', s?.bound ? '写入当前页' : '连接设备', 'upload', 'orange')}
    </section>
    <section class="panel stack">
     ${title('挂件上的页面', s?.bound ? (s.cards & 1 ? 'A 已存' : 'A 空白') + ' · ' + (s.cards & 2 ? 'B 已存' : 'B 空白') : '连接后可回读、刷新和擦除', s ? tiny('paper-check', '读取状态', 'sync') : '')}
     ${
       s?.bound
         ? `<div class="row"><b>电子纸扩展</b>${button('panel', s.panel ? '停用' : '启用', 'chip', 'small')}</div>
      ${s.panel ? displayReceipt(s, d.version?.demo) : ''}
      <div class="actions">
       ${s.cards & (1 << page) ? button('read-paper', '回读', 'download', 'small') + (s.panel ? button('show-paper', '刷新显示', 'eye', 'small') : '') + button('erase-paper', '删存档', 'bin', 'small danger') : ''}
       ${s.panel ? button('white-paper', '刷成白屏', 'paper', 'small') : ''}
      </div>`
         : hint('没有安装电子纸也可以制作和导出黑白卡片。', 'paper')
     }
    </section>
   </div>
  </div>`
}
export function paperGuide() {
  return `<div class="stack">
    <p>仅适用接在 J3 的 Waveshare 1.54 英寸黑白 V2 扩展板。装好后再启用电子纸，写入只是保存图像，需要另点“刷新显示”。</p>
    <p>真实挂件在两次刷屏之间至少等 180 秒，电池低于 3.75 V 时会延后刷新。固件 1.4.1 起，接入 USB 时需达到 3.90 V。读到“已完成”后请再看一眼屏幕。试验台只模拟刷新应答。</p>
    <p>屏幕方向不符时，每页可单独转 90°。想让领取物料的双方都能读时间，可选双向集合牌。点阵导出、写入和放大预览共用同一幅图。</p>
    <p>写入同一页会撤销原回执。只有完成刷新且仍为原版本的页面，才会参与定期重刷。白屏还在等待时，删除或覆盖该页会取消这次刷新。</p>
    <p>两页都写好后，断开连接，非组队、非暂停模式双击左键切换显示页。</p>
    ${hint('删除存档不会清除物理屏幕。转交前先刷成白屏，确认确实变白后再删除两页数据。', 'alert', 'warn')}
  </div>`
}
export async function importArt(file, c) {
  if (!file || file.size > 6 * 1024 * 1024) throw new Error('请使用 6 MB 内的图片或点阵文件')
  if (file.name.toLowerCase().endsWith('.bin')) {
    if (file.size !== 5000) throw new Error('点阵必须正好为 5,000 字节')
    c.turn = 0
    c.raw = new Uint8Array(await file.arrayBuffer())
    c.type = 'raw'
    c.inverse = false
    return
  }
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type))
    throw new Error('支持 PNG、JPEG 和 WebP')
  const image = await createImageBitmap(file, { resizeQuality: 'high' })
  if (image.width * image.height > 18000000) {
    image.close()
    throw new Error('请使用小于 1,800 万像素的图片')
  }
  c.image?.close?.()
  c.turn = 0
  c.image = image
  c.type = 'image'
  c.dither = true
  c.inverse = false
}
