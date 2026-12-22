// Store opaque local copies only. A receipt is *never* inferred from a successful local write.
import { b64, unb64, utf8, receiptOf, verifyReceipt } from './wire.js'

export class StationError extends Error {
  constructor(status, reason) {
    super(reason)
    this.status = status
  }
}
export async function api(action, data = {}, ms = 20000) {
  let response
  try {
    const options = { cache: 'no-store', credentials: 'same-origin', signal: AbortSignal.timeout(ms) }
    if (action !== 'version')
      Object.assign(options, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-YAAR': '1' },
        body: JSON.stringify(data),
      })
    response = await fetch('/api/' + action, options)
  } catch {
    throw new StationError(0, '站点暂不可达，请检查网络或本机服务')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok || !body)
    throw new StationError(response.status, body?.error || '站点没有返回可用的数据')
  return body
}
async function transaction(mode, op) {
  if (!globalThis.indexedDB) throw new Error('浏览器未启用本地数据库')
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('yaar-archive', 1)
    request.onupgradeneeded = () => request.result.createObjectStore('batches', { keyPath: 'id' })
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      const db = request.result
      try {
        const tx = db.transaction('batches', mode)
        const result = op(tx.objectStore('batches'))
        tx.oncomplete = () => {
          db.close()
          resolve(result.result)
        }
        tx.onabort = () => {
          db.close()
          reject(tx.error || new Error('暂存失败'))
        }
      } catch (err) {
        db.close()
        reject(err)
      }
    }
  })
}
export const listLocal = async (units) => {
  const allowed = new Set(units)
  const list = await transaction('readonly', (s) => s.getAll())
  return list.filter((x) => allowed.has(x.unit)).sort((a, b) => b.at - a.at)
}
export const removeLocal = (id) => transaction('readwrite', (s) => s.delete(id))

async function archiveKey(key, unit) {
  // Domain separate from discovery, radio and link. The browser persists no key.
  if (key instanceof Uint8Array)
    key = await crypto.subtle.importKey('raw', key, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  const raw = await crypto.subtle.sign('HMAC', key, utf8('YAAR1/BACKUP/' + unit))
  return crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt', 'decrypt'])
}
function params(row) {
  return {
    name: 'AES-GCM',
    iv: unb64(row.iv),
    tagLength: 128,
    additionalData: utf8(JSON.stringify([row.schema, row.id, row.unit, row.generation, row.count, row.at])),
  }
}
export async function sealBatch(key, batch, city = '') {
  const { unit, generation, count, sha256 } = await receiptOf(batch)
  const row = {
    schema: 'yaar.archive.v1',
    id: unit + '-' + generation + '-' + sha256,
    unit,
    generation,
    count,
    at: Date.now(),
    iv: b64(crypto.getRandomValues(new Uint8Array(12))),
  }
  const plain = utf8(JSON.stringify({ batch, city: city.trim() }))
  const ct = await crypto.subtle.encrypt(params(row), await archiveKey(key, unit), plain)
  row.payload = b64(new Uint8Array(ct))
  return row
}
export async function openBatch(key, row) {
  if (
    row?.schema !== 'yaar.archive.v1' ||
    !/^[0-9a-f]{24}$/.test(row.unit) ||
    !Number.isSafeInteger(row.generation) ||
    !Number.isSafeInteger(row.count) ||
    row.count < 1 ||
    row.count > 1536 ||
    !Number.isSafeInteger(row.at) ||
    typeof row.payload !== 'string' ||
    row.payload.length > 65536
  )
    throw new Error('无法识别这份加密备份')
  let data
  try {
    const bytes = await crypto.subtle.decrypt(
      params(row),
      await archiveKey(key, row.unit),
      unb64(row.payload)
    )
    data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
  } catch {
    throw new Error('归属码不匹配或备份受损')
  }
  const receipt = await receiptOf(data.batch)
  if (
    receipt.unit !== row.unit ||
    receipt.count !== row.count ||
    receipt.generation !== row.generation ||
    row.id !== row.unit + '-' + row.generation + '-' + receipt.sha256
  )
    throw new Error('备份索引与内容不符')
  return data
}
export async function stage(
  session,
  city,
  onProgress,
  save = (row) => transaction('readwrite', (s) => s.put(row))
) {
  const batch = await session.download(onProgress)
  if (!batch) return null
  const row = await sealBatch(session.key, batch, city)
  try {
    await save(row)
  } catch {
    throw new Error('浏览器暂存失败。设备原件还在，请检查剩余空间或离开隐私窗口。')
  }
  return row
}
export async function syncRow(key, row, session = null, post = api, remove = removeLocal) {
  const data = await openBatch(key, row)
  const receipt = await post('upload', data, 90000)
  await verifyReceipt(data.batch, receipt)
  let ack = false
  if (session && !session.closed && session.state.unit === receipt.unit) {
    const state = await session.info()
    if (
      state.count === receipt.count &&
      state.generation === receipt.generation &&
      state.crc === receipt.crc
    ) {
      await session.ack(data.batch, receipt)
      ack = true
    }
  }
  await remove(row.id)
  return { count: receipt.count, ack }
}

export async function portableBatch(obj) {
  const src = obj?.version === 1 ? obj.batch : obj
  if (
    !src ||
    typeof src.unit !== 'string' ||
    !/^[0-9a-f]{24}$/.test(src.unit) ||
    !Number.isInteger(src.generation) ||
    src.generation < 0 ||
    src.generation > 0xffffffff ||
    !Number.isInteger(src.count) ||
    src.count < 1 ||
    src.count > 1536 ||
    !Number.isInteger(src.crc) ||
    !Number.isSafeInteger(src.crc) ||
    typeof src.data !== 'string' ||
    src.data.length !== 4 * Math.ceil((src.count * 20) / 3)
  )
    throw new Error('无法识别的备份格式')
  const { unit, generation, count, crc, data } = src
  // Never upload unrecognised file properties or a CLI export's decoded rows.
  const batch = { unit, generation, count, crc, data }
  if (obj.version === 1) await verifyReceipt(batch, obj.receipt)
  else await receiptOf(batch)
  return batch
}
