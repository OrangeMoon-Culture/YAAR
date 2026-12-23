// One explicitly enabled local tray per origin. No user or device identifiers.
// Copy-on-write. A stale tab cannot replace a newer tray or bring it back after clear.
import { readCode } from './passcode.js'
const unavailable = '无法使用本地暂存，请检查浏览器权限与可用空间。仍可在线互递'
const stale = '本地暂存已改变，请刷新并重新核对'
export const trayLimit = 128
export function checkTray(value, now) {
  if (value == null) return null
  try {
    const { code, expires, peers } = value
    const { minute, site } = readCode(code)
    if (
      !Number.isSafeInteger(expires) ||
      expires < minute ||
      expires >= minute + 60 ||
      !Array.isArray(peers) ||
      peers.length > trayLimit ||
      readCode(code).code !== code
    )
      throw Error()
    if (
      new Set(peers).size !== peers.length ||
      peers.some((p) => p === code || readCode(p).code !== p || readCode(p).site !== site)
    )
      throw Error()
    return expires <= now
      ? null
      : { code, expires, peers: peers.filter((p) => readCode(p).minute + 60 > now) }
  } catch {
    throw Error('暂存数据不完整，请清除本机暂存后重试')
  }
}
export function tray(now, old = undefined, next = null, forceClear = false) {
  if (!globalThis.indexedDB) return Promise.reject(Error(unavailable))
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('yaar-meeting', 1)
    let closed = false
    const fail = () => {
      closed = true
      reject(Error(unavailable))
    }
    request.onerror = request.onblocked = fail
    request.onupgradeneeded = () => request.result.createObjectStore('tray')
    request.onsuccess = () => {
      const db = request.result
      if (closed) {
        db.close()
        return
      }
      try {
        const tx = db.transaction('tray', 'readwrite')
        const shelf = tx.objectStore('tray')
        const get = shelf.get('local')
        let result, reason
        get.onsuccess = () => {
          try {
            const stored = get.result ?? null
            const before = forceClear ? null : checkTray(stored, now)
            if (!forceClear && old !== undefined && JSON.stringify(old) !== JSON.stringify(before))
              throw Error(stale)
            result = old === undefined && !forceClear ? before : checkTray(next, now)
            if (next && JSON.stringify(result) !== JSON.stringify(next)) throw Error('见面码已过期，请刷新')
            if (result === null) {
              if (stored !== null) shelf.delete('local')
            } else if (JSON.stringify(stored) !== JSON.stringify(result)) shelf.put(result, 'local')
          } catch (error) {
            reason = error
            tx.abort()
          }
        }
        tx.oncomplete = () => {
          db.close()
          resolve(result)
        }
        tx.onabort = () => {
          db.close()
          if (reason) reject(reason)
          else fail()
        }
      } catch {
        db.close()
        fail()
      }
    }
  })
}
