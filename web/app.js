import {
  $,
  all,
  attr,
  e,
  button,
  tiny,
  hint,
  icon,
  submit,
  toggle,
  field,
  title,
  renderFile,
  downloadFile,
  MODES_NOTE,
} from './ui.js'
import { ownerCode, OP, bytes, unb64, utf8, verifyImage, receiptOf, verifyReceipt } from './wire.js'
import { chooseBadge } from './device.js'
import { startMeeting } from './meeting.js'
import { passBitmap, stamp } from './passcode.js'
import { startPortrait } from './portrait.js'
import { api, StationError, stage, syncRow, listLocal, removeLocal, portableBatch } from './archive.js'
import * as V from './views.js'
import * as C from './controls.js'
import * as A from './agenda.js'
import * as Solo from './solo.js'
import * as Collection from './collection.js'
import * as Tickets from './tickets.js'
import { readPlan, planView } from './energy.js'
import { paper, blankPaper, drawCard, paperGuide, importArt, pack } from './paper.js'
import { drawInsert, drawLegend, printModels, printSheet, printEdition } from './insert.js'
import * as Daylight from './daylight.js'
import * as Tide from './tide.js'
import { Lab, lab, paintLab } from './lab.js'
import { ticket, review, localDate, loadReview } from './review.js'

const root = $('#app'),
  dialog = $('#dialog'),
  feedback = $('#toast')
const labels = { add: '添加登录名', password: '修改登录密码', remove: '移除登录名', erase: '注销档案' }
const makeState = () => ({
  version: null,
  home: null,
  session: null,
  offline: false,
  standalone: false,
  unit: '',
  route: 'desk',
  scope: 'all',
  history: null,
  review: null,
  group: 'friends',
  criteria: 'all',
  matches: null,
  local: [],
  batches: [],
  paper: blankPaper(),
  agendaNames: null,
  agendaDraft: null,
  lab: null,
  labModel: 'AK50',
  peers: null,
})
const d = makeState()
let closeMeeting,
  sunPanel,
  tidePanel,
  busy = false,
  toastTimer,
  confirmFn,
  abort,
  importRow,
  labLoop
const card = () => d.paper.cards[d.paper.page]
function drawFronts(value) {
  const edition = $('[name="linerEdition"]', dialog).value
  const [ak, ef] = printModels(edition)
  drawInsert($('#liner-AK50'), ak, 8, value)
  drawInsert($('#liner-EF47'), ef, 8, value)
  drawLegend($('#guide-day'), ak, 'daily', 10)
  drawLegend($('#guide-team'), ef, 'team', 10)
  $('#liner-note').textContent =
    edition === 'E1'
      ? '逐光薄垫纸与板顶齐平，橙线对准侧灯。底部四个白色圆窗保持透光，侧面感光窗避开贴纸和胶带。'
      : edition === 'D2'
        ? '对齐卡边橙线与侧灯。右上角是 01，顺时针排列。'
        : '白色圆窗对准正面灯，保持透光。'
}
const painter = () => drawCard($('#paper-canvas'), card(), d.paper.page)

function toast(text, bad = false) {
  const inline = dialog.open && $('[data-feedback]', dialog)
  if (inline) {
    inline.textContent = text
    inline.hidden = false
    inline.classList.toggle('bad', bad)
    inline.scrollIntoView({ block: 'nearest' })
    return
  }
  clearTimeout(toastTimer)
  feedback.textContent = text
  feedback.className = bad ? 'on bad' : 'on'
  toastTimer = setTimeout(
    () => {
      feedback.className = ''
    },
    bad ? 6500 : 3400
  )
}
function hide() {
  if (dialog.open) dialog.close()
  dialog.replaceChildren()
  confirmFn = null
  sunPanel = null
  tidePanel = null
  importRow = null
}
function modal(label, body, large = false) {
  dialog.className = large ? 'large' : ''
  dialog.innerHTML = `<div class="dialog-head"><h2 id="dialog-title">${e(label)}</h2>${tiny('close', '关闭', 'close')}</div>
   <div class="dialog-body">${body}<p role="alert" class="inline" data-feedback hidden></p></div>`
  if (!dialog.open) dialog.showModal()
  dialog.scrollTop = 0
  $('.dialog-head button', dialog)?.focus({ preventScroll: true })
}
function confirmAction(label, note, fn, cta = '确认', danger = false) {
  confirmFn = fn
  modal(
    label,
    `<div class="stack"><p>${e(note)}</p><div class="actions end">
    ${button('close', '取消')}${button('confirmed', cta, 'check', danger ? 'alarm' : 'orange')}
    </div></div>`
  )
}
function progress(label, description, cancel = true) {
  abort = cancel ? new AbortController() : null
  modal(
    label,
    `<div class="stack"><p>${e(description)}</p>
    <progress id="progress" max="1" aria-label="进度"></progress><small id="step"></small>
    ${cancel ? button('cancel', '取消传输', 'close') : ''}</div>`
  )
  return (i, n) => {
    if (!$('#progress')) return
    $('#progress').value = i / n
    $('#step').textContent = i.toLocaleString() + ' / ' + n.toLocaleString()
  }
}
async function run(fn) {
  if (busy) {
    toast('请等待当前操作完成')
    return
  }
  busy = true
  document.body.setAttribute('aria-busy', 'true')
  try {
    await fn()
  } catch (err) {
    if (d.session?.closed) {
      A.interrupted(d, $('.ag-form', dialog))
      d.session = null
      if ($('.ag-form,.ag-overview', dialog)) hide()
      render()
    }
    if (err instanceof StationError && err.status === 401 && d.home) {
      reset()
      render()
    } else if (err instanceof StationError && err.status === 0) {
      d.offline = true
      if (d.home) render()
    }
    const msg =
      err.name === 'NotFoundError'
        ? '未选择设备，请短按右键再试。独行或按需见面时需长按右键两秒。'
        : err.name === 'NetworkError'
          ? '蓝牙错误。请检查系统配对并尝试兼容短写入。'
          : err.name === 'NotAllowedError'
            ? '请检查浏览器蓝牙与设备权限。'
            : err.message || '无法完成操作'
    toast(msg, true)
  } finally {
    busy = false
    abort = null
    document.body.removeAttribute('aria-busy')
    const cancel = $('[data-action="cancel"]', dialog)
    if (cancel) cancel.remove()
  }
}
function drop() {
  d.session?.close()
  d.session = null
  d.lab?.persist()
}
function reset() {
  closeMeeting?.()
  closeMeeting = null
  hide()
  drop()
  d.paper.cards.forEach((c) => c.image?.close())
  const version = d.version
  Object.assign(d, makeState(), { version })
}
async function refreshLocal() {
  const ids = (d.home?.devices || []).map((b) => b.unit)
  if (d.session?.state?.unit) ids.push(d.session.state.unit)
  d.local = await listLocal(ids).catch(() => [])
}
async function refresh() {
  if (!d.standalone) {
    d.home = await api('home')
    d.offline = false
    if (d.scope === 'all') d.history = null
    else d.history = await api('history', { scope: d.scope })
  }
  await refreshLocal()
}
function render(register = false) {
  clearInterval(labLoop)
  if (!d.home && !d.standalone) {
    root.innerHTML = V.login(d, register)
    return
  }
  root.innerHTML = V.shell(d)
  const renderers = { desk: V.desk, journal: V.journal, people: V.people, paper, lab, profile: V.profile }
  $('#page').innerHTML = renderers[d.route](d)
  if (d.route === 'paper') painter()
  if (d.route === 'lab') {
    paintLab(d.lab)
    labLoop = setInterval(() => {
      if (!dialog.open && !document.hidden && !busy) d.lab.step()
      else d.lab.last = performance.now()
      if (!document.hidden) paintLab(d.lab)
    }, 70)
  }
}
async function done(text = '', reload = false) {
  if (reload) await refresh()
  hide()
  render()
  if (text) toast(text)
}
async function prepareLab(model = d.labModel) {
  if (d.lab?.b.model === model) return
  d.lab?.persist()
  const storage = d.version?.demo ? 'yaar-' + d.version.demo_id + '-' + model : null
  d.lab = await Lab.create(model, storage, d.peers)
  d.labModel = model
}
async function go(route) {
  hide()
  if (route === 'lab') await prepareLab()
  if (route === 'journal' && d.home && !d.offline) await refresh()
  if (route === 'people' && d.home && !d.offline) {
    await refresh()
    d.matches = null
  }
  d.route = route
  render()
  scrollTo({ top: 0, behavior: 'instant' })
  $('#main')?.focus({ preventScroll: true })
}
async function initialize() {
  reset()
  try {
    d.version = await api('version', {}, 4000)
  } catch {
    d.version = null
    d.offline = true
    render()
    return
  }
  if (!d.version.has_session) {
    render()
    return
  }
  try {
    await refresh()
    if (d.version.demo) await enterDemo()
  } catch (err) {
    if (!(err instanceof StationError && err.status === 401)) {
      render()
      throw err
    }
  }
  render()
}
async function enterDemo() {
  if (!d.home || !d.version.demo) return
  d.peers = (await api('demo.peers')).peers
  if (d.home.account !== 'experience0') return
  const selected = d.home.devices.find((b) => b.model === 'AK50') || d.home.devices[0]
  if (selected) d.unit = selected.unit
  await prepareLab(selected?.model)
  if (!d.lab.b.state().asleep) d.session = await d.lab.b.connect()
}
async function demo(as) {
  reset()
  await api('demo', { as })
  await refresh()
  await enterDemo()
  await done()
}
function session(bound = true) {
  if (!d.session || d.session.closed) throw new Error('请先连接设备')
  if (bound && !d.session.state?.bound) throw new Error('请先在设备中枢关联这台挂件')
  return d.session
}
function archiveBoard() {
  const s = session()
  if (!d.home?.devices.some((b) => b.unit === s.state.unit)) throw new Error('当前档案未关联这台挂件')
  return s
}

