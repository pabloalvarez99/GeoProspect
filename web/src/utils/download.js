// web/src/utils/download.js
import { Capacitor } from '@capacitor/core'

/**
 * On web/Electron: triggers a browser anchor download.
 * On Android (Capacitor native): fetches the file, writes to cache,
 * then opens the native Share sheet so the user can save/open it.
 *
 * @param {string} url      - Full URL to the file (must include auth token if needed via headers)
 * @param {string} filename - Suggested filename (e.g. 'targets.xlsx')
 * @param {string} [token]  - Optional Bearer token (reads from localStorage if omitted)
 */
export async function downloadFile(url, filename, token) {
  const authToken = token ?? localStorage.getItem('gp_token')
  const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {}

  if (!Capacitor.isNativePlatform()) {
    // Web / Electron: anchor click with ?token= so the browser request carries auth
    const sep = url.includes('?') ? '&' : '?'
    const a = document.createElement('a')
    a.href = authToken ? `${url}${sep}token=${encodeURIComponent(authToken)}` : url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    return
  }

  // Android native: fetch → write to cache dir → share
  const res = await fetch(url, { headers })
  if (!res.ok) throw new Error(`Download failed: ${res.status} ${res.statusText}`)

  const blob = await res.blob()
  const base64 = await blobToBase64(blob)

  // Lazy import Capacitor plugins (only bundled on native)
  const { Filesystem, Directory } = await import('@capacitor/filesystem')
  const { Share } = await import('@capacitor/share')

  const { uri } = await Filesystem.writeFile({
    path: filename,
    data: base64,
    directory: Directory.Cache,
  })

  await Share.share({
    title: filename,
    url: uri,
    dialogTitle: `Guardar ${filename}`,
  })
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result.split(',')[1])
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })
}
