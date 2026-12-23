import { Bench } from './device.js'
import { $, all, icon, e, downloadFile } from './ui.js'
import { harbor, assessment, discard, pick, sheet, snapshot } from './contactsheet.js'

export const burst = Object.freeze([8920, 9460, 10000])

export function estimate(start, end) {
  const ms = end - start
  if (!Number.isFinite(ms) || ms < 0 || ms > 800) throw new Error('蓝牙应答超过时间窗口')
  return start + ms / 2
}

export function available(s) {
  if (!s || s.closed) return '联动需要先连接实体挂件，切到组队模式。'
  const a = s.state
  if (!a?.bound) return '先绑定并设置小队。'
  const [major, minor] = a.version.split('.').map(Number)
  if (!(major > 1 || (major === 1 && minor >= 9))) return '联动需要 1.9.0 或更新的主挂件。'
  if (a.cfg?.mode !== 4 || !Number.isInteger(a.cfg.team) || a.cfg.team < 1 || a.cfg.team > 9999)
    return '先在设备设置中选组队、填写小队号。'
  if (a.ringColdLimited || a.lampHeld || a.low) return '挂件灯光或供电受限，请先检查设备。'
  if (a.reboot || a.job || a.screen === 1 || a.screen === 2 || s.waiting) return '挂件忙，请稍后重连。'
  return ''
}

export async function practice(source) {
  const b = await Bench.create('AK50', null, source)
  const models = ['AK50', 'EF47', 'AK50D', 'EF47D']
  for (let i = 0; i < 4; i++) {
    if (i) {
      b.peer(i, Uint8Array.of(2 + i, 33, 87, 210, 1, 10 + i), models[i])
      b.link(i - 1, i, -61)
    }
    b.configure(i, { mode: 4, team: 1204, brightness: 144, options: 26 })
  }
  const session = await b.connect(true)
  try {
    await session.groupLight(1204)
  } finally {
    session.close()
  }
  return (elapsed) => {
    b.advance(Math.max(0, Math.round(elapsed) - b.now))
    return models.map((_, i) => b.state(i))
  }
}

function key(action, name, pic, style = '', attrs = '') {
  return `<button type="button" data-ph="${action}" class="btn ${style}" ${attrs}>${pic ? icon(pic, 17) : ''}${e(name)}</button>`
}
function stopTracks(stream) {
  stream?.getTracks().forEach((track) => track.stop())
}
const pad = (n) => String(n).padStart(2, '0')
const reason = (err) =>
  ({
    NotAllowedError: '系统没有授权相机，可检查站点权限，或使用排练。',
    NotFoundError: '找不到可用镜头，可以先排练。',
    NotReadableError: '无法读取镜头，请检查是否有其他应用正在使用。',
    AbortError: '取景中断，请重新打开相机。',
    SecurityError: '浏览器限制了相机访问，请检查站点设置。',
  })[err.name] ||
  err.message ||
  '取景失败，请重试。'

