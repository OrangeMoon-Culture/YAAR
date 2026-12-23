// A public, temporary address for a two-sided request. Never a login or owner key.
import { encodeQR } from './qr-code.js'
import { utf8, crc32 } from './wire.js'

export const symbols = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
export const lifetime = 48 * 3600

export function readCode(text) {
  if (typeof text !== 'string' || text.length > 80 || !/^[a-zA-Z0-9 \t\n\r-]+$/.test(text))
    throw Error('只识别 YAAR 见面码。请勿输入账号、网址或设备归属码')
  const code = text.replace(/[\s-]/g, '').toUpperCase()
  if (code.length !== 35 || !code.startsWith('YR1') || Array.from(code).some((c) => !symbols.includes(c)))
    throw Error('请核对 7 组见面码，每组 5 个字符')
  const crc = crc32(utf8(code.slice(0, -2)))
  if (symbols[(crc >> 5) & 31] + symbols[crc & 31] !== code.slice(-2))
    throw Error('见面码校验不符，请重新扫一次或核对抄写')
  const minute = Array.from(code.slice(7, 13)).reduce((n, c) => n * 32 + symbols.indexOf(c), 0)
  return { code, site: code.slice(3, 7), tail: code.slice(-5), minute: 60 * minute }
}

export function peerCode(text, own, now) {
  const a = readCode(own),
    b = readCode(text)
  if (a.code === b.code) throw Error('这是自己的码，请对准同伴的见面码')
  if (a.site !== b.site) throw Error('见面码来自另一站点，请核对双方的站点')
  if (!Number.isFinite(now) || [a, b].some((x) => now >= x.minute + 60 || x.minute > now + lifetime + 300))
    throw Error('见面码已过期或时钟相差较大，请联网核对')
  return b
}

export const grouped = (code) => readCode(code).code.match(/.{5}/g).join(' ')
export function stamp(seconds) {
  const t = new Date((seconds + 8 * 3600) * 1000)
  const n = (x) => ('0' + x).slice(-2)
  return (
    n(t.getUTCMonth() + 1) + '-' + n(t.getUTCDate()) + ' ' + n(t.getUTCHours()) + ':' + n(t.getUTCMinutes())
  )
}

export function matrix(text) {
  const { code } = readCode(text)
  const m = encodeQR(code, 'raw', { version: 3, ecc: 'high', border: 4, encoding: 'alphanumeric' })
  if (m.length !== 37 || m.some((row) => row.length !== 37)) throw Error('二维码尺寸异常')
  return m
}

// Five-bit rows. Write the label directly, so hardware never relies on
// installed typefaces, subpixel antialiasing or a scaled phone screenshot.
const glyphs = {
  0: [14, 17, 19, 21, 25, 17, 14],
  1: [4, 12, 4, 4, 4, 4, 14],
  2: [14, 17, 1, 2, 4, 8, 31],
  3: [30, 1, 1, 14, 1, 1, 30],
  4: [2, 6, 10, 18, 31, 2, 2],
  5: [31, 16, 16, 30, 1, 1, 30],
  6: [14, 16, 16, 30, 17, 17, 14],
  7: [31, 1, 2, 4, 4, 8, 8],
  8: [14, 17, 17, 14, 17, 17, 14],
  9: [14, 17, 17, 15, 1, 1, 14],
  A: [14, 17, 17, 31, 17, 17, 17],
  B: [30, 17, 17, 30, 17, 17, 30],
  C: [15, 16, 16, 16, 16, 16, 15],
  D: [30, 17, 17, 17, 17, 17, 30],
  E: [31, 16, 16, 30, 16, 16, 31],
  F: [31, 16, 16, 30, 16, 16, 16],
  G: [15, 16, 16, 23, 17, 17, 14],
  H: [17, 17, 17, 31, 17, 17, 17],
  J: [7, 2, 2, 2, 2, 18, 12],
  K: [17, 18, 20, 24, 20, 18, 17],
  M: [17, 27, 21, 21, 17, 17, 17],
  N: [17, 25, 21, 19, 17, 17, 17],
  P: [30, 17, 17, 30, 16, 16, 16],
  Q: [14, 17, 17, 17, 21, 18, 13],
  R: [30, 17, 17, 30, 20, 18, 17],
  S: [15, 16, 16, 14, 1, 1, 30],
  T: [31, 4, 4, 4, 4, 4, 4],
  V: [17, 17, 17, 17, 17, 10, 4],
  W: [17, 17, 17, 21, 21, 21, 10],
  X: [17, 17, 10, 4, 10, 17, 17],
  Y: [17, 17, 10, 4, 4, 4, 4],
  Z: [31, 1, 2, 4, 8, 16, 31],
  '-': [0, 0, 0, 14, 0, 0, 0],
  ':': [0, 4, 4, 0, 4, 4, 0],
  ' ': [0, 0, 0, 0, 0, 0, 0],
}

export function passBitmap(text) {
  const code = readCode(text),
    q = matrix(code.code)
  const raw = new Uint8Array(5000).fill(255)
  function dot(x, y) {
    if (x < 0 || y < 0 || x >= 200 || y >= 200) throw Error('纸卡超出画面')
    const k = y * 200 + x
    raw[k >> 3] &= ~(128 >> (k & 7))
  }
  q.forEach((row, y) =>
    row.forEach((on, x) => {
      if (on) for (let j = 0; j < 5; j++) for (let i = 0; i < 5; i++) dot(7 + x * 5 + i, y * 5 + j)
    })
  )
  let offset = 7
  for (const c of stamp(code.minute) + ' ' + code.tail) {
    const narrow = ' -:'.includes(c)
    glyphs[c].forEach((bits, y) => {
      for (let i = 0; i < 5; i++)
        if (bits & (16 >> i))
          for (let a = 0; a < 2; a++)
            for (let b = 0; b < 2; b++) dot(offset + 2 * i + a - (narrow ? 2 : 0), 185 + y * 2 + b)
    })
    offset += narrow ? 8 : 12
  }
  return raw
}
export function drawCode(canvas, text) {
  const q = matrix(text),
    width = q.length * 10
  canvas.width = canvas.height = width
  const ctx = canvas.getContext('2d', { alpha: false })
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, width, width)
  ctx.fillStyle = '#000'
  q.forEach((row, y) =>
    row.forEach((on, x) => {
      if (on) ctx.fillRect(x * 10, y * 10, 10, 10)
    })
  )
}
