use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};

const APP_NAME: &str = "FULATO";
const PORT: u16 = 8765;
const ENGINE_URL: &str = "http://127.0.0.1:8765";
const SOURCE_ZIP_URL: &str =
    "https://github.com/mahbub9179/fulato-ai-assistant/archive/refs/heads/main.zip";

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
#[cfg(windows)]
const CREATE_NEW_CONSOLE: u32 = 0x0000_0010;

/// Injected into every page loaded by the main WebView (both the bundled splash and
/// http://127.0.0.1:8765). Exposes the exact `window.desktop` bridge expected by the
/// shared React frontend and enables frameless window dragging on `.drag` regions.
const DESKTOP_BRIDGE_SCRIPT: &str = r#"
(function () {
  function invokeWindow(cmd) {
    try {
      if (window.__TAURI_INTERNALS__ && typeof window.__TAURI_INTERNALS__.invoke === 'function') {
        return window.__TAURI_INTERNALS__.invoke('plugin:window|' + cmd, { label: 'main' }).catch(function () {});
      }
    } catch (_) {}
  }

  if (!window.desktop) {
    window.desktop = Object.freeze({
      minimize: function () { invokeWindow('minimize'); },
      maximize: function () { invokeWindow('toggle_maximize'); },
      close: function () { invokeWindow('close'); },
    });
  }

  function isDraggableTarget(el) {
    if (!el || !el.closest) return false;
    if (!el.closest('.drag')) return false;
    if (el.closest('.no-drag, button, a, input, textarea, select, [role="button"], [contenteditable="true"]')) {
      return false;
    }
    return true;
  }

  window.addEventListener('mousedown', function (e) {
    if (e.button !== 0) return;
    if (isDraggableTarget(e.target)) {
      invokeWindow('start_dragging');
    }
  });

  window.addEventListener('dblclick', function (e) {
    if (e.button !== 0) return;
    if (isDraggableTarget(e.target)) {
      invokeWindow('toggle_maximize');
    }
  });
})();
"#;

#[derive(Default)]
struct EngineState {
    quitting: AtomicBool,
    backend_pid: Mutex<Option<u32>>,
}

impl EngineState {
    fn set_pid(&self, pid: Option<u32>) {
        if let Ok(mut guard) = self.backend_pid.lock() {
            *guard = pid;
        }
    }

    fn take_pid(&self) -> Option<u32> {
        self.backend_pid.lock().ok().and_then(|mut g| g.take())
    }
}

#[tauri::command]
fn win_minimize(window: WebviewWindow) {
    let _ = window.minimize();
}

#[tauri::command]
fn win_maximize(window: WebviewWindow) {
    if window.is_maximized().unwrap_or(false) {
        let _ = window.unmaximize();
    } else {
        let _ = window.maximize();
    }
}

#[tauri::command]
fn win_close(window: WebviewWindow) {
    let _ = window.close();
}

#[tauri::command]
fn win_drag(window: WebviewWindow) {
    let _ = window.start_dragging();
}

fn show_main_window(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let _ = win.unminimize();
        let _ = win.show();
        let _ = win.set_focus();
    }
}

/// The hotkey for the small window: first take the text selected in the program in front (the small window
/// must not have the focus yet), then open it.
fn quick_hotkey(app: &AppHandle) {
    let open = app
        .get_webview_window("quick")
        .map(|w| w.is_visible().unwrap_or(false) && w.is_focused().unwrap_or(false))
        .unwrap_or(false);
    let app = app.clone();
    thread::spawn(move || {
        if !open {
            call_engine("/api/anywhere/grab");
        }
        let on_main = app.clone();
        let _ = app.run_on_main_thread(move || toggle_quick_window(&on_main));
    });
}