export function startPortrait(current = () => null, disconnect = () => {}) {
  const dialog = document.createElement('dialog')
  dialog.className = 'portrait'
  dialog.setAttribute('aria-labelledby', 'ph-name')
  dialog.innerHTML = `<header><div><span>YAAR &nbsp; / &nbsp; CONTACT SHEET</span><h2 id="ph-name">全员入镜</h2></div>
   ${key('exit', '关闭', 'close', 'small')}</header>
  <div class="ph-grid">
   <div class="ph-media">
    <div class="ph-stage">
     <video aria-label="相机实时预览" muted playsinline hidden></video>
     <canvas width="1200" height="750" aria-label="四张虚拟通行证悬挂在暮色港口" role="img"></canvas>
    </div>
    <div class="ph-screen" hidden><b aria-hidden="true"></b><small></small></div>
    <div class="ph-line" role="status" aria-atomic="true"></div>
    <div class="ph-meter" hidden aria-hidden="true"><i></i></div>
   </div>
   <section class="ph-tools" aria-label="拍摄选项">
    <div class="ph-body"></div>
    <p class="ph-error" role="alert" hidden></p>
   </section>
  </div>`
  document.body.append(dialog)
  const q = (sel) => $(sel, dialog)
  const video = q('video'),
    preview = q('canvas'),
    panel = q('.ph-body'),
    error = q('.ph-error')
  const line = q('.ph-line'),
    overlay = q('.ph-screen'),
    meter = q('.ph-meter')
  const controller = new AbortController()
  const opts = { signal: controller.signal }
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  const shots = []
  let session, operator, live, clock, wall, pending, timeout, loop, callback, watchdog
  let epoch = 0,
    chosen = 0,
    recommended,
    phase,
    demo = false,
    ending = false,
    linked = false
  let lastTime,
    displayed,
    frameAt,
    consent,
    lastStamp,
    saving = false
  const safe = (n) => !ending && n === epoch && dialog.open && !document.hidden
  const touch = () => q('.ph-body button:not([disabled])')?.focus({ preventScroll: true })
  const alert = (s = '') => {
    error.hidden = !s
    error.textContent = s
  }
  function status(t) {
    if (line.textContent !== t) line.textContent = t
  }
  function detach() {
    const active = pending
    pending = null
    if (active) {
      try {
        active.close()
      } finally {
        if (current() === active) disconnect(active)
      }
    }
  }
  function lightsOff() {
    epoch++
    cancelAnimationFrame(loop)
    if (callback != null) video.cancelVideoFrameCallback?.(callback)
    callback = null
    clearTimeout(timeout)
    clearTimeout(watchdog)
    if (live) {
      const old = live
      live = null
      stopTracks(old)
    }
    video.pause()
    video.srcObject = null
    video.hidden = true
    overlay.hidden = meter.hidden = true
    operator = undefined
    if (pending) detach()
  }
  function erase() {
    while (shots.length) discard(shots.pop())
    chosen = 0
    recommended = undefined
  }
  function home(note = '') {
    lightsOff()
    erase()
    phase = 'idle'
    demo = linked = false
    session = null
    dialog.dataset.phase = phase
    preview.hidden = false
    preview.width = 1200
    preview.height = 750
    preview.setAttribute('aria-label', '四张虚拟通行证悬挂在暮色港口')
    harbor(preview)
    status('四机排练可离线使用 · 不需要相机')
    const support = isSecureContext && !!navigator.mediaDevices?.getUserMedia
    panel.innerHTML = `<div class="ph-kicker">08 S &nbsp; / &nbsp; 03 FRAMES</div>
    <h3>最后一个人，也来得及入镜</h3>
    <p>支好手机，给大家 8 秒站位。看向镜头，保持两秒。连拍三张后，可挑一张或带走三连票根。</p>
    ${key('demo', '先排练一次', 'play', 'wide ph-demo')}
    <div class="ph-rule"></div>
    ${
      support
        ? `<label class="ph-accept"><input type="checkbox" data-ph-consent autocomplete="off"><span>场地允许拍摄，入镜的人都同意了</span></label>
      <div class="ph-row"><label class="ph-lens">镜头<select aria-label="首选镜头"><option value="user">前置</option><option value="environment">后置</option></select></label>
      ${key('open', '打开相机', 'camera', 'orange', 'disabled')}</div>`
        : '<p>相机需要支持视频输入的浏览器和 HTTPS 或本机地址。仍可使用排练。</p>'
    }
    <p class="ph-small">只在本机取景，不录音、不识别人脸。画面不写入站点档案。关掉页面即清除。</p>`
    consent = q('[data-ph-consent]')
    if (consent) {
      consent.checked = false
      consent.onchange = () => {
        q('[data-ph="open"]').disabled = !consent.checked
      }
    }
    alert(note)
    dialog.scrollTop = 0
  }
  function halt(note = '拍摄已取消。') {
    const warn = linked ? ' 小队灯光可能仍会亮起。' : ''
    home(note + warn)
    touch()
  }
  function release() {
    if (ending) return
    ending = true
    controller.abort()
    lightsOff()
    erase()
    discard(preview)
    if (dialog.open) dialog.close()
    dialog.remove()
  }
  function leave(reset = false) {
    if (phase === 'review' && shots.length) {
      panel.innerHTML = `<h3>要清空这组三张照片吗？</h3>
        <p>还没下载的照片和票根将无法恢复。</p>
        ${key('keep', '返回选片', 'arrow', 'wide')}
        ${key(reset ? 'erase' : 'discard', reset ? '清空并重拍' : '清空并关闭', 'bin', 'wide danger')}`
      touch()
    } else release()
  }
  function cancelTools(message) {
    panel.innerHTML = `<h3>${e(message)}</h3>${key('cancel', '取消', 'close', 'wide')}`
    touch()
  }
  async function open() {
    if (phase !== 'idle' || !consent?.checked || document.hidden) return
    const facingMode = q('select').value === 'environment' ? 'environment' : 'user'
    const n = ++epoch
    phase = 'asking'
    alert()
    status('等待相机权限 · 尚未拍摄')
    cancelTools('请在浏览器中确认相机权限')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { width: { ideal: 1920 }, height: { ideal: 1080 }, facingMode: { ideal: facingMode } },
      })
      if (!safe(n)) {
        stopTracks(stream)
        return
      }
      live = stream
      const track = stream.getVideoTracks()[0]
      if (!track || track.readyState !== 'live' || stream.getAudioTracks().length)
        throw new Error('没有收到独立的视频画面')
      track.addEventListener(
        'ended',
        () => {
          if (live === stream) halt('摄像头已断开。')
        },
        { once: true }
      )
      video.muted = true
      video.srcObject = stream
      video.hidden = false
      preview.hidden = true
      watchdog = setTimeout(() => {
        if (safe(n)) halt('取景超时，请检查相机。')
      }, 8000)
      await video.play()
      if (!safe(n)) return
      clearTimeout(watchdog)
      if (!video.videoWidth || !video.videoHeight) throw new Error('视频尚未就绪')
      status('本机预览 · ' + video.videoWidth + ' × ' + video.videoHeight + ' · 不翻转')
      phase = 'ready'
      dialog.dataset.phase = phase
      demo = false
      session = current()
      const why = available(session)
      panel.innerHTML = `<div class="ph-kicker">LIVE &nbsp; / &nbsp; 只取景</div>
       <h3>支稳手机，检查画面边缘</h3>
       <p>请确认没人被挡住。准备好后再开始，切到后台会停止拍摄。</p>
       ${key('solo', '仅手机倒计时', 'camera', 'wide orange')}
       <div class="ph-rule"></div>
       ${
         why
           ? `<p>${e(why)}无需挂件也能拍摄。</p>`
           : `<p>已连接 ${e(session.state.model)} · 小队 ${session.state.cfg.team}。请确保队友在组队模式，允许使用灯光。</p>
       ${key('link', '联动小队灯光并断开蓝牙', 'light', 'wide ph-demo')}
       <p class="ph-small">只发送一次。每枚挂件自行亮灯，可能有队友收不到。取消拍摄无法撤回灯光。</p>`
       }
       ${key('cancel', '关闭相机', 'close', 'wide')}
      `
      touch()
      watchdog = setTimeout(() => {
        if (safe(n)) halt('预览已超过两分钟，相机已关闭。')
      }, 120000)
    } catch (err) {
      if (safe(n)) halt(reason(err))
    }
  }

  function ready() {
    return (
      live?.getVideoTracks().some((t) => t.readyState === 'live' && !t.muted) &&
      video.readyState >= 2 &&
      !video.paused &&
      video.videoWidth > 0 &&
      video.videoHeight > 0
    )
  }

  async function arm(kind) {
    const rehearsal = kind === 'demo'
    if (document.hidden || phase !== (rehearsal ? 'idle' : 'ready')) return
    if (!rehearsal && !ready()) return halt('镜头没有实时画面，请重新取景。')
    if (kind === 'link' && (!session || current() !== session || available(session)))
      return halt('挂件状态已变化，请重新检查。')
    const n = ++epoch
    clearTimeout(watchdog)
    demo = rehearsal
    linked = kind === 'link'
    phase = 'arming'
    dialog.dataset.phase = phase
    cancelTools(demo ? '四枚虚拟挂件正在组队' : linked ? '正在请求合照灯光' : '准备拍摄')
    status(demo ? '启动四机排练' : linked ? '等待挂件回执' : '保持页面在前台')
    alert()
    try {
      const sample = demo ? await practice() : null
      if (!safe(n)) return
      operator = sample
      clock = performance.now()
      if (linked) {
        const start = clock
        pending = session
        timeout = setTimeout(() => {
          if (safe(n)) halt('蓝牙应答过慢，本次不拍摄。')
        }, 800)
        await session.groupLight(session.state.cfg.team)
        if (!safe(n)) return
        clearTimeout(timeout)
        if (current() !== session || session.closed) throw new Error('连接中断')
        clock = estimate(start, performance.now())
        detach()
      }
      if (!safe(n)) return
      wall = Date.now() - (performance.now() - clock)
      phase = 'run'
      dialog.scrollTop = 0
      dialog.dataset.phase = phase
      panel.innerHTML = `<div class="ph-kicker">${demo ? 'WASM &nbsp; / &nbsp; 排练' : linked ? '联动 &nbsp; / &nbsp; 挂件已应答' : '相机 &nbsp; / &nbsp; 本机'}</div>
        <h3>就位，看镜头</h3>
        <p>倒数结束后，保持姿势两秒。拍完第三张会自动停止。</p>
        <div class="ph-dots" aria-hidden="true"><span>01</span><span>02</span><span>03</span></div>
        ${key('cancel', demo ? '停止排练' : '停止拍摄', 'close', 'wide')}
        <p class="ph-small">${demo ? '来自四台独立模拟机的灯位。仅使用绘制的场景。' : linked ? '回执仅来自主挂件，其他挂件可能未收到灯光信号。' : '没有发送小队信号。蓝牙状态保持不变。'}</p>`
      touch()
      meter.hidden = false
      overlay.hidden = false
      lastTime = -1
      displayed = -1
      frameAt = performance.now()
      lastStamp = -1000
      timeout = setTimeout(() => {
        if (safe(n) && phase === 'run') halt('取帧超过时限，本次画面已清除。')
      }, 10900)
      tick(n)
    } catch (err) {
      if (safe(n)) halt(linked ? '灯光请求未确认，本次不拍摄。' : reason(err))
    }
  }
  function paint(ms) {
    if (!demo || ms - lastStamp < 65) return
    lastStamp = ms
    harbor(preview, operator(ms), ms, 0, reduced)
  }
  function frame(n, time, media) {
    if (!safe(n) || phase !== 'run') return
    if (Math.abs(Date.now() - wall - (performance.now() - clock)) > 1000)
      return halt('设备时间已改变，请重新取景。')
    const ms = performance.now() - clock
    const target = burst[shots.length]
    if (ms < target || time < clock + target - 55) return
    if (ms > target + 150) return halt('画面卡顿，已停止并清除本次照片。')
    if (!demo && (!ready() || !Number.isFinite(media) || media <= lastTime)) return
    const capture = demo ? document.createElement('canvas') : snapshot(video)
    if (demo) {
      capture.width = 1200
      capture.height = 750
      harbor(capture, operator(ms), ms, shots.length + 1, reduced)
    }
    lastTime = media
    if (shots.length && (capture.width !== shots[0].width || capture.height !== shots[0].height)) {
      discard(capture)
      return halt('拍摄中镜头方向或大小改变，请重新取景。')
    }
    shots.push(capture)
    all('.ph-dots span', dialog)[shots.length - 1].classList.add('taken')
    if (shots.length === 3) {
      lightsOff()
      try {
        const scores = shots.map(assessment)
        chosen = recommended = demo ? 1 : pick(scores)
        phase = 'review'
        dialog.dataset.phase = phase
        review()
      } catch (err) {
        halt(reason(err))
      }
    }
  }
  function tick(n) {
    if (!safe(n) || phase !== 'run') return
    try {
      const now = performance.now()
      const ms = now - clock
      if (Math.abs(Date.now() - wall - ms) > 1000 || ms > burst[shots.length] + 150)
        return halt('设备休眠或页面卡顿。没有保留未完成的照片。')
      paint(ms)
      const left = Math.ceil((8000 - ms) / 1000)
      const main = left > 0 ? String(left) : '保持'
      const sub = left > 0 ? (demo ? '排练准备' : '准备入镜') : `已拍 ${shots.length} / 3`
      if (q('.ph-screen b').textContent !== main) q('.ph-screen b').textContent = main
      if (q('.ph-screen small').textContent !== sub) q('.ph-screen small').textContent = sub
      status((demo ? '排练 · ' : '') + (left > 0 ? '还有 ' + left + ' 秒' : '看镜头，' + sub))
      q('.ph-meter i').style.transform = `scaleX(${Math.min(1, ms / 10000)})`
      const target = burst[shots.length]
      if (demo) {
        if (ms >= target) frame(n, now, ms)
      } else if (!video.requestVideoFrameCallback) {
        // currentTime can keep moving on a frozen stream. Only accept a
        // genuinely new displayed frame after each scheduled instant.
        const stats = video.getVideoPlaybackQuality?.()
        const count = stats?.totalVideoFrames - stats?.droppedVideoFrames
        if (!Number.isSafeInteger(count) || count < 0) return halt('此浏览器无法检查视频帧，请更换浏览器。')
        if (count > displayed) {
          displayed = count
          frameAt = now
          if (ms >= target) frame(n, now, count)
        }
        if (now - frameAt > 1200) return halt('镜头画面停滞，已停止拍摄。')
      } else if (ms >= target) {
        if (callback == null) {
          callback = video.requestVideoFrameCallback((ts, info) => {
            callback = null
            try {
              frame(n, ts, info.mediaTime)
            } catch (err) {
              if (safe(n)) halt(reason(err))
            }
          })
        }
      }
      if (safe(n)) loop = requestAnimationFrame(() => tick(n))
    } catch (err) {
      if (safe(n)) halt(reason(err))
    }
  }
  function review() {
    status(demo ? '排练完成 · 没有打开相机' : '连拍完成 · 相机已关闭')
    panel.innerHTML = `<div class="ph-kicker">03 / 03 &nbsp; &nbsp; ${demo ? '排练' : '本机'}</div>
     <h3>挑一张，或保留三连</h3>
     <div class="ph-picks" role="group" aria-label="选择要保存的照片">
     ${shots
       .map(
         (
           _,
           i
         ) => `<button type="button" data-ph="pick" data-index="${i}" aria-label="第 ${i + 1} 张${recommended === i && !demo ? '，画质建议' : ''}">
        <canvas width="152" height="100" aria-hidden="true"></canvas><span>${pad(i + 1)} ${recommended === i && !demo ? '· 建议' : ''}</span></button>`
       )
       .join('')}
     </div>
     <p class="ph-small">${demo ? '排练用的是合成画面。实际拍摄时会按细节和明暗建议一张，随时可换。' : '画质建议只比较细节与明暗，请自行检查表情、闭眼和背景。'}</p>
     ${key('save', '保存选中照片', 'download', 'orange wide')}
     ${key('strip', '保存三连票根', 'paper', 'wide ph-demo')}
     ${key('again', '重新开始', 'sync', 'wide')}
     <p class="ph-small">照片仅在本页内存中。下载后请自行保管，分享前再次确认大家同意。</p>`
    all('.ph-picks canvas', dialog).forEach((el, i) => {
      const c = el.getContext('2d')
      const shot = shots[i]
      const k = Math.min(el.width / shot.width, el.height / shot.height)
      c.drawImage(
        shot,
        (el.width - shot.width * k) / 2,
        (el.height - shot.height * k) / 2,
        shot.width * k,
        shot.height * k
      )
    })
    select(chosen)
    touch()
    dialog.scrollTop = 0
  }
  function select(i) {
    chosen = i
    const shot = shots[i]
    preview.hidden = false
    preview.width = shot.width
    preview.height = shot.height
    preview.setAttribute('aria-label', `${demo ? '排练画面' : '照片'} · 第 ${i + 1} 张`)
    preview.getContext('2d').drawImage(shot, 0, 0)
    all('[data-ph="pick"]', dialog).forEach((b, j) => b.setAttribute('aria-pressed', String(i === j)))
    q('[data-ph="save"]').textContent = `保存第 ${i + 1} 张 · JPG`
  }
  function save(mosaic) {
    if (phase !== 'review' || !shots.length || saving) return
    alert()
    const n = epoch,
      i = chosen
    const src = mosaic ? sheet(shots, i, demo) : shots[i]
    const suffix = mosaic ? 'strip' : pad(i + 1)
    saving = true
    try {
      src.toBlob(
        (blob) => {
          if (mosaic) discard(src)
          saving = false
          if (n !== epoch || ending || !dialog.open || phase !== 'review') return
          if (!blob) return alert('浏览器没有导出照片，请重试。')
          try {
            const ext = blob.type === 'image/jpeg' ? 'jpg' : 'png'
            downloadFile(`yaar-${demo ? 'rehearsal' : 'local'}-${suffix}.${ext}`, blob, blob.type)
            status('已发起下载 · 关闭前请检查是否保存成功')
          } catch (err) {
            alert(reason(err))
          }
        },
        'image/jpeg',
        0.94
      )
    } catch (err) {
      if (mosaic) discard(src)
      saving = false
      alert(reason(err))
    }
  }
  dialog.addEventListener(
    'click',
    (ev) => {
      const b = ev.target.closest('button[data-ph]')
      if (!b || b.disabled || ending) return
      const command = b.dataset.ph
      try {
        switch (command) {
          case 'open':
            void open()
            break
          case 'demo':
          case 'solo':
          case 'link':
            void arm(command)
            break
          case 'cancel':
            halt(demo ? '排练已停止。' : '已取消，相机已关闭。')
            break
          case 'exit':
            leave()
            break
          case 'discard':
            release()
            break
          case 'again':
            leave(true)
            break
          case 'erase':
            home()
            touch()
            break
          case 'keep':
            review()
            break
          case 'pick':
            select(+b.dataset.index)
            break
          case 'save':
            save(false)
            break
          case 'strip':
            save(true)
            break
        }
      } catch (err) {
        alert(reason(err))
      }
    },
    opts
  )
  dialog.addEventListener(
    'cancel',
    (ev) => {
      ev.preventDefault()
      if (q('[data-ph="keep"]')) review()
      else leave()
    },
    opts
  )
  dialog.addEventListener('close', release, opts)
  document.addEventListener(
    'visibilitychange',
    () => {
      if (document.hidden && phase !== 'idle' && phase !== 'review') halt('页面进入后台，本次拍摄已停止。')
    },
    opts
  )
  window.addEventListener('pagehide', release, opts)
  try {
    home()
    dialog.showModal()
    touch()
  } catch (err) {
    release()
    throw err
  }
}