function bindForm() {
  if (!d.home) throw new Error('请登录站点后再关联设备')
  const s = session(false)
  if (d.home.devices.some((b) => b.unit === s.state.unit)) throw new Error('这台设备已在当前档案中')
  modal('关联这台通行证', C.boardForm(d, { model: s.model, color: s.state.cfg.color }, true))
}
async function afterConnect() {
  const s = session(false)
  A.reconcile(d)
  d.unit = s.state.unit
  await refreshLocal()
  hide()
  render()
  if (d.home && !d.home.devices.some((b) => b.unit === s.state.unit)) bindForm()
  else toast('已连接 ' + s.model + '，断开后恢复收发')
}
async function connect() {
  if (d.session) return modal('已连接', C.diagnose(d))
  if (d.version?.demo) {
    if (d.home?.account !== 'experience0')
      return confirmAction(
        '切换到设备持有人',
        '同伴视角用于查看被动相遇与好友互动。模拟主挂件属于云间。',
        () => demo('owner'),
        '切换为云间'
      )
    await prepareLab(V.current(d).model)
    d.session = await d.lab.b.connect()
    return afterConnect()
  }
  modal('连接 YAAR 挂件', C.connectForm())
}
async function connectReal(data) {
  if (d.version?.demo || d.session) throw new Error('请先退出演示或断开当前连接')
  const owner = ownerCode(data.get('owner'))
  const input = $('input[name="owner"]', dialog)
  if (input) input.value = ''
  let s
  try {
    s = await chooseBadge(owner, data.has('small'), () => {
      if (!s || s !== d.session) return
      A.interrupted(d, $('.ag-form', dialog))
      d.session = null
      s.close()
      if ($('.ag-form,.ag-overview', dialog)) hide()
      render()
      toast(
        d.agendaDraft
          ? '连接中断。重新连接同一台挂件再打开行程，可恢复临时草稿。'
          : '连接已断开，请重新连接后核对未完成的操作',
        true
      )
    })
  } finally {
    owner.key.fill(0)
  }
  d.session = s
  await afterConnect()
}
async function control(op, arg, success) {
  const s = session(op !== OP.TEST)
  await s.call(op, arg)
  await s.info()
  d.lab?.persist()
  return done(success)
}
async function bindOrEdit(form, data) {
  const { bind, unit } = form.dataset
  const values = { label: data.get('label'), operator: data.get('operator'), color: +data.get('color') }
  if (!values.label.trim() || !values.operator.trim()) throw new Error('请填写昵称和展示身份')
  if (bind === '1') {
    const s = session(false)
    if (!s.state.bound) {
      await s.call(OP.BIND)
      await s.info()
    }
    const seed = await s.discoverySeed()
    const answer = await api('device.bind', { ...values, model: s.model, seed })
    if (answer.unit !== s.state.unit) throw new Error('站点与设备索引不一致，请重试')
    d.unit = answer.unit
  } else await api('device.edit', { ...values, unit })
  return done('设备档案已保存', true)
}
function release(unit) {
  const b = d.home.devices.find((x) => x.unit === unit)
  if (!b) throw new Error('找不到设备关联')
  const same = d.session?.state?.unit === unit
  if (same && (d.session.state.count || d.session.state.storageFault))
    throw new Error('请先处理存储异常并同步所有记录')
  const note = same
    ? '将清除挂件中的行程、两页点阵、发现身份与档案关联。电子纸会保留最后的画面，请先刷白并目视确认。'
    : '当前未连接对应挂件。只撤销本站发现身份，挂件上的记录、画面和归属码都不会清除，撤销后不能再以此身份上传。若要转交设备，先连接设备完成本机清除。'
  modal(
    same ? '解除设备关联' : '撤销本站关联',
    `<form class="stack" data-form="release" data-same="${+same}" data-unit="${attr(unit)}">
      <p>${e(b.label)} · ${e(b.model)}</p>${hint(note, 'alert', 'warn')}
      ${field('输入 DROP 确认', 'confirm', '', 4, 'text', 'required pattern="DROP" autocomplete="off"')}
      <button class="btn alarm" type="submit">确认解除</button>
    </form>`
  )
}
async function releaseNow(form, data) {
  const { unit, same } = form.dataset
  if (data.get('confirm') !== 'DROP') throw new Error('确认文字不匹配')
  if (same === '1') {
    const s = archiveBoard()
    if (s.state.unit !== unit) throw new Error('目标设备已改变，请重新操作')
    await s.call(OP.RELEASE, utf8('DROP'))
    A.forgetAgenda(d)
    drop()
    // Once the unit is empty, a lost server reply must not cause a second release on another unit.
    form.dataset.same = '0'
  }
  await api('device.release', { unit, confirm: 'DROP' })
  d.unit = ''
  return done(same === '1' ? '设备已清除并解除关联' : '已撤销本站关联', true)
}
async function showArchives() {
  await refreshLocal()
  d.batches = d.home && !d.offline ? (await api('batches')).items : []
  modal('备份与同步', C.archives(d))
}
async function prepareSync() {
  if (!d.session) return connect()
  const s = session()
  if (d.home && !d.home.devices.some((b) => b.unit === s.state.unit)) return bindForm()
  await s.info()
  render()
  if (!s.state.count) {
    modal(
      '没有待同步的记录',
      `<div class="stack"><p>断开连接后，用雷达记录附近的通行证，或同时短按两键记书签。</p>
     ${button('archives', '查看备份', 'save')}
     ${d.version?.demo ? button('lab', '打开试验台', 'lab') : button('disconnect', '断开连接', 'bluetooth')}</div>`
    )
    return
  }
  modal('同步相遇记录', C.syncForm(d))
}
async function finishSync(row, key) {
  const result = await syncRow(key, row, d.session)
  await refresh()
  d.lab?.persist()
  await done('已入档 ' + result.count + ' 条。' + (result.ack ? '设备已确认清空。' : '设备原件未改动。'))
}
async function sync(data, upload) {
  const s = upload ? archiveBoard() : session()
  const onProgress = progress('读取相遇', '请保持连接，暂存完成前不会清空设备。', false)
  const row = await stage(s, data.get('city'), onProgress)
  if (!row) return done('没有新记录')
  await refreshLocal()
  if (!upload) return done('已加密暂存 ' + row.count + ' 条，挂件继续保留原件')
  try {
    $('#step').textContent = '已加密暂存，正在等待站点回执'
    await finishSync(row, s.key)
  } catch (err) {
    await refreshLocal()
    if (d.local.some((x) => x.id === row.id)) err.message += '。加密副本仍在，可在备份与同步中补传。'
    throw err
  }
}
async function importArchive(row) {
  if (!d.home?.devices.some((b) => b.unit === row?.unit)) throw new Error('请登录原档案并检查设备关联')
  if (!Number.isSafeInteger(row.count) || row.count < 1 || row.count > 1536) throw new Error('备份计数不正确')
  if (d.session?.state?.unit === row.unit) return finishSync(row, d.session.key)
  importRow = row
  modal('解锁暂存', C.unlockArchive(row))
}
async function exportBatch(r) {
  const batch = await api('export', { unit: r.unit, generation: r.generation })
  const sum = await receiptOf(batch)
  if (sum.sha256 !== r.sha) throw new Error('批次已更新，请重开备份页')
  renderFile('yaar-' + r.unit.slice(-8) + '-' + r.generation + '.json', batch)
  hide()
  toast('原始备份含相遇数据，请妥善保管')
}