/// The hotkey for writing by voice in any program: the engine listens and types, and a small label that never takes
/// the focus shows that it does. Pressed again, it stops.
fn dictate_hotkey(app: &AppHandle) {
    let app = app.clone();
    thread::spawn(move || {
        let answer = call_engine("/api/anywhere/dictate");
        if answer.is_empty() {
            let on_main = app.clone();
            let _ = app.run_on_main_thread(move || show_main_window(&on_main)); // still starting
            return;
        }
        if !answer.contains("\"on\":true") {
            return;
        }
        if let Some(win) = app.get_webview_window("dictate") {
            let _ = win.show();
            let _ = win.eval("window.dispatchEvent(new CustomEvent('fulato:dictate-open'));");
            return;
        }
        let Ok(target) = url::Url::parse(&format!("{ENGINE_URL}/?dictate=1")) else {
            return;
        };
        let mut builder = WebviewWindowBuilder::new(&app, "dictate", WebviewUrl::External(target))
            .title("FULATO dictation")
            .inner_size(380.0, 64.0)
            .resizable(false)
            .decorations(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .focused(false)
            .focusable(false)
            .initialization_script(bridge_script("dictate"))
            .on_new_window(|_, _| NewWindowResponse::Deny);
        if let Ok(Some(screen)) = app.primary_monitor() {
            let (w, h) = (screen.size().width as f64 / screen.scale_factor(), screen.size().height as f64 / screen.scale_factor());
            builder = builder.position((w - 380.0) / 2.0, h - 64.0 - 72.0);
        }
        if let Ok(win) = builder.build() {
            let hidden = win.clone();
            win.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = hidden.hide();
                }
            });
        }
    });
}

/// The small window over other programs. The hotkey opens it (and starts listening) or hides it again.
fn toggle_quick_window(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("quick") {
        if win.is_visible().unwrap_or(false) && win.is_focused().unwrap_or(false) {
            let _ = win.hide();
            return;
        }
        let _ = win.unminimize();
        let _ = win.show();
        let _ = win.set_focus();
        let _ = win.eval("window.dispatchEvent(new CustomEvent('fulato:quick-open'));");
        return;
    }
    // Built on its own thread: on Windows, creating a window inside an event handler can lock up.
    let app = app.clone();
    thread::spawn(move || {
        if !ping_engine() {
            show_main_window(&app); // still starting: the main window says so
            return;
        }
        let Ok(target) = url::Url::parse(&format!("{ENGINE_URL}/?quick=1")) else {
            return;
        };
        let built = WebviewWindowBuilder::new(&app, "quick", WebviewUrl::External(target))
            .title("FULATO quick bar")
            .inner_size(540.0, 460.0)
            .min_inner_size(360.0, 280.0)
            .center()
            .decorations(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .focused(true)
            .initialization_script(bridge_script("quick"))
            .on_new_window(|url, _features| {
                open_external_url(url.as_str());
                NewWindowResponse::Deny
            })
            .build();
        if let Ok(win) = built {
            let hidden = win.clone();
            win.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close(); // kept ready, so the next time it opens at once
                    let _ = hidden.hide();
                }
            });
            let _ = win.set_focus();
            let _ = win.eval("window.dispatchEvent(new CustomEvent('fulato:quick-open'));");
        }
    });
}

/// The window bridge for one window: its buttons and dragging must move that window, not another.
fn bridge_script(label: &str) -> String {
    DESKTOP_BRIDGE_SCRIPT.replace("label: 'main'", &format!("label: '{label}'"))
}

fn set_splash_text(app: &AppHandle, title: &str, subtitle: &str) {
    if let Some(win) = app.get_webview_window("main") {
        let t = serde_json::to_string(title).unwrap_or_else(|_| "\"STARTING\"".into());
        let s = serde_json::to_string(subtitle).unwrap_or_else(|_| "\"\"".into());
        let _ = win.eval(&format!("window.__setSplash && window.__setSplash({t}, {s});"));
    }
}

fn is_http_url(raw: &str) -> bool {
    url::Url::parse(raw)
        .map(|u| matches!(u.scheme(), "http" | "https"))
        .unwrap_or(false)
}

