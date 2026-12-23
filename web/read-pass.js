// Only public pass codes may leave the worker. No URL or arbitrary QR content.
import { readBarcodes } from './qr-zx-reader.js'
import { readCode } from './passcode.js'
export async function readPixels(frame) {
  const { data, width, height } = frame || {}
  if (
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    width < 30 ||
    height < 30 ||
    width > 1440 ||
    height > 1440 ||
    !(data instanceof Uint8ClampedArray) ||
    data.length !== 4 * width * height
  )
    return { issue: 'size' }
  let hits
  try {
    hits = await readBarcodes(
      { data, width, height },
      { formats: ['QRCode'], tryHarder: true, maxNumberOfSymbols: 4, textMode: 'Plain' }
    )
  } catch {
    return { issue: 'engine' }
  }
  if (!hits.length) return { issue: 'empty' }
  if (hits.length !== 1) return { issue: 'multiple' }
  try {
    return { code: readCode(hits[0].text).code }
  } catch {
    return { issue: 'foreign' }
  }
}
if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  self.onmessage = async (e) => self.postMessage(await readPixels(e.data))
}