async function contact(ds, confirmed = false) {
  const { tag, op } = ds
  if (!confirmed && ['block', 'remove'].includes(op)) {
    const text = op === 'block' ? '双方将不再显示彼此，并解除已有关系。' : '将解除双方的好友关系。'
    return confirmAction(
      op === 'block' ? '屏蔽同好' : '移除好友',
      text,
      () => contact(ds, true),
      '确认',
      true
    )
  }
  await api('contact', { tag, action: op, on: ds.on === '1' })
  d.matches = null
  d.review = null
  await done(op === 'greet' ? '已送出今天的问候' : '关系已更新', true)
}
async function showReview(iso) {
  d.review = await loadReview(api, iso)
  modal('散场回看', review(d.review), true)
  if ($('#ticket')) ticket($('#ticket'), d.review.summary)
}
function putMeetingCard(c) {
  const raw = passBitmap(c.code)
  confirmAction(
    '放入见面码',
    '替换纸卡编辑器中 ' +
      (d.paper.page ? 'B' : 'A') +
      ' 页草稿。有效至 ' +
      stamp(c.expires) +
      '（北京时间）。写入挂件后还要手动刷新，过期或断电都不会擦掉画面。',
    async () => {
      card().image?.close()
      d.paper.cards[d.paper.page] = {
        ...blankPaper().cards[d.paper.page],
        type: 'raw',
        raw,
        turn: 0,
        meeting: { code: c.code, actor: d.home.me.tag, until: stamp(c.expires) },
      }
      await go('paper')
    },
    '使用此草稿'
  )
}
function putTicket() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 200
  ticket(canvas, d.review.summary, true)
  const raw = pack(canvas.getContext('2d').getImageData(0, 0, 200, 200).data)
  confirmAction(
    '放入纸卡编辑器',
    '将替换当前编辑器中的 ' + (d.paper.page ? 'B' : 'A') + ' 页草稿。挂件上的页面不会改变。',
    async () => {
      Object.assign(card(), { raw, meeting: null, agendaUnit: null, type: 'raw', inverse: false, turn: 0 })
      await go('paper')
    },
    '继续'
  )
}
async function imageFile(canvas, name) {
  const data = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!data) throw new Error('无法导出图片')
  downloadFile(name, data, 'image/png')
}
async function update() {
  const s = archiveBoard()
  await s.info()
  const state = s.state
  const v = d.version?.firmware?.[s.model]
  if (!v) return toast('本站暂未发布这款设备的升级包')
  if (v === state.version) return toast('已是本站当前版本 ' + v)
  if (state.count) throw new Error('请先同步挂件中的记录，再开始升级')
  if (state.low || state.mv > 4280 || state.mv < (state.usb ? 3650 : 3750))
    throw new Error('请检查电池和温控，电源条件暂不满足升级要求')
  const { image, manifest } = await api('firmware', { model: s.model })
  const raw = unb64(image)
  await verifyImage(s.model, state.version, manifest, raw)
  confirmAction(
    '更新 ' + s.model + ' 到 ' + v,
    (manifest.development_key ? '当前包使用开发密钥，只适合工程样机。' : '') +
      '保持供电与页面前台运行。传输完成后设备会重启，完成后须重连核对版本。',
    async () => {
      const cb = progress('传输升级包', '仅在设备完成签名和板型校验后才会尝试启动。')
      await s.update(manifest, raw, cb, abort.signal)
      drop()
      await done('升级包已提交。重启后请重连，核对版本 ' + v)
    },
    '开始升级'
  )
}

