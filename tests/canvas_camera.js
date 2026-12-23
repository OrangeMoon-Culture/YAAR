// Loaded by Playwright only. No access to a system input.
;(() => {
  const tools = (window.labCamera = {
    mode: 'live',
    calls: 0,
    released: 0,
    streams: [],
    requests: [],
    size: [640, 360],
  })
  function synthetic() {
    const canvas = document.createElement('canvas')
    ;[canvas.width, canvas.height] = tools.size
    const c = canvas.getContext('2d')
    let i = 0
    const render = () => {
      if (tools.image) {
        c.fillStyle = 'white'
        c.fillRect(0, 0, canvas.width, canvas.height)
        c.drawImage(tools.image, 140, 0, 360, 360)
        return
      }
      c.fillStyle = '#184953'
      c.fillRect(0, 0, canvas.width, canvas.height)
      for (let j = 0; j < 5; j++) {
        c.fillStyle = j % 2 ? '#ffbc62' : '#8bd8c0'
        c.fillRect(86 + j * 99, 68, 72, 144)
      }
      c.fillStyle = 'white'
      c.font = 'bold 36px Consolas'
      c.fillText('TEST  ' + String(i++).padStart(5, '0'), 110, 301)
      c.fillRect(i % 480, 250, 62, 6)
    }
    render()
    const stream = canvas.captureStream(30),
      track = stream.getVideoTracks()[0]
    tools.streams.push(stream)
    const timer = setInterval(() => {
      if (track.readyState === 'live') {
        if (!tools.freeze) render()
      } else clearInterval(timer)
    }, 33)
    const stop = track.stop.bind(track)
    track.stop = () => {
      tools.released++
      clearInterval(timer)
      stop()
    }
    return stream
  }
  Object.defineProperty(navigator, 'mediaDevices', {
    value: {
      getUserMedia(opt) {
        tools.calls++
        tools.requests.push(opt)
        if (tools.mode === 'deny') return Promise.reject(new DOMException('test', 'NotAllowedError'))
        if (tools.mode === 'wait') return new Promise((resolve) => (tools.grant = () => resolve(synthetic())))
        return Promise.resolve(synthetic())
      },
    },
    configurable: true,
  })
  tools.ended = () =>
    tools.streams.every((stream) => stream.getTracks().every((track) => track.readyState === 'ended'))
})()