fn open_external_url(raw: &str) {
    if !is_http_url(raw) {
        return;
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let _ = Command::new("rundll32")
            .args(["url.dll,FileProtocolHandler", raw])
            .creation_flags(CREATE_NO_WINDOW)
            .spawn();
    }
    #[cfg(not(windows))]
    {
        let _ = Command::new("xdg-open").arg(raw).spawn();
    }
}

fn candidate_dirs_from(exe_path: Option<&Path>, local_app_data: Option<&Path>) -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    if let Some(exe) = exe_path {
        let mut cur = exe.parent();
        for _ in 0..5 {
            if let Some(dir) = cur {
                let p = dir.to_path_buf();
                if !dirs.contains(&p) {
                    dirs.push(p);
                }
                cur = dir.parent();
            } else {
                break;
            }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        let mut cur = Some(cwd.as_path());
        for _ in 0..3 {
            if let Some(dir) = cur {
                let p = dir.to_path_buf();
                if !dirs.contains(&p) {
                    dirs.push(p);
                }
                cur = dir.parent();
            } else {
                break;
            }
        }
    }
    if let Some(local) = local_app_data {
        let p = local.join(APP_NAME);
        if !dirs.contains(&p) {
            dirs.push(p);
        }
    }
    dirs
}

fn is_installed_root(dir: &Path) -> bool {
    dir.join(".venv").join("Scripts").join("python.exe").is_file() && dir.join("assistant").is_dir()
}

fn is_installer_dir(dir: &Path) -> bool {
    dir.join("Install-Assistant.bat").is_file() && dir.join("assistant").is_dir()
}

fn find_root() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok();
    let local = std::env::var_os("LOCALAPPDATA").map(PathBuf::from);
    candidate_dirs_from(exe.as_deref(), local.as_deref())
        .into_iter()
        .find(|d| is_installed_root(d))
}

fn find_installer_dir() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok();
    let local = std::env::var_os("LOCALAPPDATA").map(PathBuf::from);
    candidate_dirs_from(exe.as_deref(), local.as_deref())
        .into_iter()
        .find(|d| is_installer_dir(d))
}

fn http_status_ok(response: &str) -> bool {
    response
        .lines()
        .next()
        .map(|line| line.starts_with("HTTP/1.") && line.contains(" 200"))
        .unwrap_or(false)
}

fn ping_engine() -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], PORT).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(1200)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(1500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(1200)));
    let req = format!(
        "GET /api/ping HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 128];
    match stream.read(&mut buf) {
        Ok(n) if n > 0 => http_status_ok(&String::from_utf8_lossy(&buf[..n])),
        _ => false,
    }
}

/// Asks the engine on this PC and waits for its whole answer ("" when it is not there).
fn call_engine(path: &str) -> String {
    let addr: SocketAddr = ([127, 0, 0, 1], PORT).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(500)) else {
        return String::new();
    };
    let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
    let _ = stream.set_read_timeout(Some(Duration::from_millis(3000)));
    let req = format!(
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    );
    let mut answer = Vec::new();
    if stream.write_all(req.as_bytes()).is_ok() {
        let _ = stream.take(4096).read_to_end(&mut answer);
    }
    String::from_utf8_lossy(&answer).replace(": ", ":")
}

#[allow(dead_code)]
fn post_engine(path: &str) {
    let addr: SocketAddr = ([127, 0, 0, 1], PORT).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(1500)) else {
        return;
    };
    let _ = stream.set_write_timeout(Some(Duration::from_millis(1500)));
    let body = "{}";
    let req = format!(
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let _ = stream.write_all(req.as_bytes());
}

#[cfg(windows)]
fn register_start_at_login() {
    use winreg::enums::HKEY_CURRENT_USER;
    use winreg::RegKey;

    // Do not auto-start hidden in the background before the user explicitly opens FULATO.
    // Clean up any legacy hidden autostart entries so the app always launches visibly first.
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    if let Ok((run_key, _)) =
        hkcu.create_subkey(r"Software\Microsoft\Windows\CurrentVersion\Run")
    {
        let _ = run_key.delete_value("MAHBUB");
        let _ = run_key.delete_value(APP_NAME);
    }
}