async function writePaper(white = false) {
  const s = session()
  if (!white && card().agendaUnit && card().agendaUnit !== s.state.unit) throw Error('行程草稿属于另一台挂件')
  if (!white && card().type === 'image' && !card().image) throw new Error('请先导入一张图片')
  const page = d.paper.page
  const raw = white ? new Uint8Array(5000).fill(255) : painter()
  const meeting = !white && card().type === 'raw' && card().meeting
  const write = async () => {
    if (meeting) {
      if (card().inverse) throw Error('见面码请使用白底黑码，先关闭反色')
      if (meeting.actor !== d.home?.me.tag || s !== archiveBoard()) throw Error('请核对登录档案与目标挂件')
      const result = await api('exchange.status', { actor: meeting.actor }, 5000)
      if (result.card?.code !== meeting.code) throw Error('本轮见面码已失效，请重新领码')
      if (s !== session()) throw Error('请重连原挂件')
    }
    const cb = progress('写入纸卡', '正在写入 ' + (page ? 'B' : 'A') + ' 页，完成后逐字节回读核对。')
    await s.putCard(page, raw, cb, abort.signal)
    d.lab?.persist()
    if (white) {
      await s.call(OP.SHOW, bytes(page))
      await s.info()
      return done('全白画面已提交，请等刷新完成并检查实体屏幕')
    }
    return done('写入与回读一致。' + (s.state.panel ? '需要显示时请选择刷新。' : '已存至挂件。'))
  }
  if (white || s.state.cards & (1 << page))
    return confirmAction(
      white ? '刷成白屏' : '覆盖设备存档',
      '会覆盖挂件上的 ' +
        (page ? 'B' : 'A') +
        ' 页。' +
        (white ? '刷新期间请保持电量，等屏幕确实变白再断电。' : '需要保留时请先回读并下载。'),
      write,
      '写入'
    )
  return write()
}
function archiveName(ext) {
  return 'yaar-page-' + (d.paper.page ? 'B' : 'A') + '.' + ext
}
async function simulate(action, ds) {
  const l = d.lab,
    b = l.b
  if (action === 'sim-connect') {
    d.unit = d.home.devices.find((x) => x.model === b.model)?.unit || ''
    if (d.home?.account !== 'experience0') return connect()
    await go('desk')
    return connect()
  }
  if (action === 'sim-key') {
    if (+ds.i === 0 && b.state().connected) throw new Error('请先断开配置连接')
    if (+ds.i === 0 && +ds.code === 1 && !d.version?.demo) toast('模拟窗口持续 90 秒，不能连接到真实站点。')
    b.press(+ds.i, +ds.code)
    l.advance(20)
    paintLab(l)
    return
  }
  if (action === 'sim-pause') l.paused = !l.paused
  if (action === 'sim-advance') l.advance(+ds.ms)
  if (action === 'sim-act') {
    if (l.scene === 'agenda') await l.nextReminder()
    else l.act()
  }
  if (action === 'sim-arrange') l.arrange(ds.layout)
  if (action === 'sim-source') l.changeSource(+ds.source)
  if (action === 'sim-rail') l.fault(+ds.fault)
  if (action === 'sim-scene') {
    l.setup(ds.key)
    if (l.rhythm && window.matchMedia('(prefers-reduced-motion: reduce)').matches) l.paused = true
  }
  if (action === 'sim-power') {
    if (b.state().connected) throw new Error('请先断开虚拟连接')
    l.usb = !l.usb
    l.thermal = true
    b.power(0, b.state().mv, l.usb, l.thermal)
  }
  if (action === 'sim-interlock' && l.usb) {
    l.thermal = !l.thermal
    b.power(0, b.state().mv, true, l.thermal)
    l.log(l.thermal ? '温控恢复，重新确认电压' : '温控未放行，暂停大负载')
  }
  if (['sim-reset', 'sim-reboot'].includes(action)) {
    const restart = (resume) => {
      if (!resume) A.forgetAgenda(d)
      if (b.state().connected) drop()
      b.boot(resume)
      d.lab = new Lab(b, l.storage, d.peers)
      d.lab.persist()
      return done(resume ? '已恢复虚拟闪存' : '已重置试验台')
    }
    if (action === 'sim-reset')
      return confirmAction(
        '重置试验台',
        '丢弃主挂件在试验台上的设置、纸卡和未入档记录。站点档案不受影响。',
        () => restart(false),
        '确认重置',
        true
      )
    return restart(true)
  }
  render()
  if (l.rhythm && $('#tempo')) {
    const target = all('[data-action]').find(
      (el) => el.dataset.action === action && ['key', 'ms', 'layout'].every((k) => el.dataset[k] === ds[k])
    )
    target?.focus({ preventScroll: true })
    if (action === 'sim-scene') $('#tempo').scrollIntoView({ block: 'nearest' })
  }
}
function openAgenda(edit = false, verified = false) {
  const a = session().state.agenda
  if (!a) throw Error('请升级到 1.6.0 或更新固件')
  if (!a.error && !a.cleanup && (edit || d.agendaDraft || !a.rows.length)) {
    modal('离线行程', A.editor(d), true)
    A.live($('.ag-form', dialog), session().state)
  } else {
    modal('离线行程', A.overview(d, verified), true)
    A.paint(d)
  }
}
async function submitAgenda(form) {
  const s = session()
  const draft = A.readDraft(form)
  const fresh = await s.info()
  A.validate(draft, fresh.agenda, fresh.cfg)
  await s.setAgenda(draft.rows, draft.dark)
  A.remember(d, draft.rows)
  d.lab?.persist()
  render()
  openAgenda(false, true)
}
function putAgenda() {
  const s = session()
  const rows = A.namedRows(d)
  const raw = A.drawAgendaPaper(document.createElement('canvas'), rows)
  confirmAction(
    '放入纸卡编辑器',
    '时间和名称将替换当前 ' +
      (d.paper.page ? 'B' : 'A') +
      ' 页草稿。之后如写入挂件，旁人也能看到。清除提醒不会清除已经写入的电子纸。',
    async () => {
      if (s !== session()) throw Error('目标设备已改变')
      card().image?.close()
      d.paper.cards[d.paper.page] = {
        ...blankPaper().cards[d.paper.page],
        raw,
        type: 'raw',
        turn: 0,
        agendaUnit: s.state.unit,
      }
      await go('paper')
    },
    '使用此草稿'
  )
}
async function act(action, ds) {
  if (Object.hasOwn(V.sections, action)) return go(action)
  if (action.startsWith('sim-')) return simulate(action, ds)
  switch (action) {
    case 'go':
      return go(ds.tab)
    case 'retry':
      return initialize()
    case 'refresh':
      return done('已刷新', true)
    case 'standalone':
      d.standalone = true
      d.offline = true
      return go('desk')
    case 'show-register':
      return render(true)
    case 'show-login':
      return render()
    case 'demo':
      return demo(ds.as)
    case 'switch-demo':
      return demo(d.home.account === 'experience0' ? 'friend' : 'owner')
    case 'logout':
      await api('logout')
      reset()
      return render()
    case 'confirmed':
      return confirmFn?.()
    case 'guide':
      return modal('按键速查', C.guide())
    case 'meeting':
      closeMeeting?.()
      closeMeeting = startMeeting({
        actor: d.home?.me.tag,
        label: d.home?.me.nickname,
        paper: d.home ? putMeetingCard : null,
        person: (tag) => run(() => act('person', { tag })),
      })
      return
    case 'portrait':
      if (!document.querySelector('dialog.portrait[open]'))
        startPortrait(
          () => (d.version?.demo ? null : d.session),
          (s) => {
            if (d.session === s) {
              d.session = null
              render()
            }
          }
        )
      return
    case 'tickets':
      modal('回声折票 · 无料交换', Tickets.studio(d.session?.state, d.paper.page), true)
      return Tickets.mount($('.t-studio', dialog), d.session)
    case 't-back':
    case 't-paper':
    case 't-hold':
    case 't-offer':
    case 't-policy':
    case 't-order':
    case 't-close':
    case 't-cancel':
      return Tickets.paint($('.t-studio', dialog), action, ds.key)
    case 't-print': {
      const file = await Tickets.ticketPDF(Tickets.entry($('.t-studio', dialog)))
      return downloadFile('YAAR-T6-tickets.pdf', file, 'application/pdf')
    }
    case 't-apply': {
      const el = $('.t-studio', dialog)
      if (!el || $('[data-confirm-paper]', el).hidden) return
      const draft = Tickets.paperDraft(Tickets.entry(el))
      card().image?.close()
      d.paper.cards[d.paper.page] = draft
      return go('paper')
    }
    case 't-clear': {
      const el = $('.t-studio', dialog)
      if (!el || $('[data-confirm-topic]', el).hidden) return
      const entry = Tickets.entry(el)
      $('[data-confirm-topic]', el).hidden = true
      try {
        await Tickets.stopTrading(entry.link, () => d.session, entry.unit)
        d.lab?.persist()
        render()
        $('[data-topic-result]', el).textContent =
          '已核对收起交换话题，断开连接后生效。其他话题和相遇模式保留。'
      } catch (err) {
        $('[data-topic-result]', el).textContent = '未能核对。重连原挂件，在设备设置中检查话题。'
        throw err
      }
      return
    }
    case 'tide-demo':
      tidePanel = await Tide.studio(ds.model)
      modal(
        '落潮 · 十灯回光对照',
        (ds.sunBack && sunPanel ? button('sun-back', '返回逐光预览', null, 'small wide') : '') +
          tidePanel.html
      )
      return tidePanel.paint(dialog)
    case 'sun-back':
      if (!sunPanel) return hide()
      tidePanel = null
      modal('逐光 · 从展台到暗厅', sunPanel.html)
      return sunPanel.paint(dialog)
    case 'tide-zoom':
      return tidePanel.zoom(dialog)
    case 'tide-stop':
      return tidePanel.jump(dialog, +ds.n)
    case 'daylight':
    case 'sun-demo': {
      const active = action === 'daylight' ? await session().info() : null
      if (active && !active.daylight) throw Error('请连接已绑定的 E1 挂件')
      sunPanel = await Daylight.studio(active, d.version?.demo)
      modal('逐光 · 从展台到暗厅', sunPanel.html)
      return sunPanel.paint(dialog)
    }
    case 'sun-mode':
      return sunPanel.update(dialog, +ds.n)
    case 'sun-step':
      return sunPanel.seek(dialog, +ds.point)
    case 'sun-read': {
      const link = session()
      if (link.model !== sunPanel.model) throw Error('请重新打开逐光设置')
      if (d.version?.demo) d.lab.b.advance(1350)
      const report = await link.daylight()
      link.state.daylight = report
      sunPanel.refresh(dialog, report)
      return render()
    }
    case 'sun-apply': {
      const link = session()
      if (link.model !== sunPanel.model) throw Error('请重新打开逐光设置')
      const mode = sunPanel.selected
      const state = await link.daylight(mode)
      d.lab?.persist()
      sunPanel.refresh(dialog, state.daylight)
      render()
      return toast('已保存' + Daylight.names[mode] + '。断开后按原有灯效运行。')
    }
    case 'collection': {
      const link = session(),
        s = await link.info()
      if (link !== d.session) return
      if (!s.journal) throw Error('请连接 1.11.0 或更新版本的已绑定挂件')
      modal('展会收录', Collection.editor(s), true)
      Collection.updateEditor(dialog, s)
      return render()
    }
    case 'collection-review': {
      const link = session(),
        s = link.state
      const rule = Number($('[name="reserve-rule"]:checked', dialog).value),
        radar = ds.radar === '1'
      if (!s.journal || !Number.isInteger(rule) || rule < 0 || rule > 3) throw Error('请重新读取收录设置')
      return confirmAction(
        '保存前核对',
        Collection.review(s, rule, radar),
        async () => {
          if (link !== d.session || link.state !== s) throw Error('挂件状态已变，请重新读取设置')
          const saved = await link.collection(rule, radar)
          if (link !== d.session) return
          d.lab?.persist()
          return done(
            '已核对' +
              Collection.ruleLabel(saved) +
              '，断开后生效' +
              (saved.next?.soloLock ? '。重新连接请长按右键两秒' : '')
          )
        },
        '保存到挂件'
      )
    }
    case 'crowd': {
      const link = d.session
      const c = await Collection.Crowd.create(link?.state?.model || V.current(d)?.model || 'AK50')
      if (d.session !== link) return
      modal('散场前的最后一格', Collection.classroom(link?.state), true)
      return Collection.mount($('.reserve-demo', dialog), c)
    }
    case 'crowd-cancel':
    case 'crowd-reset':
    case 'crowd-step':
      return Collection.move($('.reserve-demo', dialog), action, Number(ds.step))
    case 'solo': {
      const link = d.session
      const s = d.session?.state?.next ? await session().info() : null
      const items = await Solo.lessons(s?.model || V.current(d)?.model || 'AK50')
      if (d.session !== link) return
      modal('独行 · 下一声', Solo.lessonBody(s))
      return Solo.startLesson($('.solo-practice', dialog), items)
    }
    case 'solo-pick':
    case 'solo-feel':
    case 'solo-quiz':
    case 'solo-answer':
      return Solo.lessonAction($('.solo-practice', dialog), action, Number(ds.index))
    case 'solo-refresh': {
      const link = session()
      const s = await link.info()
      if (link !== d.session) return
      const el = $('[data-solo-real]', dialog)
      if (el) {
        el.innerHTML = Solo.soloSummary(s)
        $('[data-action="solo-refresh"]', el)?.focus({ preventScroll: true })
      }
      return render()
    }
    case 'connect':
      return connect()
    case 'disconnect':
      drop()
      return done('已断开，设备按预设模式运行')
    case 'switch-unit':
      return modal('切换挂件', C.chooseUnit(d))
    case 'unit':
      if (d.unit !== ds.unit) A.forgetAgenda(d)
      if (d.session) drop()
      d.unit = ds.unit
      hide()
      if (d.version?.demo) return connect()
      return render()
    case 'edit-unit': {
      const b = ds.unit ? d.home.devices.find((b) => b.unit === ds.unit) : V.current(d)
      if (!d.home || !b?.unit) throw new Error('请先关联设备')
      return modal('编辑通行证', C.boardForm(d, b))
    }
    case 'bind':
      return bindForm()
    case 'release':
      return release(ds.unit)
    case 'agenda':
      await session().info()
      render()
      return openAgenda()
    case 'agenda-abandon':
      d.agendaDraft = null
      await session().info()
      return openAgenda()
    case 'agenda-edit':
      return openAgenda(true)
    case 'agenda-add':
    case 'agenda-remove':
    case 'agenda-sort':
    case 'agenda-sample':
    case 'agenda-future':
      return A.adjust($('.ag-form', dialog), action, Number(ds.row), session().state)
    case 'agenda-clear': {
      const s = session()
      return confirmAction(
        '清除离线行程',
        '删除挂件上的时间、提醒进度和本标签页的行程草稿。已写入的电子纸、下载文件和打印件须另外处理。',
        async () => {
          if (s !== session()) throw Error('目标设备已改变')
          await s.setAgenda([])
          A.forgetAgenda(d)
          d.lab?.persist()
          return done('已确认行程为空')
        },
        '清除行程',
        true
      )
    }
    case 'agenda-paper':
      return putAgenda()
    case 'agenda-print': {
      const edition = printEdition(session().model)
      const plan = { rows: A.namedRows(d), show: $('[name="agPublic"]', dialog).checked }
      const blob = await printSheet('', edition, plan)
      return downloadFile('YAAR-' + edition + '-agenda.pdf', blob, 'application/pdf')
    }
    case 'agenda-try': {
      if (!d.version?.demo || !d.lab || !d.lab.b.state().connected) throw Error('只能演练模拟挂件')
      drop()
      d.lab.setup('agenda')
      d.lab.paused = true
      await go('lab')
      return
    }
    case 'configure':
      return modal(
        '设备设置',
        C.configForm(session().state.cfg, !!session().state.next, session().state.journal)
      )
    case 'diagnose':
      return modal('设备诊断', C.diagnose(d))
    case 'refresh-device':
      await session(false).info()
      render()
      return modal('设备诊断', C.diagnose(d))
    case 'lamp-check': {
      const s = session(false)
      if (d.version?.demo) d.lab.advance(3200)
      await s.call(OP.LAMP_CHECK)
      if (d.version?.demo) d.lab.advance(1700)
      else await new Promise((resolve) => setTimeout(resolve, 1800))
      const checked = await s.info()
      render()
      modal('设备诊断', C.diagnose(d))
      return toast(checked.lampHeld ? '仍有异常，灯环保持暂停' : '反馈检查通过，仍需确认灯色')
    }
    case 'test':
      await session(false).call(OP.TEST, bytes(+ds.index))
      return toast('测试指令已收到，请观察挂件')
    case 'locate':
      if (!d.session) return connect()
      return control(OP.LOCATE, undefined, '已发送寻物指令，观察挂件的琥珀色灯光')
    case 'timer':
      if (!d.session) return connect()
      return modal('挂件倒计时', C.timer(await session().info()))
    case 'energy': {
      const s = await session().info()
      render()
      return modal('留电到散场', planView(s.health))
    }
    case 'cancel-goal': {
      const s = await session().goal()
      return done(s.health?.pending ? '计划已取消，时钟内存未确认，请稍后再检查' : '已取消保电，恢复原设置')
    }
    case 'stop-timer':
      return control(OP.TIMER, bytes(0), '已停止计时')
    case 'update':
      return update()
    case 'sync':
      return prepareSync()
    case 'archives':
      return showArchives()
    case 'local-save':
      return renderFile('yaar-private-' + d.local[ds.index].at + '.json', d.local[ds.index])
    case 'local-delete': {
      const r = d.local[ds.index]
      return confirmAction(
        '删除暂存',
        '只删除本浏览器的这份加密副本。请先确认其他地方有备份。',
        async () => {
          await removeLocal(r.id)
          await refreshLocal()
          render()
          await showArchives()
        },
        '删除',
        true
      )
    }
    case 'local-upload':
      return importArchive(d.local[ds.index])
    case 'export-batch':
      return confirmAction(
        '导出未加密原件',
        '备份包含临时标识和原始时间，请只在私人设备上保存。',
        () => exportBatch(d.batches[ds.index]),
        '下载'
      )
    case 'filter':
      d.history = await api('history', { scope: ds.key })
      d.scope = ds.key
      return render()
    case 'more-events': {
      const h = d.history || d.home.timeline
      const batch = await api('history', { scope: d.scope, before: h.before })
      d.history = { items: [...h.items, ...batch.items], before: batch.before }
      return render()
    }
    case 'event': {
      const items = [d.review, d.history, d.home?.timeline].find((h) => h?.items.some((x) => x.id === +ds.id))
      const item = items?.items.find((x) => x.id === +ds.id)
      if (!item) throw new Error('此记录已经更新，请刷新手记')
      return modal('记录详情', V.eventInfo(item))
    }
    case 'review':
      return showReview(localDate(d.home.timeline.items.find((t) => t.stamp)?.stamp || undefined))
    case 'ticket-save':
      return imageFile($('#ticket'), 'yaar-echo.png')
    case 'ticket-paper':
      return putTicket()
    case 'person':
      return modal('同好名片', V.contactCard(d, await api('card', { tag: ds.tag })))
    case 'group':
      d.group = ds.key
      return render()
    case 'contact':
      return contact(ds)
    case 'unblock':
      return confirmAction('取消屏蔽', '取消后将允许重新遇见对方，之前的好友关系不会自动恢复。', () =>
        contact({ ...ds, op: 'unblock' })
      )
    case 'notices':
      return modal('未读消息', V.notices(d.home))
    case 'mark-seen':
      await api('mark', { through: Math.max(...d.home.notifications.map((n) => n.id)) })
      return done('全部已读', true)
    case 'awards':
      return modal('我的成就', V.awards(d.home), true)
    case 'anchors':
      return modal('活动灯塔', V.anchors(d.home))
    case 'privacy':
      await go('profile')
      return $('#privacy').scrollIntoView({ block: 'center' })
    case 'accounts':
      return modal('管理账户', V.accounts(d.home))
    case 'account':
      return modal(labels[ds.op], V.accountForm(ds.op, ds.name))

    case 'liners': {
      modal(
        '垫纸与操作贴',
        `<div class="stack liner-studio">
       <label class="field"><span>灯光位置</span><select name="linerEdition">
        <option value="C2">正面透光 · C2（FA1 / FA2）</option>
        <option value="D2">侧边导光 · D2（FD2）</option>
        <option value="E1">逐光薄垫纸 · E1</option>
       </select></label>
       <div class="liner-previews">
        <canvas id="liner-AK50" aria-label="明日方舟垫纸，标称 50 × 100 毫米"></canvas>
        <canvas id="liner-EF47" aria-label="终末地垫纸，标称 47 × 120 毫米"></canvas>
        <div class="liner-pair">
         <canvas id="guide-day" aria-label="日常操作贴，双纹键对应连接、计时和雷达"></canvas>
         <canvas id="guide-team" aria-label="组队操作贴，单纹键对应集合、已就位和退出"></canvas>
        </div>
       </div>
       ${field('垫纸下方的称呼（可选）', 'linerTitle', '', 8, 'text', 'autocomplete="off" placeholder="最多 8 个字，留空使用原图"')}
       <p><b id="liner-note" aria-live="polite"></b> 一页含两款垫纸和日常、组队操作贴。只在本机排版。</p>
       ${hint('A4 实际大小打印，先量两条校准线。操作贴放在电子纸下方。', 'file')}
       <div class="actions">${button('liner-pdf', '下载 A4 裁切图', 'download', 'orange')}
       ${button('liner-blank', '下载手写行程版', 'clock')}</div>
      </div>`,
        true
      )
      $('[name="linerEdition"]', dialog).value = printEdition(V.current(d).model)
      return drawFronts('')
    }
    case 'liner-blank': {
      const edition = $('[name="linerEdition"]', dialog).value
      const blob = await printSheet('', edition, { rows: [], show: false })
      return downloadFile('YAAR-' + edition + '-agenda-blank.pdf', blob, 'application/pdf')
    }
    case 'liner-pdf': {
      const caption = $('input[name="linerTitle"]', dialog).value
      const edition = $('[name="linerEdition"]', dialog).value
      const file = await printSheet(caption, edition)
      return downloadFile(
        edition === 'E1'
          ? 'YAAR-E1-inserts.pdf'
          : edition === 'D2'
            ? 'YAAR-FD2-inserts.pdf'
            : 'YAAR-C2-inserts.pdf',
        file,
        'application/pdf'
      )
    }
    case 'paper-turn':
      card().turn = ((card().turn || 0) + 1) % 4
      render()
      return $('[data-action="paper-turn"]').focus({ preventScroll: true })
    case 'paper-skip': {
      const s = session()
      if (!d.version?.demo || !d.lab || !s.state.display?.remaining) throw new Error('只支持模拟挂件')
      d.lab.advance(s.state.display.remaining + 100)
      await s.info()
      d.lab.persist()
      return done('已推进模拟时钟，最新回执见下方')
    }
    case 'paper-zoom': {
      modal('纸卡预览', '<canvas width="200" height="200" id="paper-large"></canvas>')
      return drawCard($('#paper-large'), card(), d.paper.page)
    }
    case 'paper-guide':
      return modal('电子纸使用说明', paperGuide())
    case 'paper-type': {
      const c = card()
      if (ds.key === 'trade' && c.heading === '散场集合')
        Object.assign(c, {
          heading: '欢迎交换',
          main: '风景小卡',
          lines: '我在找 · 印章\n一张换一张\n欢迎来打招呼',
        })
      c.type = ds.key
      return render()
    }
    case 'paper-page':
      d.paper.page = +ds.key
      return render()
    case 'png':
      return imageFile($('#paper-canvas'), archiveName('png'))
    case 'bin':
      return downloadFile(archiveName('bin'), painter(), 'application/octet-stream')
    case 'write-paper':
      return writePaper()
    case 'white-paper':
      return writePaper(true)
    case 'show-paper':
      return control(OP.SHOW, bytes(d.paper.page), '已提交显示请求。可刷新状态查看是否完成。')
    case 'panel': {
      const v = session().state.panel
      if (v) return control(OP.PANEL, bytes(0), '已停用电子纸，屏幕会保留最后的画面')
      return confirmAction(
        '启用电子纸',
        '确认已安装 J3 扩展板。仅支持指定 1.54 英寸黑白 V2 屏。',
        () => control(OP.PANEL, bytes(1), '已启用电子纸'),
        '已安装，启用'
      )
    }
    case 'paper-check':
      await session().info()
      return done('已读取最新状态')
    case 'read-paper':
      return confirmAction(
        '读取纸卡',
        '用设备上的内容替换当前编辑页草稿。',
        async () => {
          Object.assign(card(), {
            raw: await session().getCard(d.paper.page),
            meeting: null,
            agendaUnit: null,
            type: 'raw',
            inverse: false,
            turn: 0,
          })
          return done('已读取设备存档')
        },
        '回读'
      )
    case 'erase-paper':
      return confirmAction(
        '删除挂件存档',
        session().state.page === d.paper.page && [1, 5].includes(session().state.screen)
          ? '该页有待刷指令。删除会取消这次刷新，实体屏幕可能保留旧画面。若准备转交设备，请返回等待刷新并目视核对。'
          : '这会删除所选页的闪存数据，已显示的画面仍会留在电子纸上。',
        () => control(OP.ERASE, bytes(d.paper.page), '已删除挂件存档'),
        '删除',
        true
      )
    default:
      throw new Error('此操作不可用，请刷新页面')
  }
}

