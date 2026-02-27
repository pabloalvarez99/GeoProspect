/**
 * GeoProspect Electron Main Process
 *
 * Spawns the Python/FastAPI backend (uvicorn) and loads the React frontend.
 * Dev mode  : set ELECTRON_DEV=1 — loads Vite dev server, backend launched separately.
 * Prod mode : spawns uvicorn, waits for /api/health, then loads web/dist/index.html.
 */

const { app, BrowserWindow, dialog, shell, Menu } = require('electron')
const { spawn } = require('child_process')
const path = require('path')
const http = require('http')

const isDev = process.env.ELECTRON_DEV === '1'
const API_PORT = 8000
const BACKEND_URL = `http://127.0.0.1:${API_PORT}`

let backendProcess = null
let mainWindow = null
let splashWindow = null

// ---------------------------------------------------------------------------
// Backend lifecycle
// ---------------------------------------------------------------------------

function startBackend() {
  const python = process.platform === 'win32' ? 'python' : 'python3'
  const projectRoot = path.join(__dirname, '..')

  backendProcess = spawn(
    python,
    ['-m', 'uvicorn', 'geoprospect.api.main:app', '--host', '127.0.0.1', '--port', String(API_PORT)],
    {
      cwd: projectRoot,
      env: { ...process.env },
      // In production keep output hidden; in dev-without-ELECTRON_DEV show it
      stdio: 'pipe',
    }
  )

  backendProcess.stderr.on('data', (data) => {
    // Uvicorn writes startup messages to stderr — log to console for debugging
    process.stderr.write(data)
  })

  backendProcess.on('error', (err) => {
    dialog.showErrorBox(
      'Error al iniciar backend',
      `No se pudo iniciar el servidor Python.\n\nAsegúrate de que Python y las dependencias de GeoProspect están instaladas.\n\nDetalle: ${err.message}`
    )
  })

  backendProcess.on('exit', (code, signal) => {
    if (code !== null && code !== 0) {
      console.error(`Backend exited with code ${code}`)
    }
  })
}

/**
 * Poll /api/health until it responds 200 or we exhaust retries.
 * @param {number} maxRetries
 * @param {number} intervalMs
 */
function waitForBackend(maxRetries = 40, intervalMs = 750) {
  return new Promise((resolve, reject) => {
    let attempts = 0

    const check = () => {
      http
        .get(`${BACKEND_URL}/api/health`, (res) => {
          if (res.statusCode === 200) {
            resolve()
          } else {
            retry()
          }
          // Drain the response
          res.resume()
        })
        .on('error', retry)
    }

    const retry = () => {
      attempts++
      if (attempts >= maxRetries) {
        reject(new Error('El servidor backend no respondió después de varios intentos.'))
      } else {
        setTimeout(check, intervalMs)
      }
    }

    check()
  })
}

// ---------------------------------------------------------------------------
// Splash screen
// ---------------------------------------------------------------------------

function createSplash() {
  splashWindow = new BrowserWindow({
    width: 380,
    height: 340,
    frame: false,
    resizable: false,
    center: true,
    backgroundColor: '#0f172a',
    webPreferences: { nodeIntegration: false, contextIsolation: true },
  })
  splashWindow.loadFile(path.join(__dirname, 'loading.html'))
}

function closeSplash() {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.close()
    splashWindow = null
  }
}

// ---------------------------------------------------------------------------
// Window
// ---------------------------------------------------------------------------

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 680,
    backgroundColor: '#111827', // Tailwind gray-900 — avoids flash of white
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      // Allow self-signed certs on localhost in dev
      webSecurity: !isDev,
    },
    title: 'GeoProspect',
    // Frameless-feel on macOS
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    show: false,
  })

  // Load the app
  if (isDev) {
    mainWindow.loadURL('http://localhost:5173')
    mainWindow.webContents.openDevTools()
  } else {
    const indexPath = path.join(__dirname, '..', 'web', 'dist', 'index.html')
    mainWindow.loadFile(indexPath)
  }

  // Show only once ready to avoid blank flash
  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
  })

  // Open external links in the system browser, not in Electron
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http')) {
      shell.openExternal(url)
      return { action: 'deny' }
    }
    return { action: 'allow' }
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

function buildMenu() {
  const template = [
    {
      label: 'GeoProspect',
      submenu: [
        { label: 'Acerca de GeoProspect', role: 'about' },
        { type: 'separator' },
        { label: 'Salir', accelerator: 'CmdOrCtrl+Q', click: () => app.quit() },
      ],
    },
    {
      label: 'Ver',
      submenu: [
        { label: 'Recargar', role: 'reload' },
        { label: 'Pantalla Completa', role: 'togglefullscreen' },
        ...(isDev ? [{ label: 'DevTools', role: 'toggleDevTools' }] : []),
      ],
    },
    {
      label: 'Ventana',
      submenu: [
        { label: 'Minimizar', role: 'minimize' },
        { label: 'Zoom', role: 'zoom' },
      ],
    },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

// ---------------------------------------------------------------------------
// App lifecycle
// ---------------------------------------------------------------------------

app.whenReady().then(async () => {
  buildMenu()

  if (!isDev) {
    createSplash()
    startBackend()
    try {
      await waitForBackend()
    } catch (err) {
      closeSplash()
      dialog.showErrorBox(
        'GeoProspect — Error de inicio',
        `${err.message}\n\nVerifica que Python y las dependencias del proyecto estén instaladas correctamente.`
      )
      app.quit()
      return
    }
    closeSplash()
  }

  createWindow()

  app.on('activate', () => {
    // macOS: re-create window when clicking dock icon
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  // Kill backend when app closes
  if (backendProcess && !backendProcess.killed) {
    backendProcess.kill()
  }
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('before-quit', () => {
  if (backendProcess && !backendProcess.killed) {
    backendProcess.kill()
  }
})