#[cfg(not(windows))]
fn register_start_at_login() {}

fn stop_backend(state: &EngineState) {
    if let Some(pid) = state.take_pid() {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            let _ = Command::new("taskkill")
                .args(["/PID", &pid.to_string(), "/T", "/F"])
                .creation_flags(CREATE_NO_WINDOW)
                .status();
        }
        #[cfg(not(windows))]
        {
            let _ = Command::new("kill").args(["-9", &pid.to_string()]).status();
        }
    }
}

/// The windows go away at once; the engine and the programs it started are stopped behind them. Stopping them first
/// would leave a frozen window on the screen until the last one is gone.
fn quit(app: &AppHandle, state: &Arc<EngineState>) {
    if state.quitting.swap(true, Ordering::SeqCst) {
        return; // already closing
    }
    for win in app.webview_windows().values() {
        let _ = win.hide();
    }
    let (app, state) = (app.clone(), Arc::clone(state));
    thread::spawn(move || {
        stop_backend(&state);
        app.exit(0);
        // A program that stays behind blocks the next start, so it never waits longer than this.
        thread::sleep(Duration::from_secs(3));
        std::process::exit(0);
    });
}

fn spawn_backend_once(root: &Path) -> std::io::Result<Child> {
    let logs_dir = root.join("logs");
    let _ = fs::create_dir_all(&logs_dir);
    let log_file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(logs_dir.join("backend.log"))?;
    let log_err = log_file.try_clone()?;

    let python = root.join(".venv").join("Scripts").join("python.exe");
    let mut cmd = Command::new(python);
    cmd.args(["-m", "assistant", "--app"])
        .current_dir(root)
        .env("HF_HUB_OFFLINE", "1")
        .env("PYTHONUTF8", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(log_err));

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    cmd.spawn()
}

fn start_backend_supervisor(root: PathBuf, state: Arc<EngineState>) {
    thread::spawn(move || {
        let mut restarts: u32 = 0;
        loop {
            if state.quitting.load(Ordering::SeqCst) {
                break;
            }
            let started = Instant::now();
            match spawn_backend_once(&root) {
                Ok(mut child) => {
                    state.set_pid(Some(child.id()));
                    // The app may have been closed while the engine was being spawned.
                    if state.quitting.load(Ordering::SeqCst) {
                        stop_backend(&state);
                    }
                    let _ = child.wait();
                    state.set_pid(None);
                }
                Err(_) => {
                    state.set_pid(None);
                }
            }
            if state.quitting.load(Ordering::SeqCst) {
                break;
            }
            if started.elapsed() > Duration::from_secs(120) {
                restarts = 0;
            }
            restarts = restarts.saturating_add(1);
            let delay = if restarts <= 5 { 3 } else { 60 };
            for _ in 0..delay {
                if state.quitting.load(Ordering::SeqCst) {
                    return;
                }
                thread::sleep(Duration::from_secs(1));
            }
        }
    });
}