async function submitForm(form, trigger) {
  const data = new FormData(form),
    values = Object.fromEntries(data.entries())
  const action = form.dataset.form
  switch (action) {
    case 'login':
    case 'register': {
      await api(action, values)
      reset()
      await refresh()
      return done()
    }
    case 'connect':
      return connectReal(data)
    case 'board':
      return bindOrEdit(form, data)
    case 'release':
      return releaseNow(form, data)
    case 'sync':
      return sync(data, trigger?.value === 'upload')
    case 'unlock': {
      const code = ownerCode(data.get('owner'))
      try {
        return await finishSync(importRow, code.key)
      } finally {
        code.key.fill(0)
      }
    }
    case 'agenda':
      return submitAgenda(form)
    case 'goal': {
      const s = session()
      const { target, reserve } = readPlan(data, (await s.info()).epoch)
      const status = await s.goal(target, reserve)
      const h = status.health
      if (!h || h.target !== target || h.reserve !== reserve) throw new Error('未能确认计划，请重读设备')
      return done(h.stored ? '已保存计划，散场时自动恢复' : '本次计划已生效，重启后需重新检查')
    }
    case 'config': {
      const s = session(),
        cfg = C.decodeSettings(data)
      const saved = await s.configure(cfg)
      if (cfg.mode === 4 && Number(values.call)) await s.call(OP.CALL, bytes(+values.call))
      d.lab?.persist()
      return done(
        saved.next?.soloLock ? '已核对，断开后生效。重新连接请长按右键两秒' : '设置已保存，断开后生效'
      )
    }
    case 'timer':
      return control(OP.TIMER, bytes(+values.minutes), '计时已开始，断开后仍然运行')
    case 'profile': {
      values.color = +values.color
      for (const k of ['touch', 'nearby', 'share_game', 'matchable']) values[k] = data.has(k)
      await api('profile', values)
      d.review = d.matches = null
      return done('个人档案已更新', true)
    }
    case 'account':
      await api('account.' + form.dataset.op, values)
      if (form.dataset.op === 'erase') {
        reset()
        return done('已注销档案')
      }
      return done('账户已更新', true)
    case 'find':
      d.criteria = values.filter
      d.matches = (await api('find', values)).people
      return done('', true)
    case 'review-day':
      return showReview(values.day)
    case 'note': {
      const body = { id: +form.dataset.id, favorite: data.has('favorite'), note: values.note }
      await api('note', body)
      // Keep scroll and pagination where the user was editing.
      for (const section of [d.history, d.review, d.home.timeline]) {
        const item = section?.items.find((t) => t.id === body.id)
        if (item) Object.assign(item, body)
      }
      return done('私人备注已保存')
    }
    case 'paper':
      return
  }
}
async function getFile(input) {
  const file = input.files[0]
  input.value = ''
  if (!file) return
  if (input.id === 'owner-file') {
    let value
    if (file.size > 1024 * 1024) throw new Error('归属文件太大')
    if (file.type.startsWith('image/')) {
      if (!('BarcodeDetector' in window)) throw new Error('此浏览器不支持二维码识别，请选 owner.json')
      const image = await createImageBitmap(file)
      try {
        const rows = await new BarcodeDetector({ formats: ['qr_code'] }).detect(image)
        if (rows.length !== 1) throw new Error('请使用只包含一个二维码的清晰图片')
        value = rows[0].rawValue
      } finally {
        image.close()
      }
    } else {
      const obj = JSON.parse(await file.text())
      if (obj.schema !== 1) throw new Error('归属文件格式无效')
      value = 'YAAR1:' + obj.model + ':' + obj.owner
    }
    ownerCode(value).key.fill(0)
    $('input[name="owner"]', dialog).value = value
    return toast('归属码已在本机读取')
  }
  if (input.id === 'art-file') {
    await importArt(file, card())
    card().meeting = card().agendaUnit = null
    return render()
  }
  if (input.id === 'import-archive') {
    if (file.size > 2 * 1024 * 1024) throw new Error('备份文件过大')
    const obj = JSON.parse(await file.text())
    if (obj?.schema === 'yaar.archive.v1') return importArchive(obj)
    const batch = await portableBatch(obj)
    const b = d.home.devices.find((b) => b.unit === batch.unit)
    if (!b) throw new Error('备份中的设备未关联此档案')
    return confirmAction(
      '补传本地备份',
      b.label + ' · ' + batch.count + ' 条。只把这批记录入档，挂件原件不变。',
      async () => {
        const r = await api('upload', { batch }, 90000)
        await verifyReceipt(batch, r)
        await done('已核对并保存 ' + batch.count + ' 条', true)
      },
      '补传'
    )
  }
}
document.addEventListener('submit', (ev) => {
  ev.preventDefault()
  run(() => submitForm(ev.target, ev.submitter))
})
document.addEventListener('click', (ev) => {
  const el = ev.target.closest('[data-action]')
  if (!el) return
  const { action } = el.dataset
  if (action === 'close' || action === 'cancel') {
    if (busy) {
      if (abort) abort.abort()
      else toast('请等待当前操作完成')
      return
    }
    hide()
    return
  }
  run(() => act(action, el.dataset))
})
dialog.addEventListener('cancel', (ev) => {
  ev.preventDefault()
  if (busy) abort?.abort()
  else hide()
})
document.addEventListener('change', (ev) => {
  const el = ev.target
  if (el.hasAttribute('data-tide-field') && tidePanel) {
    if (busy) return tidePanel.controls(dialog)
    return run(() => tidePanel.update(dialog, +el.dataset.tideField, +el.value))
  }
  if (el.id === 'sun-issue') {
    if (busy) {
      el.value = String(sunPanel.issue)
      return
    }
    return run(() => sunPanel.update(dialog, undefined, +el.value))
  }
  if (el.name === 'agPublic') return A.paint(d)
  if (el.name === 'linerEdition') return drawFronts($('[name="linerTitle"]', dialog).value)
  if (el.matches('input[type="file"]')) run(() => getFile(el))
})
document.addEventListener('input', (ev) => {
  const el = ev.target
  if (el.name === 'tide-time' && tidePanel) return tidePanel.seek(dialog, +el.value)
  if (el.name === 'sun-time') return sunPanel.seek(dialog, +el.value)
  if (el.closest('.reserve-demo')) return Collection.move(el.closest('.reserve-demo'), 'crowd-reset')
  if (el.name === 'reserve-rule') {
    if (!d.session?.state?.journal) {
      hide()
      return toast('连接已断开，请重连后检查规则', true)
    }
    return Collection.updateEditor(dialog, d.session.state)
  }
  if (el.closest('.ag-form')) return A.live(el.form, session().state)
  if (el.closest('.t-studio')) return Tickets.paint(el.closest('.t-studio'))
  if (el.name === 'linerTitle') return drawFronts(el.value)
  if (el.id === 'friend-search') {
    const term = el.value.toLowerCase().trim()
    all('#friend-list .person-row').forEach((row) => {
      row.hidden = !row.textContent.toLowerCase().includes(term)
    })
  }
  if (el.name === 'nearby') {
    const touch = $('input[name="touch"]')
    if (!el.checked) touch.checked = false
    touch.disabled = !el.checked
  }
  if (['mode', 'opt1', 'opt2'].includes(el.name) && $('[data-solo-warning]', dialog)) {
    $('[data-solo-warning]', dialog).hidden =
      $('[name="opt1"]', dialog).checked || !$('[name="opt2"]', dialog).checked
  }
  if (el.name === 'mode') {
    $('#mode-note').textContent =
      Collection.ruleNote(d.session?.state?.journal?.rule, +el.value) || MODES_NOTE[+el.value]
    all('[data-social]', dialog).forEach((g) => {
      g.hidden = el.value === '6'
    })
    all('[data-only]').forEach((g) => {
      g.hidden = g.dataset.only !== el.value
    })
  }
  if (el.name === 'brightness') el.nextElementSibling.textContent = el.value
  if (el.closest('[data-form="paper"]') && el.name) {
    card()[el.name] = el.type === 'checkbox' ? el.checked : el.value
    if (el.name === 'twoWay') {
      render()
      return $('input[name="twoWay"]').focus({ preventScroll: true })
    }
    painter()
  }
  if (el.matches('[data-edge]')) {
    const i = +el.dataset.edge
    d.lab.setLink(i, +el.value)
    d.lab.rhythm?.manual()
    el.nextElementSibling.textContent = +el.value < -100 ? '断开' : el.value
  }
  if (el.id === 'sim-volts') {
    if (d.lab.b.state().connected) {
      el.value = d.lab.b.state().mv
      toast('先断开虚拟连接，再更改模拟电压。')
      return
    }
    el.nextElementSibling.textContent = el.value + ' mV'
    for (let i = 0; i < 3; i++) d.lab.b.power(0, +el.value, d.lab.usb, d.lab.thermal)
    d.lab.advance(0)
    paintLab(d.lab)
  }
})
window.addEventListener('pagehide', () => {
  d.lab?.persist()
  drop()
})
window.addEventListener('pageshow', (ev) => {
  if (ev.persisted) run(initialize)
})
window.addEventListener('offline', () => {
  d.offline = true
  toast('网络中断，暂存不会清除设备记录')
})
window.addEventListener('online', () => {
  toast('网络已恢复，正在检查站点')
  if (d.home && !busy) run(() => done('', true))
})
if ('serviceWorker' in navigator && isSecureContext) {
  navigator.serviceWorker
    .register('/sw.js', { updateViaCache: 'none' })
    .catch(() => toast('离线资源暂时无法保存', true))
}
run(initialize)
