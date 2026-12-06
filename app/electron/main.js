// Desktop shell: starts the Python assistant in the background and shows the shared UI.
const { app, BrowserWindow, Tray, Menu, globalShortcut, ipcMain, dialog, nativeImage, shell } = require('electron')
const { spawn, execFile } = require('child_process')
const fs = require('fs')
const os = require('os')
const path = require('path')
const http = require('http')
const https = require('https')
const { URL: WebURL } = require('url')

const PORT = 8765
const URL = `http://127.0.0.1:${PORT}`
const HOTKEY = 'Control+Alt+J'
const SOURCE_ZIP_URL = 'https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip'
const ALLOWED_DOWNLOAD_HOSTS = new Set(['github.com', 'codeload.github.com', 'objects.githubusercontent.com'])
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

/** Candidate project folders: next to the portable exe, its parents, or %LOCALAPPDATA%\FULATO. */
function candidateDirs() {
  const localDir = process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, 'FULATO') : null
  const near = [process.env.PORTABLE_EXECUTABLE_DIR, path.dirname(process.execPath), path.resolve(__dirname, '..', '..')]
    .filter(Boolean).flatMap((d) => [d, path.dirname(d), path.dirname(path.dirname(d))])
  return [...near, ...(localDir ? [localDir] : [])]
}

/** The installed project folder (.venv + assistant). */
function findRoot() {
  return candidateDirs().find((d) => fs.existsSync(path.join(d, '.venv', 'Scripts', 'python.exe')) && fs.existsSync(path.join(d, 'assistant')))
}

/** Existing unpacked source folder with Install-Assistant.bat (not yet set up). */
function findInstallerDir() {
  return candidateDirs().find((d) => fs.existsSync(path.join(d, 'Install-Assistant.bat')) && fs.existsSync(path.join(d, 'assistant')))
}

function splashHtml(title, subtitle) {
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(`<html><body style="margin:0;height:100vh;display:grid;place-items:center;
background:radial-gradient(ellipse at center,#0b1a2e,#05070d 70%);color:#a5f3fc;font:600 15px Segoe UI,sans-serif;-webkit-app-region:drag">
<div style="text-align:center"><div style="width:90px;height:90px;margin:0 auto 22px;border-radius:50%;background:#67e8f9;
box-shadow:0 0 60px #22d3ee,0 0 120px #0891b2;animation:p 1.6s ease-in-out infinite"></div>
<div style="letter-spacing:.3em">${title}</div><div style="opacity:.6;font-size:12px;margin-top:6px">${subtitle}</div></div>
<style>@keyframes p{50%{transform:scale(.85);opacity:.7}}</style></body></html>`)
}

function downloadFile(targetUrl, dest, redirectsLeft = 5) {
  return new Promise((resolve, reject) => {
    let parsed
    try {
      parsed = new WebURL(targetUrl)
    } catch (e) {
      reject(e); return
    }
    if (parsed.protocol !== 'https:' || !ALLOWED_DOWNLOAD_HOSTS.has(parsed.hostname.toLowerCase())) {
      reject(new Error(`Blocked download host: ${parsed.hostname}`)); return
    }
    const req = https.get(parsed.href, { headers: { 'User-Agent': 'FULATO-Setup/1.0' }, timeout: 30000 }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume()
        if (redirectsLeft <= 0) { reject(new Error('Too many redirects')); return }
        let nextUrl
        try { nextUrl = new WebURL(res.headers.location, parsed).href } catch (e) { reject(e); return }
        downloadFile(nextUrl, dest, redirectsLeft - 1).then(resolve, reject)
        return
      }
      if (res.statusCode !== 200) {
        res.resume()
        reject(new Error(`Download failed (HTTP ${res.statusCode})`)); return
      }
      const out = fs.createWriteStream(dest)
      res.pipe(out)
      out.on('finish', () => out.close(() => resolve()))
      out.on('error', (err) => { try { fs.unlinkSync(dest) } catch {} reject(err) })
    })
    req.on('timeout', () => req.destroy(new Error('Download timed out')))
    req.on('error', (err) => { try { fs.unlinkSync(dest) } catch {} reject(err) })
  })
}