fn bootstrap_install(app: &AppHandle, state: &EngineState) {
    let install_dir = find_installer_dir().unwrap_or_else(|| {
        std::env::var_os("LOCALAPPDATA")
            .map(PathBuf::from)
            .unwrap_or_else(std::env::temp_dir)
            .join(APP_NAME)
    });

    set_splash_text(app, "SETTING UP", "Preparing automatic FULATO setup…");
    show_main_window(app);

    if !install_dir.join("Install-Assistant.bat").is_file() {
        set_splash_text(app, "SETTING UP", "Downloading FULATO setup files…");
        let ps_script = r#"
$ErrorActionPreference = 'Stop'
$zip = Join-Path $env:TEMP ("fulato-src-" + [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() + ".zip")
$ext = $zip + "_ext"
try {
  Invoke-WebRequest -Uri $env:FULATO_URL -OutFile $zip -UseBasicParsing
  Expand-Archive -LiteralPath $zip -DestinationPath $ext -Force
  $src = (Get-ChildItem -LiteralPath $ext -Directory | Select-Object -First 1).FullName
  New-Item -ItemType Directory -Path $env:FULATO_DST -Force | Out-Null
  Get-ChildItem -LiteralPath $src -Force | ForEach-Object {
    $dstItem = Join-Path $env:FULATO_DST $_.Name
    if (($_.Name -in @('data', 'config')) -and (Test-Path $dstItem)) { return }
    Copy-Item -LiteralPath $_.FullName -Destination $dstItem -Recurse -Force
  }
} finally {
  Remove-Item -LiteralPath $ext -Recurse -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
}
"#;
        let mut cmd = Command::new("powershell");
        cmd.args(["-NoProfile", "-Command", ps_script])
            .env("FULATO_URL", SOURCE_ZIP_URL)
            .env("FULATO_DST", &install_dir);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        if cmd.status().map(|s| !s.success()).unwrap_or(true) {
            set_splash_text(
                app,
                "SETUP FAILED",
                "Could not download setup files. Check your internet connection.",
            );
            return;
        }
    }

    if let Ok(exe) = std::env::current_exe() {
        let rel_dir = install_dir.join("release");
        let dst_exe = rel_dir.join("FULATO.exe");
        if exe != dst_exe {
            let _ = fs::create_dir_all(&rel_dir);
            let _ = fs::copy(&exe, &dst_exe);
        }
    }

    // Run the installer directly in its own console. Going through `start` with quoted arguments made
    // cmd.exe open the `setup` folder in Explorer instead of running the installer.
    let mut setup = Command::new("cmd.exe");
    setup
        .args(["/c", r".\Install-Assistant.bat", "--no-pause"])
        .current_dir(&install_dir);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        setup.creation_flags(CREATE_NEW_CONSOLE);
    }
    if setup.spawn().is_err() {
        set_splash_text(app, "SETUP FAILED", "Could not start Install-Assistant.bat.");
        return;
    }

    state.quitting.store(true, Ordering::SeqCst);
    app.exit(0);
}

