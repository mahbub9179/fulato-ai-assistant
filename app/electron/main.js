// Desktop shell: starts the Python assistant in the background and shows the shared UI.
const { app, BrowserWindow, Tray, Menu, globalShortcut, ipcMain, dialog, nativeImage, shell } = require('electron')
const { spawn, execFile } = require('child_process')
const fs = require('fs')
const path = require('path')
const http = require('http')

const PORT = 8765
const URL = `http://127.0.0.1:${PORT}`
const HOTKEY = 'Control+Alt+J'
let win = null, tray = null, backend = null, quitting = false, restarts = 0
const NAME = 'FULATO'
const HIDDEN = process.argv.includes('--hidden')  // started by Windows at login: stay in the tray, keep listening

/** Always start with Windows (hidden in the tray) so the wake word works as soon as the PC is on. */
function startAtLogin() {
  const exe = process.env.PORTABLE_EXECUTABLE_FILE || process.execPath
  const args = app.isPackaged ? ['--hidden'] : [app.getAppPath(), '--hidden']
  try { app.setLoginItemSettings({ openAtLogin: false, path: exe, args, name: 'MAHBUB' }) } catch {}  // old name
  try { app.setLoginItemSettings({ openAtLogin: true, path: exe, args, name: NAME }) } catch {}
}

if (!app.requestSingleInstanceLock()) app.quit()
app.on('second-instance', () => show())

/** The project folder: next to the portable exe, its parent, or (dev) two levels up from here. */
function findRoot() {
  const c = [process.env.PORTABLE_EXECUTABLE_DIR, path.dirname(process.execPath), path.resolve(__dirname, '..', '..')]
    .filter(Boolean).flatMap((d) => [d, path.dirname(d), path.dirname(path.dirname(d))])
  return c.find((d) => fs.existsSync(path.join(d, '.venv', 'Scripts', 'python.exe')) && fs.existsSync(path.join(d, 'assistant')))
}

function ping() {
  return new Promise((res) => {
    const r = http.get(URL + '/api/ping', { timeout: 1500 }, (x) => { x.resume(); res(x.statusCode === 200) })
    r.on('error', () => res(false)); r.on('timeout', () => { r.destroy(); res(false) })
  })
}

function post(p) {
  const r = http.request(URL + p, { method: 'POST', headers: { 'Content-Type': 'application/json' } })
  r.on('error', () => {}); r.end('{}')
}

function startBackend(root) {
  fs.mkdirSync(path.join(root, 'logs'), { recursive: true })
  const log = fs.openSync(path.join(root, 'logs', 'backend.log'), 'a')
  backend = spawn(path.join(root, '.venv', 'Scripts', 'python.exe'), ['-m', 'assistant', '--app'], {
    cwd: root, windowsHide: true, stdio: ['ignore', log, log],
    env: { ...process.env, HF_HUB_OFFLINE: '1', PYTHONUTF8: '1' },
  })
  const started = Date.now()
  backend.on('exit', (code) => {
    backend = null
    if (quitting) return
    // Always on: restart the engine by itself. Only quick crashes in a row count (a run of 2+ minutes resets
    // the count). After 5 quick crashes it keeps trying once a minute and tells the user once.
    if (Date.now() - started > 120000) restarts = 0
    restarts++
    if (restarts === 6) {
      dialog.showMessageBox({ type: 'warning', title: NAME, message: 'The assistant engine keeps stopping.',
        detail: `It will keep trying every minute.\nDetails: logs\\backend.log in\n${root}\n(exit code ${code})` })
    }
    setTimeout(() => startBackend(root), restarts <= 5 ? 3000 : 60000)
  })
}

function stopBackend() {
  if (backend?.pid) execFile('taskkill', ['/PID', String(backend.pid), '/T', '/F'], () => {})
}

