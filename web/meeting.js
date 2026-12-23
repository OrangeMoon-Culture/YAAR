import { e, icon, $ } from './ui.js'
import { api } from './archive.js'
import { peerCode, readCode, stamp, grouped, drawCode } from './passcode.js'
import { scanPass } from './scan-pass.js'
import { tray, trayLimit } from './shelf.js'

const consent =
  '双方都递出后，彼此可查看昵称、展示身份、简介和头像颜色，并可另发好友申请。与线下互认开关独立，不会自动加好友。'
const disclosure =
  '此浏览器的使用者都能看到本轮公开码和待递码。退出档案后仍保留，过期后下次打开时清理。请只在私人设备上启用。'
const footnote =
  '双方须使用同一站点，在较早的码到期前分别确认递出。过期或撤回不影响已有好友、申请或其他相遇记录。'
const btn = (key, name, pic = '', style = '', properties = '') =>
  `<button type="button" data-meet="${key}" class="btn ${style}" ${properties}>${pic ? icon(pic, 17) : ''}${e(name)}</button>`
const codeText = (t) => `<code>${e(grouped(t))}</code>`
const times = (seconds) => `<time>${e(stamp(seconds))}</time>`
const tail = (t) => `<strong class="meet-tail">${e(t)}</strong>`

export function startMeeting({ actor, label, paper, person }) {
  const dlg = document.createElement('dialog')
  dlg.className = 'meeting'
  dlg.setAttribute('aria-labelledby', 'meet-title')
  dlg.innerHTML = `<div class="dialog-head"><div><small>YAAR &nbsp; / &nbsp; VISUAL PASS</small><h2 id="meet-title">见面码</h2></div>
 <button type="button" data-meet="close" class="mini" aria-label="关闭见面码">${icon('close')}</button></div>
 <div class="dialog-body"><div data-meet-state></div><div data-message role="status" hidden></div><div data-meet-page>正在检查见面码…</div></div>`
  document.body.append(dlg)
  dlg.showModal()
  const q = (selector) => $(selector, dlg)
  const page = q('[data-meet-page]')
  let remote = null,
    offline = false,
    local = null,
    storageError = '',
    sourceTime = 0,
    delta = 0,
    active = 'mine',
    found = null,
    confirm = null,
    busy = false,
    stopped = false,
    stopScan,
    check
  const now = () => Math.floor(Date.now() / 1000) + delta
  const card = () => (remote ? remote.card : local)
  const live = () => card() && card().expires > now()
  const same = () => local && card()?.code === local.code
  const canSend = () => remote?.card && !offline && live()
  function info(msg = '', problem = false) {
    const box = q('[data-message]')
    box.textContent = msg
    box.hidden = !msg
    box.classList.toggle('warning', problem)
  }
  function close() {
    if (stopped) return
    stopped = true
    stopScan?.()
    clearInterval(check)
    window.removeEventListener('pagehide', close)
    dlg.close()
    dlg.remove()
  }
  window.addEventListener('pagehide', close)
  dlg.oncancel = (ev) => {
    ev.preventDefault()
    close()
  }
  dlg.onclose = close
  function ended() {
    return stopped || !dlg.open
  }
  function tabs() {
    const count = (same() ? local.peers.length : 0) + (remote?.offers.length || 0)
    return `<div class="meet-status"><span>${icon(offline || !actor ? 'offline' : 'check', 15)} ${!actor ? '本机离线夹' : offline ? '暂时离线' : e(label)}</span>
       ${btn('refresh', '刷新', 'sync', 'text')}</div>
   <div class="meet-nav" role="group" aria-label="见面码页面">${[
     ['mine', '我的码'],
     ['scan', '扫同伴'],
     ['sent', '递卡夹' + (count ? ' ' + count : '')],
   ]
     .map(([k, v]) => btn(k, v, '', '', `aria-pressed="${active === k}"`))
     .join('')}</div>`
  }
  function message(title, text, actions) {
    return `<div class="meet-box"><h3 tabindex="-1">${e(title)}</h3><p>${e(text)}</p><div class="meet-buttons">${actions}</div></div>`
  }
  function cacheControls() {
    if (storageError)
      return message('暂存不可用', storageError, btn('erase', '尝试清除本机暂存', '', 'text danger'))
    if (local)
      return `<div class="meet-store"><p>${same() ? '本机已留存本轮码 · 待递 ' + local.peers.length + ' 张。退出档案后仍可见。' : '本浏览器留有另一轮的暂存。确认所属档案后再清除。'}</p>
     ${btn('clear', '清除本机暂存', '', 'text danger')}</div>`
    if (canSend())
      return `<div class="meet-store"><p>出发前可以留一份到私人设备。断网时可展示和暂存，联网后由你逐张递出。</p>${btn('enable', '启用离线暂存', 'save', '')}</div>`
    return ''
  }
  function start() {
    const issue = remote && !offline
    const title = issue ? '互相扫一下，散场后也能认识' : '先在联网时领一个码'
    const body = issue
      ? '领一个 48 小时的临时码。它只是一张空白回执，单方扫码看不到对方资料。可以用手机展示，也可以写到黑白电子纸。'
      : actor
        ? '当前没有可用的本机码。请重新连接站点，再开通这一轮。'
        : '登录档案后在「见面码」领码，提前启用离线暂存。回来后可以在这里展示、扫码和整理待递卡。'
    return `<div class="meet-intro"><div aria-hidden="true">${icon('swap', 40)}</div><h3>${title}</h3><p>${body}</p></div>
    ${issue ? btn('issue', '领取 48 小时见面码', 'check', 'orange wide') : btn('close', '返回', 'arrow', 'wide')}
    <p class="meet-explain">${consent}</p>${cacheControls()}`
  }
  function myCode() {
    const c = card()
    return `<div class="meet-badge">
     <div><span>核对尾号</span>${tail(c.code.slice(-5))}</div>
     <canvas data-code role="img" aria-label="本轮见面码，下方有可抄写的完整字符"></canvas>
     <div><span>有效至 · 北京时间</span>${times(c.expires)}</div>
    </div>
    <details class="meet-details"><summary>看完整字符 · 7 组</summary>${codeText(c.code)}</details>
    <div class="meet-buttons">${btn('scan', '扫同伴', 'camera', 'orange')}${canSend() && paper ? btn('paper', '放入纸卡', 'paper') : ''}</div>
    <p class="meet-explain">请同伴也扫你的码，各自核对五位尾号再递出。单方扫码看不到档案。码可被拍照转发，请只向对方展示。</p>
    ${cacheControls()}${canSend() ? btn('revoke', '作废本轮见面码', '', 'text danger wide') : ''}`
  }
  function scan() {
    return `<div class="meet-scan">
    <div class="meet-frame" hidden>
       <video muted playsinline aria-label="见面码取景"></video><div aria-hidden="true"></div>
       <span data-camera role="status">正在打开取景…</span>
       ${btn('cancel-scan', '停止取景', 'close', '')}
    </div>
    <div class="meet-start">
       <h3>对准同伴的手机或电子纸</h3>
       <p>保持正面，尽量靠近，让白边完整入镜。只取中央正方形，60 秒自动关闭。</p>
       ${btn('camera', '开始扫码', 'camera', 'orange wide')}
       ${btn('photo', '选择一张码图', 'paper', 'wide')}
       <input data-meet-file type="file" accept="image/png,image/jpeg,image/webp" aria-label="选择见面码图片" hidden>
       <small>画面仅在本机识别，不保存、不上传。扫到后还需自己确认。</small>
       <div class="meet-manual"><label for="meet-manual">或输入 7 组见面码</label>
       <input id="meet-manual" type="text" autocomplete="off" autocorrect="off" spellcheck="false" maxlength="80" placeholder="YR1…">
       ${btn('verify', '核对见面码', 'check', 'wide')}</div>
    </div></div>`
  }
  function review() {
    const pending = same() && local.peers.includes(found.code)
    const canHold = same() && !pending
    return `<div class="meet-review"><h3 tabindex="-1">请和对方面对面核对</h3>
     <div class="meet-pair"><div>TA 的尾号${tail(found.tail)}</div><div>你的尾号${tail(card().code.slice(-5))}</div></div>
     <p>请在 ${times(Math.min(found.minute, card().expires))} 前互递，时间以站点为准。</p>
     ${codeText(found.code)}
     <p>${consent}</p>
     ${canSend() ? btn('offer', '已核对，递给 ' + found.tail, 'check', 'orange wide') : ''}
     ${canHold ? btn('hold', '已核对，暂存到本机', 'save', canSend() ? 'wide' : 'orange wide') : ''}
     ${pending ? '<small>此码已在本机待递。联网登录原档案后才能递出。</small>' : ''}
     ${!pending && !canHold && !canSend() ? '<p>当前未启用本轮暂存，请联网后重试。</p>' : ''}
     ${btn('back', '返回', '', 'text wide')}</div>`
  }

  function outbox() {
    const sent = remote && !offline ? remote.offers : []
    const waiting = same() ? local.peers : []
    const pending = waiting
      .map(
        (
          p,
          i
        ) => `<li><div><b>待递 · ${e(p.slice(-5))}</b><small>${times(readCode(p).minute)} 前</small></div>
     <div>${btn('pick', '核对', '', 'small', `data-i="${i}"`)}${btn('drop', '移除', '', 'small text danger', `data-i="${i}"`)}</div></li>`
      )
      .join('')
    const done = sent
      .map(
        ({ tail, stamp, peer }, i) => `<li><div><b>${e(peer ? peer.nickname : '已递出')} · ${e(tail)}</b>
       <small>${peer ? '已互递' : '未互递'} · ${times(stamp)}</small></div>
      <div>${peer ? btn('person', '名片', '', 'small', `data-i="${i}"`) : ''}
       ${btn('withdraw', '撤回', '', 'text small danger', `data-i="${i}"`)}</div></li>`
      )
      .join('')
    return `<div class="meet-outbox"><h3>本机待递 · ${waiting.length}</h3>
      <p>${waiting.length ? '只有你能决定递给谁。请联网登录原档案，逐张核对后递出。' : '扫码后可先暂存，下次联系上站点再递。'}</p>
      <ul>${pending}</ul>
      ${
        remote && !offline
          ? `<h3>已递出 · ${sent.length}</h3>
       <p>点刷新查看结果。未互递的码不显示对方身份、是否仍有效或未互递原因。</p>
       <ul>${done}</ul>`
          : '<p>请联网登录查看已递出和互递结果。</p>'
      }
      ${btn('scan', '再扫一张', 'camera', 'wide')}
      <small>${footnote}</small></div>`
  }
  function show(msg = '', err = false) {
    if (ended()) return
    stopScan?.()
    stopScan = null
    const valid = live()
    q('[data-meet-state]').innerHTML = valid ? tabs() : ''
    let content
    if (confirm)
      content = message(
        confirm.title,
        confirm.text,
        btn('back', '取消') + btn('yes', confirm.cta, '', confirm.danger ? 'alarm' : 'orange')
      )
    else if (!valid)
      content = card()
        ? message(
            '见面码已到期',
            '请联网刷新。到期不会擦掉电子纸上的旧图。',
            btn('refresh', '刷新', 'sync')
          ) + cacheControls()
        : start()
    else content = found ? review() : active === 'mine' ? myCode() : active === 'sent' ? outbox() : scan()
    page.innerHTML = content
    if (q('[data-code]')) drawCode(q('[data-code]'), card().code)
    info(msg, err)
    dlg.scrollTop = 0
    ;(q('h3[tabindex]') || q('[aria-pressed="true"]') || q('[data-meet="close"]')).focus({
      preventScroll: true,
    })
  }
  function inspect(code) {
    try {
      found = peerCode(code, card().code, now())
      show()
    } catch (error) {
      found = null
      show(error.message, true)
    }
  }
  function startScan(file) {
    stopScan?.()
    q('.meet-start').hidden = true
    q('.meet-frame').hidden = false
    const video = q('video')
    video.muted = true
    video.hidden = !!file
    q('[data-camera]').textContent = file ? '正在本机识别…' : '正在打开取景…'
    q('[data-meet="cancel-scan"]').focus({ preventScroll: true })
    stopScan = scanPass({
      file,
      video,
      report: (msg) => {
        q('[data-camera]').textContent = msg
      },
      fail: (msg) => show(msg, true),
      finish: inspect,
    })
  }
  async function server(action, extra = {}) {
    if (!actor) throw Error('请先登录档案')
    const args =
      action === 'status' || action === 'issue' ? {} : { own: card().code, revision: remote.card.revision }
    try {
      const result = await api(
        'exchange.' + action,
        { actor, ...args, ...extra },
        action === 'status' ? 5000 : 14000
      )
      if (ended()) return
      sourceTime = Math.floor(Date.now() / 1000)
      delta = result.now - sourceTime
      remote = result
      offline = false
    } catch (error) {
      if (error.status === 0) offline = true
      if (error.status === 401) {
        remote = null
        offline = true
        found = null
      }
      throw error
    }
  }
  async function refresh() {
    found = confirm = null
    let warning = ''
    if (actor) {
      try {
        await server('status')
      } catch (error) {
        warning = error.message
        if (!offline) remote = null
      }
    }
    try {
      local = await tray(now())
      storageError = ''
    } catch (error) {
      local = null
      storageError = error.message
    }
    if (!live()) active = 'mine'
    show(warning, !!warning)
  }
  function ask(title, text, cta, fn, danger = true) {
    confirm = { title, text, cta, fn, danger }
    show()
  }
  async function save(next) {
    local = await tray(now(), local, next)
  }
  async function submit() {
    const code = peerCode(found.code, card().code, now()).code
    if (!canSend()) throw Error('请联网并刷新后再核对')
    const old = local
    await server('offer', { peer: code })
    if (ended()) return
    found = null
    active = 'sent'
    if (same() && old?.peers.includes(code)) {
      try {
        await save({ ...old, peers: old.peers.filter((p) => p !== code) })
      } catch {
        return show('已递出。本机暂存变化，刷新后请核对并移除对应待递码。', true)
      }
    }
    show('已递出。双方互递后会出现名片。')
  }
  async function handle(key, i) {
    info()
    if (['mine', 'scan', 'sent'].includes(key)) {
      active = key
      found = confirm = null
      return show()
    }
    if (key === 'refresh') return refresh()
    if (key === 'back' || key === 'cancel-scan') {
      if (confirm) confirm = null
      else found = null
      return show()
    }
    if (key === 'yes') {
      const op = confirm.fn
      confirm = null
      return op()
    }
    if (key === 'clear' || key === 'erase')
      return ask(
        '清除本机暂存',
        '本浏览器保存的见面码和未递出的码会一起移除。不会作废线上码或擦除纸卡。',
        '清除',
        async () => {
          local = await tray(now(), local, null, key === 'erase')
          storageError = ''
          found = null
          active = 'mine'
          show('本机暂存已清除')
        }
      )
    if (key === 'issue') {
      await server('issue')
      return show()
    }
    if (!live()) return show('请刷新见面码', true)
    const c = card()
    if (key === 'enable')
      return ask(
        '启用离线暂存',
        disclosure + ' 浏览器可能清理数据，请及时递出。',
        '在此设备留存',
        async () => {
          await save({ code: c.code, expires: c.expires, peers: [] })
          show('已留在本机。出发前请试一次断网打开。')
        },
        false
      )
    if (key === 'paper') {
      close()
      return paper(c)
    }
    if (key === 'camera') return startScan()
    if (key === 'photo') return q('[data-meet-file]').click()
    if (key === 'verify') return inspect(q('#meet-manual').value)
    if (key === 'offer') return submit()
    if (key === 'hold') {
      const { code } = peerCode(found.code, c.code, now())
      if (!same() || local.peers.includes(code)) throw Error('请刷新本机暂存后核对')
      if (local.peers.length >= trayLimit) throw Error('本机暂存已满，请先整理')
      await save({ ...local, peers: [code, ...local.peers] })
      found = null
      active = 'sent'
      return show('仅在本机暂存，尚未递出。')
    }
    if (key === 'pick') return inspect(local.peers[i])
    if (key === 'drop') {
      const p = local.peers[i]
      return ask(
        '移除此张待递码',
        '尾号 ' + p.slice(-5) + ' 将从本机移除。不会撤回已经递出的码。',
        '移除',
        async () => {
          await save({ ...local, peers: local.peers.filter((v) => v !== p) })
          show('已移除待递码')
        }
      )
    }
    if (!canSend()) throw Error('请联网后刷新')
    if (key === 'person') {
      const tag = remote.offers[i].peer.tag
      close()
      return person(tag)
    }
    if (key === 'withdraw') {
      const { tail, ref } = remote.offers[i]
      return ask('撤回给 ' + tail + ' 的递卡', footnote, '撤回', async () => {
        await server('withdraw', { ref })
        show('已撤回这一张递卡。')
      })
    }
    if (key === 'revoke') {
      const remove = same()
      return ask(
        '作废本轮 ' + c.code.slice(-5),
        '本轮全部递卡及本机对应暂存都将失效。已有好友和申请保留。电子纸仍会保留旧图，请另刷白屏或新图。',
        '作废本轮',
        async () => {
          await server('revoke')
          if (remove) {
            try {
              await save(null)
            } catch {
              return show('本轮已作废。请核对并清除本机旧暂存。', true)
            }
          }
          show('本轮已作废。请另行检查纸卡。')
        }
      )
    }
  }
  async function perform(fn) {
    if (busy || ended()) return
    busy = true
    page.setAttribute('aria-busy', 'true')
    try {
      await fn()
    } catch (error) {
      show(error.message || '操作未完成，请刷新并核对', true)
    } finally {
      busy = false
      page.removeAttribute('aria-busy')
    }
  }
  dlg.onclick = (ev) => {
    const el = ev.target.closest('[data-meet]')
    if (!el) return
    if (el.dataset.meet === 'close') return close()
    perform(() => handle(el.dataset.meet, Number(el.dataset.i)))
  }
  dlg.onchange = (ev) => {
    ev.stopPropagation()
    const input = ev.target
    if (!input.matches('[data-meet-file]')) return
    const file = input.files[0]
    input.value = ''
    if (file && !busy) startScan(file)
  }
  dlg.onkeydown = (ev) => {
    if (ev.key === 'Enter' && ev.target.id === 'meet-manual') perform(() => handle('verify'))
  }
  check = setInterval(() => {
    if (
      !busy &&
      !ended() &&
      ((card() && !live()) || (found && found.minute + 60 <= now())) &&
      q('[aria-pressed="true"]')
    ) {
      confirm = found = null
      active = 'mine'
      show('见面码已过期，请刷新', true)
    }
  }, 2000)
  perform(refresh)
  return close
}