#[allow(dead_code)]
fn setup_tray(app: &AppHandle, state: Arc<EngineState>) -> tauri::Result<()> {
    let open_item = MenuItem::with_id(app, "open", "Open", true, None::<&str>)?;
    let listen_item =
        MenuItem::with_id(app, "listen", "Listen now (Ctrl+Alt+J)", true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_item = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;

    let menu = Menu::with_items(app, &[&open_item, &listen_item, &sep, &quit_item])?;

    let mut builder = TrayIconBuilder::with_id("main-tray")
        .tooltip(APP_NAME)
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(move |app, event| match event.id.as_ref() {
            "open" => show_main_window(app),
            "listen" => {
                show_main_window(app);
                thread::spawn(|| post_engine("/api/listen"));
            }
            "quit" => quit(app, &state),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(tray.app_handle());
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    let _ = builder.build(app)?;
    Ok(())
}

pub fn run() {
    let state = Arc::new(EngineState::default());

    let state_for_setup = Arc::clone(&state);
    let state_for_exit = Arc::clone(&state);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            show_main_window(app);
        }))
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    if event.state == ShortcutState::Pressed {
                        if shortcut.key == Code::KeyD {
                            dictate_hotkey(app);
                        } else {
                            quick_hotkey(app);
                        }
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![
            win_minimize,
            win_maximize,
            win_close,
            win_drag
        ])
        .setup(move |app| {
            let handle = app.handle().clone();

            let win = WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::App("index.html".into()),
            )
            .title(APP_NAME)
            .inner_size(1320.0, 840.0)
            .min_inner_size(900.0, 600.0)
            .center()
            .decorations(false)
            .visible(true)
            .focused(true)
            .initialization_script(DESKTOP_BRIDGE_SCRIPT)
            .on_new_window(|url, _features| {
                open_external_url(url.as_str());
                NewWindowResponse::Deny
            })
            .build()?;

            // Works while FULATO is open, also when it is minimized. Another program may own one of the keys:
            // ignore individual conflicts so the other shortcut and everything else still work.
            let alt_space = Shortcut::new(Some(Modifiers::ALT), Code::Space);
            let ctrl_alt_j = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyJ);
            let _ = app.global_shortcut().register(alt_space);
            let _ = app.global_shortcut().register(ctrl_alt_j);
            let ctrl_alt_d = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyD);
            let _ = app.global_shortcut().register(ctrl_alt_d);

            let close_app = handle.clone();
            let close_state = Arc::clone(&state_for_setup);
            win.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    // Close-to-exit by default: stop FULATO-owned backend and exit completely
                    // (background execution & tray persistence are disabled by default).
                    api.prevent_close(); // quit() ends the program, the hidden quick window too
                    quit(&close_app, &close_state);
                }
            });

            let boot_handle = handle.clone();
            let boot_state = Arc::clone(&state_for_setup);
            thread::spawn(move || {
                let root = find_root();
                if !ping_engine() {
                    if let Some(ref r) = root {
                        register_start_at_login();
                        start_backend_supervisor(r.clone(), Arc::clone(&boot_state));
                    } else {
                        bootstrap_install(&boot_handle, &boot_state);
                        return;
                    }
                } else {
                    register_start_at_login();
                }

                for _ in 0..400 {
                    if boot_state.quitting.load(Ordering::SeqCst) {
                        return;
                    }
                    if ping_engine() {
                        break;
                    }
                    thread::sleep(Duration::from_millis(300));
                }

                if boot_state.quitting.load(Ordering::SeqCst) {
                    return;
                }
                if let Some(main_win) = boot_handle.get_webview_window("main") {
                    if let Ok(target) = url::Url::parse(ENGINE_URL) {
                        let _ = main_win.navigate(target);
                    }
                }
            });

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building FULATO desktop shell");

    app.run(move |_app_handle, event| {
        if let tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit = event {
            state_for_exit.quitting.store(true, Ordering::SeqCst);
            stop_backend(&state_for_exit);
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn http_url_validation_rejects_non_http_schemes() {
        assert!(is_http_url("https://github.com/mahbub9179/fulato-ai-assistant"));
        assert!(is_http_url("http://127.0.0.1:8765/docs"));
        assert!(!is_http_url("javascript:alert(1)"));
        assert!(!is_http_url("file:///C:/Windows/System32/cmd.exe"));
        assert!(!is_http_url("not a url"));
    }

    #[test]
    fn quick_window_controls_only_itself() {
        assert!(DESKTOP_BRIDGE_SCRIPT.contains("label: 'main'"));
        let quick = bridge_script("quick");
        assert!(quick.contains("label: 'quick'") && !quick.contains("label: 'main'"));
    }

    #[test]
    fn http_status_parser_matches_only_200() {
        assert!(http_status_ok("HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"));
        assert!(http_status_ok("HTTP/1.0 200 OK\r\n\r\n"));
        assert!(!http_status_ok("HTTP/1.1 503 Service Unavailable\r\n\r\n"));
        assert!(!http_status_ok(""));
    }

    #[test]
    fn candidate_dirs_includes_exe_ancestors_and_localappdata() {
        let exe = PathBuf::from(r"C:\Users\Test\FULATO\release\FULATO.exe");
        let local = PathBuf::from(r"C:\Users\Test\AppData\Local");
        let dirs = candidate_dirs_from(Some(&exe), Some(&local));
        assert!(dirs.contains(&PathBuf::from(r"C:\Users\Test\FULATO\release")));
        assert!(dirs.contains(&PathBuf::from(r"C:\Users\Test\FULATO")));
        assert!(dirs.contains(&PathBuf::from(r"C:\Users\Test\AppData\Local\FULATO")));
    }
}
