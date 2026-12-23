// Frames are sampled serially, transferred to the local worker, then discarded.
const problems = {
  empty: '没读到码，请靠近、摆正并留出白边',
  multiple: '画面里有多个码，请只对准一张',
  foreign: '只接受 YAAR 见面码，已忽略其他内容',
  size: '图片过小或尺寸异常',
  engine: '离线读取器未就绪，请联网重新打开，或手动输入',
}
export function scanPass({ video, report, finish, fail, file }) {
  let closed = false,
    source,
    worker,
    timeout,
    deadline,
    tick
  const canvas = document.createElement('canvas')
  const stopTracks = (stream) => stream?.getTracks().forEach((t) => t.stop())
  const close = () => {
    if (closed) return
    closed = true
    clearTimeout(timeout)
    clearTimeout(deadline)
    clearTimeout(tick)
    worker?.terminate()
    stopTracks(source)
    video.pause()
    video.srcObject = null
    canvas.width = canvas.height = 1
    document.removeEventListener('visibilitychange', onHidden)
    window.removeEventListener('pagehide', onHidden)
  }
  function cancel(msg) {
    if (closed) return
    close()
    fail(msg)
  }
  function onHidden(ev) {
    if (document.hidden || ev.type === 'pagehide') cancel('离开页面，取景已关闭')
  }
  function sendFrame(image, w, h, crop) {
    if (closed) return
    if (!w || !h) return cancel('画面不可用，请重新打开')
    const side = Math.min(w, h)
    const x = crop ? (w - side) / 2 : 0,
      y = crop ? (h - side) / 2 : 0
    if (crop) w = h = side
    const scale = Math.min(1, (crop ? 800 : 1440) / Math.max(w, h))
    const width = (canvas.width = Math.round(scale * w)),
      height = (canvas.height = Math.round(scale * h))
    if (width < 30 || height < 30) return cancel(problems.size)
    const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, width, height)
    ctx.drawImage(image, x, y, w, h, 0, 0, width, height)
    const { data } = ctx.getImageData(0, 0, width, height)
    timeout = setTimeout(() => cancel('识别超时，请重试或手动输入'), 9000)
    worker.postMessage({ data, width, height }, [data.buffer])
    ctx.clearRect(0, 0, width, height)
  }
  function capture() {
    if (closed) return
    if (video.readyState < 2) {
      tick = setTimeout(capture, 120)
      return
    }
    try {
      sendFrame(video, video.videoWidth, video.videoHeight, true)
    } catch {
      cancel('取景中断，请重试或选择图片')
    }
  }
  function result({ data }) {
    if (closed) return
    clearTimeout(timeout)
    if (data.code) {
      close()
      finish(data.code)
      return
    }
    const msg = problems[data.issue] || problems.engine
    if (file || ['size', 'engine'].includes(data.issue)) return cancel(msg)
    report(msg)
    tick = setTimeout(capture, 220)
  }
  async function start() {
    if (closed) return
    if (document.hidden) return cancel('请将页面留在前台')
    document.addEventListener('visibilitychange', onHidden)
    window.addEventListener('pagehide', onHidden)
    deadline = setTimeout(() => cancel('本次取景已超时，请重新开启'), 60000)
    try {
      worker = new Worker(new URL('./read-pass.js', import.meta.url), { type: 'module' })
      worker.onmessage = result
      worker.onmessageerror = worker.onerror = () => cancel(problems.engine)
    } catch {
      return cancel(problems.engine)
    }
    if (file) {
      if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 6 * 1024 * 1024)
        return cancel('请选择 6 MB 内的 PNG、JPEG 或 WebP 图片')
      let img
      try {
        img = await createImageBitmap(file)
        if (img.width * img.height > 18000000) return cancel('请使用 1,800 万像素内的图片')
        sendFrame(img, img.width, img.height, false)
      } catch {
        cancel('图片无法读取，请重新选择')
      } finally {
        img?.close()
      }
      return
    }
    if (!globalThis.isSecureContext || !navigator.mediaDevices?.getUserMedia)
      return cancel('此处无法启用相机，请选择图片或手动输入')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 } },
        audio: false,
      })
      if (closed) return stopTracks(stream)
      source = stream
      for (const t of stream.getVideoTracks()) t.onended = () => cancel('相机已中断，请重新打开')
      video.srcObject = stream
      await video.play()
      if (!closed) {
        report('请让白边完整入镜，一次只扫一张')
        capture()
      }
    } catch {
      cancel('相机不可用或未获许可，可选择图片或手动输入')
    }
  }
  // Allow callers to assign the disposer even when startup fails synchronously.
  queueMicrotask(start)
  return close
}