function extractRepoZip(zipPath, installDir) {
  return new Promise((resolve, reject) => {
    const extractDir = zipPath + '_ext'
    fs.rmSync(extractDir, { recursive: true, force: true })
    const ps = [
      'Expand-Archive -LiteralPath $env:FULATO_ZIP -DestinationPath $env:FULATO_EXT -Force;',
      '$src = (Get-ChildItem -LiteralPath $env:FULATO_EXT -Directory | Select-Object -First 1).FullName;',
      'New-Item -ItemType Directory -Path $env:FULATO_DST -Force | Out-Null;',
      'Get-ChildItem -LiteralPath $src -Force | ForEach-Object {',
      "  $dstItem = Join-Path $env:FULATO_DST $_.Name;",
      "  if (($_.Name -in @('data', 'config')) -and (Test-Path $dstItem)) { return }",
      '  Copy-Item -LiteralPath $_.FullName -Destination $dstItem -Recurse -Force',
      '}',
    ].join(' ')
    execFile('powershell', ['-NoProfile', '-Command', ps], {
      windowsHide: true,
      env: { ...process.env, FULATO_ZIP: zipPath, FULATO_EXT: extractDir, FULATO_DST: installDir },
    }, (err, _stdout, stderr) => {
      try { fs.rmSync(extractDir, { recursive: true, force: true }) } catch {}
      try { fs.rmSync(zipPath, { force: true }) } catch {}
      if (err) reject(new Error(stderr || err.message))
      else resolve()
    })
  })
}

async function bootstrapInstall() {
  const installDir = findInstallerDir() || path.join(process.env.LOCALAPPDATA || app.getPath('userData'), 'FULATO')
  const { response } = await dialog.showMessageBox(win, {
    type: 'info',
    title: `${NAME} Setup`,
    buttons: ['Install automatically', 'Cancel'],
    defaultId: 0,
    cancelId: 1,
    message: `${NAME} needs to set up its local AI engine on this PC.`,
    detail: `Setup will automatically install any missing free tools (uv, Git, Node.js, Ollama, Python 3.11) and set up FULATO in:\n${installDir}\n\nFULATO will launch automatically once setup finishes.`,
  })
  if (response !== 0) { quitting = true; app.quit(); return }

  if (win && !win.isDestroyed()) {
    win.loadURL(splashHtml('SETTING UP', 'Downloading FULATO setup files…'))
    win.show()
  }

  try {
    if (!fs.existsSync(path.join(installDir, 'Install-Assistant.bat'))) {
      const zipPath = path.join(os.tmpdir(), `fulato-src-${Date.now()}.zip`)
      await downloadFile(SOURCE_ZIP_URL, zipPath)
      if (win && !win.isDestroyed()) win.loadURL(splashHtml('SETTING UP', 'Extracting setup files…'))
      await extractRepoZip(zipPath, installDir)
    }

    if (app.isPackaged) {
      const exeSrc = process.env.PORTABLE_EXECUTABLE_FILE || process.execPath
      const relDir = path.join(installDir, 'release')
      const exeDst = path.join(relDir, 'FULATO.exe')
      if (path.resolve(exeSrc).toLowerCase() !== path.resolve(exeDst).toLowerCase()) {
        fs.mkdirSync(relDir, { recursive: true })
        fs.copyFileSync(exeSrc, exeDst)
      }
    }

    const child = spawn('cmd.exe', ['/c', '"Install-Assistant.bat" --no-pause'], {
      cwd: installDir,
      detached: true,
      windowsHide: false,
      stdio: 'ignore',
    })
    child.unref()
  } catch (e) {
    dialog.showErrorBox(`${NAME} setup failed`, `Could not start automatic setup:\n${e.message || e}`)
  }
  quitting = true
  app.quit()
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

const SPLASH = splashHtml('STARTING', 'Loading voice and AI models…')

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
  createWindow()
  createTray()
  globalShortcut.register(HOTKEY, () => { show(); post('/api/listen') })

  if (!(await ping())) {
    const root = findRoot()
    if (!root) {
      await bootstrapInstall()
      return
    }
    startAtLogin()
    startBackend(root)
  } else {
    startAtLogin()
  }
  for (let i = 0; i < 240 && !(await ping()); i++) await new Promise((r) => setTimeout(r, 500))
  win.loadURL(URL)
})

app.on('before-quit', () => { quitting = true; globalShortcut.unregisterAll(); stopBackend() })
app.on('window-all-closed', () => {})
