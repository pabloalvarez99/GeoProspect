/**
 * GeoProspect Electron Preload Script
 *
 * Exposes a minimal safe API to the renderer process via contextBridge.
 * The app communicates with the backend via HTTP (not IPC), so this
 * is intentionally minimal — just exposes the backend URL and platform info.
 */

const { contextBridge } = require('electron')

contextBridge.exposeInMainWorld('electron', {
  /** The local backend API base URL */
  apiBase: 'http://127.0.0.1:8000/api',
  /** Current platform */
  platform: process.platform,
  /** Whether we are running inside Electron */
  isElectron: true,
})