const SPLASH = 'data:text/html;charset=utf-8,' + encodeURIComponent(`<html><body style="margin:0;height:100vh;display:grid;place-items:center;
background:radial-gradient(ellipse at center,#0b1a2e,#05070d 70%);color:#a5f3fc;font:600 15px Segoe UI,sans-serif;-webkit-app-region:drag">
<div style="text-align:center"><div style="width:90px;height:90px;margin:0 auto 22px;border-radius:50%;background:#67e8f9;
box-shadow:0 0 60px #22d3ee,0 0 120px #0891b2;animation:p 1.6s ease-in-out infinite"></div>
<div style="letter-spacing:.3em">STARTING</div><div style="opacity:.6;font-size:12px;margin-top:6px">Loading voice and AI models…</div></div>
<style>@keyframes p{50%{transform:scale(.85);opacity:.7}}</style></body></html>`)

function createWindow() {
  win = new BrowserWindow({
    width: 1320, height: 840, minWidth: 900, minHeight: 600, frame: false, backgroundColor: '#05070d', show: false,
    icon: path.join(__dirname, '..', 'build', 'icon.png'), title: NAME,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true },
  })
  win.webContents.session.setPermissionRequestHandler((_wc, perm, cb) => cb(perm === 'media'))
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' } })
  win.loadURL(SPLASH)
  win.once('ready-to-show', () => { if (!HIDDEN) win.show() })
  win.on('close', (e) => { if (!quitting) { e.preventDefault(); win.hide() } })
  win.on('page-title-updated', (_e, t) => tray?.setToolTip(t))
  // The engine was not up yet (or restarted): try again instead of leaving an error page.
  win.webContents.on('did-fail-load', (_e, code, _d, url) => {
    if (code !== -3 && url.startsWith(URL)) setTimeout(() => win && !win.isDestroyed() && win.loadURL(URL), 3000)
  })
}

function show() {
  if (!win) return
  if (win.isMinimized()) win.restore()
  win.show(); win.focus()
}

function createTray() {
  const icon = nativeImage.createFromPath(path.join(__dirname, '..', 'build', 'icon.png')).resize({ width: 16, height: 16 })
  tray = new Tray(icon)
  tray.setToolTip(NAME)
  const menu = () => Menu.buildFromTemplate([
    { label: 'Open', click: show },
    { label: `Listen now (${HOTKEY.replace('Control', 'Ctrl')})`, click: () => post('/api/listen') },
    { type: 'separator' },
    { label: 'Always on: starts with Windows', enabled: false },
    { type: 'separator' },
    { label: 'Quit (stops listening until next start)', click: () => { quitting = true; app.quit() } },
  ])
  tray.setContextMenu(menu())
  tray.on('click', show)
  tray.on('right-click', () => tray.setContextMenu(menu()))
}

ipcMain.on('win', (_e, a) => {
  if (!win) return
  if (a === 'min') win.minimize()
  else if (a === 'max') win.isMaximized() ? win.unmaximize() : win.maximize()
  else if (a === 'close') win.hide()
})

app.whenReady().then(async () => {
  app.setAppUserModelId('io.github.offlineassistant')
  startAtLogin()
  createWindow()
  createTray()
  globalShortcut.register(HOTKEY, () => { show(); post('/api/listen') })

  if (!(await ping())) {
    const root = findRoot()
    if (!root) {
      dialog.showErrorBox(`${NAME} is not installed yet`,
        'Could not find the FULATO engine (.venv and assistant folder).\n\nRun Install-Assistant.bat first, then keep FULATO.exe inside that folder (or one level below it).')
      quitting = true; app.quit(); return
    }
    startBackend(root)
  }
  for (let i = 0; i < 240 && !(await ping()); i++) await new Promise((r) => setTimeout(r, 500))
  win.loadURL(URL)
})

app.on('before-quit', () => { quitting = true; globalShortcut.unregisterAll(); stopBackend() })
app.on('window-all-closed', () => {})
