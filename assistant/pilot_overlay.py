"""Native Windows WPF always-on-top floating FULATO Screen Pilot overlay.

Runs out-of-process via built-in Windows PowerShell + PresentationFramework (DirectX WPF),
so it stays razor-sharp (HiDPI vector), freely draggable across the entire display, and
visible on top of Chrome, Telegram, PowerShell, VS Code, or even when FULATO is minimized.
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable

log = logging.getLogger("assistant.pilot_overlay")


def build_wpf_script(initial_status: str = "Listening") -> str:
    """Build the self-contained Windows PowerShell WPF script for the floating Flower orb."""
    safe_status = (
        str(initial_status or "Listening")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return rf'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName PresentationCore
Add-Type -AssemblyName WindowsBase

$xaml = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="FULATO Screen Pilot"
        Width="210"
        Height="142"
        WindowStyle="None"
        AllowsTransparency="True"
        Background="Transparent"
        Topmost="True"
        ShowInTaskbar="False"
        ResizeMode="NoResize"
        Focusable="False">
  <Grid HorizontalAlignment="Center" VerticalAlignment="Top">
    <StackPanel Orientation="Vertical" HorizontalAlignment="Center" Margin="0,4,0,0">
      <Grid x:Name="OrbArea" Width="96" Height="92" Cursor="Hand" Background="Transparent" HorizontalAlignment="Center">
        <Ellipse x:Name="AuraEllipse" Width="74" Height="74" HorizontalAlignment="Center" VerticalAlignment="Center"
                 Opacity="0.45" RenderTransformOrigin="0.5,0.5">
          <Ellipse.Fill>
            <RadialGradientBrush>
              <GradientStop Color="#8038B6F6" Offset="0.0"/>
              <GradientStop Color="#406C6EF5" Offset="0.6"/>
              <GradientStop Color="#0038B6F6" Offset="1.0"/>
            </RadialGradientBrush>
          </Ellipse.Fill>
          <Ellipse.RenderTransform>
            <ScaleTransform x:Name="AuraScale" ScaleX="1" ScaleY="1"/>
          </Ellipse.RenderTransform>
        </Ellipse>

        <Viewbox Width="72" Height="72" HorizontalAlignment="Center" VerticalAlignment="Center">
          <Viewbox.Effect>
            <DropShadowEffect Color="#38B6F6" BlurRadius="16" ShadowDepth="0" Opacity="0.48"/>
          </Viewbox.Effect>
          <Canvas Width="184" Height="184" RenderTransformOrigin="0.5,0.5">
            <Canvas.RenderTransform>
              <TransformGroup>
                <RotateTransform x:Name="FlowerRotate" Angle="0" CenterX="92" CenterY="92"/>
                <ScaleTransform x:Name="FlowerScale" ScaleX="1" ScaleY="1" CenterX="92" CenterY="92"/>
                <TranslateTransform x:Name="FlowerFloat" X="0" Y="0"/>
              </TransformGroup>
            </Canvas.RenderTransform>

            <Ellipse Width="56" Height="88" Canvas.Left="64" Canvas.Top="3" Fill="#7EECD8">
              <Ellipse.RenderTransform>
                <RotateTransform Angle="0" CenterX="28" CenterY="89"/>
              </Ellipse.RenderTransform>
            </Ellipse>
            <Ellipse Width="56" Height="88" Canvas.Left="64" Canvas.Top="3" Fill="#2CCDB2">
              <Ellipse.RenderTransform>
                <RotateTransform Angle="72" CenterX="28" CenterY="89"/>
              </Ellipse.RenderTransform>
            </Ellipse>
            <Ellipse Width="56" Height="88" Canvas.Left="64" Canvas.Top="3" Fill="#38B6F6">
              <Ellipse.RenderTransform>
                <RotateTransform Angle="144" CenterX="28" CenterY="89"/>
              </Ellipse.RenderTransform>
            </Ellipse>
            <Ellipse Width="56" Height="88" Canvas.Left="64" Canvas.Top="3" Fill="#4184F6">
              <Ellipse.RenderTransform>
                <RotateTransform Angle="216" CenterX="28" CenterY="89"/>
              </Ellipse.RenderTransform>
            </Ellipse>
            <Ellipse Width="56" Height="88" Canvas.Left="64" Canvas.Top="3" Fill="#6C6EF5">
              <Ellipse.RenderTransform>
                <RotateTransform Angle="288" CenterX="28" CenterY="89"/>
              </Ellipse.RenderTransform>
            </Ellipse>

            <Ellipse Width="62" Height="62" Canvas.Left="61" Canvas.Top="61" Fill="#FFFFFF"/>

            <Ellipse x:Name="EyeLeft" Width="10" Height="15.2" Canvas.Left="76" Canvas.Top="81.4" Fill="#14152B" RenderTransformOrigin="0.5,0.5">
              <Ellipse.RenderTransform>
                <ScaleTransform x:Name="EyeLeftScale" ScaleX="1" ScaleY="1"/>
              </Ellipse.RenderTransform>
            </Ellipse>
            <Ellipse x:Name="EyeRight" Width="10" Height="15.2" Canvas.Left="98" Canvas.Top="81.4" Fill="#14152B" RenderTransformOrigin="0.5,0.5">
              <Ellipse.RenderTransform>
                <ScaleTransform x:Name="EyeRightScale" ScaleX="1" ScaleY="1"/>
              </Ellipse.RenderTransform>
            </Ellipse>

            <Path Data="M 86,102 Q 92,108 98,102" Stroke="#14152B" StrokeThickness="3.2"
                  StrokeStartLineCap="Round" StrokeEndLineCap="Round" Fill="Transparent"/>
          </Canvas>
        </Viewbox>
      </Grid>

      <Border x:Name="PillBorder" Background="#E6111623" BorderBrush="#38FFFFFF" BorderThickness="1"
              CornerRadius="14" Padding="10,4" Margin="0,2,0,0" HorizontalAlignment="Center">
        <Border.Effect>
          <DropShadowEffect Color="#000000" BlurRadius="14" ShadowDepth="3" Opacity="0.35"/>
        </Border.Effect>
        <StackPanel Orientation="Horizontal" VerticalAlignment="Center">
          <Border x:Name="PillDragArea" Background="Transparent" Cursor="SizeAll" Padding="0,0,6,0">
            <StackPanel Orientation="Horizontal" VerticalAlignment="Center">
              <Ellipse x:Name="StatusDot" Width="7" Height="7" Fill="#22C55E" Margin="0,0,6,0" VerticalAlignment="Center"/>
              <TextBlock x:Name="StatusText" Text="{safe_status}" FontFamily="Segoe UI" FontSize="12"
                         FontWeight="SemiBold" Foreground="#FFFFFF" VerticalAlignment="Center" MaxWidth="140"
                         TextTrimming="CharacterEllipsis"/>
            </StackPanel>
          </Border>
          <Button x:Name="CloseBtn" Content="&#x00D7;" Width="18" Height="18" Padding="0"
                  FontFamily="Segoe UI" FontSize="13" FontWeight="Bold" Foreground="#CCFFFFFF"
                  Background="#22FFFFFF" BorderThickness="0" Cursor="Hand" VerticalAlignment="Center">
            <Button.Template>
              <ControlTemplate TargetType="Button">
                <Border x:Name="Bg" Background="{{TemplateBinding Background}}" CornerRadius="9">
                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center" Margin="0,-1,0,0"/>
                </Border>
                <ControlTemplate.Triggers>
                  <Trigger Property="IsMouseOver" Value="True">
                    <Setter TargetName="Bg" Property="Background" Value="#CCEF4444"/>
                    <Setter Property="Foreground" Value="#FFFFFF"/>
                  </Trigger>
                </ControlTemplate.Triggers>
              </ControlTemplate>
            </Button.Template>
          </Button>
        </StackPanel>
      </Border>
    </StackPanel>
  </Grid>
</Window>
"@

[xml]$xmlDoc = $xaml
$reader = New-Object System.Xml.XmlNodeReader $xmlDoc
$window = [System.Windows.Markup.XamlReader]::Load($reader)

$orbArea = $window.FindName('OrbArea')
$pillDragArea = $window.FindName('PillDragArea')
$closeBtn = $window.FindName('CloseBtn')
$statusText = $window.FindName('StatusText')
$statusDot = $window.FindName('StatusDot')
$auraEllipse = $window.FindName('AuraEllipse')
$auraScale = $window.FindName('AuraScale')
$flowerRotate = $window.FindName('FlowerRotate')
$flowerScale = $window.FindName('FlowerScale')
$flowerFloat = $window.FindName('FlowerFloat')
$eyeLeftScale = $window.FindName('EyeLeftScale')
$eyeRightScale = $window.FindName('EyeRightScale')

$wa = [System.Windows.SystemParameters]::WorkArea
$homeLeft = $wa.Left + ($wa.Width - $window.Width) / 2.0
$homeTop = $wa.Top + 14.0
$window.Left = $homeLeft
$window.Top = $homeTop

$state = @{{
  mood = 'calm'
  level = 0.0
  smoothLevel = 0.0
  gliding = $false
  targetLeft = $homeLeft
  targetTop = $homeTop
  tick = 0
  closing = $false
}}

function Emit-Event([string]$evtName) {{
  try {{
    $line = '{{"event":"' + $evtName + '"}}'
    [Console]::Out.WriteLine($line)
    [Console]::Out.Flush()
  }} catch {{}}
}}

function Set-DotColor([string]$hex) {{
  try {{
    $brush = (New-Object System.Windows.Media.BrushConverter).ConvertFromString($hex)
    $statusDot.Fill = $brush
  }} catch {{}}
}}

$handleDrag = {{
  param($sender, $e)
  if ($e.ButtonState -ne [System.Windows.Input.MouseButtonState]::Pressed) {{ return }}
  $startLeft = $window.Left
  $startTop = $window.Top
  $state.gliding = $false
  try {{
    $window.DragMove()
  }} catch {{}}
  $dx = [Math]::Abs($window.Left - $startLeft)
  $dy = [Math]::Abs($window.Top - $startTop)
  if ($dx -lt 4 -and $dy -lt 4 -and $sender -eq $orbArea) {{
    Emit-Event 'stop'
  }}
}}

$orbArea.Add_MouseLeftButtonDown($handleDrag)
$pillDragArea.Add_MouseLeftButtonDown($handleDrag)

$closeBtn.Add_Click({{
  $state.closing = $true
  Emit-Event 'close'
  $window.Close()
}})

# Synchronized queue + background runspace to read JSON lines from Python stdin without blocking UI
$queue = [System.Collections.Queue]::Synchronized((New-Object System.Collections.Queue))
$rs = [System.Management.Automation.Runspaces.RunspaceFactory]::CreateRunspace()
$rs.Open()
$psReader = [System.Management.Automation.PowerShell]::Create()
$psReader.Runspace = $rs
[void]$psReader.AddScript({{
  param($q)
  while ($true) {{
    try {{
      $ln = [Console]::In.ReadLine()
      if ($null -eq $ln) {{
        $q.Enqueue('{{"op":"quit"}}')
        break
      }}
      if ($ln.Length -gt 0) {{
        $q.Enqueue($ln)
      }}
    }} catch {{
      $q.Enqueue('{{"op":"quit"}}')
      break
    }}
  }}
}}).AddArgument($queue)
$readerHandle = $psReader.BeginInvoke()

$timer = New-Object System.Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(33)
$timer.Add_Tick({{
  while ($queue.Count -gt 0) {{
    $raw = [string]$queue.Dequeue()
    try {{
      $msg = $raw | ConvertFrom-Json
      if ($msg.op -eq 'quit') {{
        $state.closing = $true
        $timer.Stop()
        $window.Close()
        return
      }}
      if ($null -ne $msg.status) {{
        $statusText.Text = [string]$msg.status
      }}
      if ($null -ne $msg.mood) {{
        $state.mood = [string]$msg.mood
        switch ($state.mood) {{
          'dance' {{ Set-DotColor '#38BDF8' }}
          'think' {{ Set-DotColor '#818CF8' }}
          'glad'  {{ Set-DotColor '#2CCDB2' }}
          default {{ Set-DotColor '#22C55E' }}
        }}
      }}
      if ($null -ne $msg.level) {{
        $lv = [double]$msg.level
        if ($lv -lt 0) {{ $lv = 0 }}
        if ($lv -gt 1) {{ $lv = 1 }}
        $state.level = $lv
      }}
      if ($msg.op -eq 'move' -and $null -ne $msg.nx -and $null -ne $msg.ny) {{
        $nx = [Math]::Max(0.06, [Math]::Min(0.94, [double]$msg.nx))
        $ny = [Math]::Max(0.04, [Math]::Min(0.84, [double]$msg.ny))
        $state.targetLeft = $wa.Left + ($wa.Width * $nx) - ($window.Width / 2.0)
        $state.targetTop = $wa.Top + ($wa.Height * $ny) - 44.0
        $state.gliding = $true
      }} elseif ($msg.op -eq 'reset') {{
        $state.targetLeft = $homeLeft
        $state.targetTop = $homeTop
        $state.gliding = $true
      }}
    }} catch {{}}
  }}

  # Smooth 30 FPS living Flower animation
  $state.tick++
  $t = $state.tick * 0.11
  $state.smoothLevel = $state.smoothLevel * 0.72 + $state.level * 0.28
  $floatAmp = if ($state.mood -eq 'dance') {{ 4.5 }} elseif ($state.mood -eq 'think') {{ 3.0 }} else {{ 2.2 }}
  $flowerFloat.Y = [Math]::Sin($t) * $floatAmp

  if ($state.mood -eq 'dance') {{
    $flowerRotate.Angle = [Math]::Sin($t * 1.9) * 8.5
    $sc = 1.0 + 0.045 * [Math]::Abs([Math]::Sin($t * 2.1)) + $state.smoothLevel * 0.06
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  }} elseif ($state.mood -eq 'think') {{
    $flowerRotate.Angle = [Math]::Sin($t * 1.3) * 5.0
    $sc = 1.0 + $state.smoothLevel * 0.05
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  }} else {{
    $flowerRotate.Angle = [Math]::Sin($t * 0.6) * 2.0
    $sc = 1.0 + $state.smoothLevel * 0.04
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  }}

  $aScale = 1.0 + $state.smoothLevel * 0.50 + 0.04 * [Math]::Sin($t * 1.4)
  $auraScale.ScaleX = $aScale
  $auraScale.ScaleY = $aScale
  $auraEllipse.Opacity = [Math]::Min(0.95, 0.36 + $state.smoothLevel * 0.55)

  # Natural blink roughly every 3.4s
  $phase = $state.tick % 104
  if ($phase -ge 98 -and $phase -le 102) {{
    $eyeY = if ($phase -eq 100) {{ 0.14 }} else {{ 0.55 }}
  }} else {{
    $eyeY = 1.0
  }}
  $eyeLeftScale.ScaleY = $eyeY
  $eyeRightScale.ScaleY = $eyeY

  if ($state.gliding) {{
    $dl = $state.targetLeft - $window.Left
    $dt = $state.targetTop - $window.Top
    if ([Math]::Abs($dl) -lt 1.0 -and [Math]::Abs($dt) -lt 1.0) {{
      $window.Left = $state.targetLeft
      $window.Top = $state.targetTop
      $state.gliding = $false
    }} else {{
      $window.Left = $window.Left + ($dl * 0.22)
      $window.Top = $window.Top + ($dt * 0.22)
    }}
  }}
}})

$window.Add_ContentRendered({{
  $timer.Start()
  Emit-Event 'ready'
}})

$window.Add_Closed({{
  try {{ $timer.Stop() }} catch {{}}
  try {{ $psReader.Stop() }} catch {{}}
  try {{ $rs.Close() }} catch {{}}
}})

[void]$window.ShowDialog()
'''


class DesktopPilotOverlay:
    """Manages the out-of-process Windows WPF always-on-top FULATO Flower overlay."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._script_path = ""
        self._on_close: Callable[[], None] | None = None
        self._on_stop: Callable[[], None] | None = None
        self._ready_ev = threading.Event()
        self._last_level_ts = 0.0
        atexit.register(self.stop)

    @property
    def active(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None

    def start(
        self,
        status: str = "Listening",
        on_close: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
    ) -> bool:
        if os.name != "nt":
            return False
        with self._lock:
            if self.active:
                self._on_close = on_close
                self._on_stop = on_stop
                self._send_locked({"status": status})
                return True

            self._on_close = on_close
            self._on_stop = on_stop
            self._ready_ev = threading.Event()

            try:
                fd, script_path = tempfile.mkstemp(prefix="fulato_pilot_", suffix=".ps1")
                with os.fdopen(fd, "w", encoding="utf-8-sig") as f:
                    f.write(build_wpf_script(status))
                self._script_path = script_path

                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.Popen(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-STA",
                        "-WindowStyle", "Hidden",
                        "-ExecutionPolicy", "Bypass",
                        "-File", script_path,
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=flags,
                )
                self._proc = proc
                threading.Thread(
                    target=self._read_stdout, args=(proc,), daemon=True, name="pilot-overlay-reader"
                ).start()
            except Exception as exc:
                log.warning("Failed starting WPF Pilot overlay: %s", exc)
                self._cleanup_locked()
                return False

        ready = self._ready_ev.wait(timeout=3.5)
        if not ready:
            err_txt = ""
            with self._lock:
                proc = self._proc
                if proc is not None and proc.poll() is not None and proc.stderr:
                    try:
                        err_txt = proc.stderr.read().decode("utf-8", errors="ignore").strip()[-300:]
                    except Exception:
                        pass
                self._cleanup_locked()
            log.warning("WPF Pilot overlay did not signal ready in time. %s", err_txt)
            return False
        return True

    def _read_stdout(self, proc: subprocess.Popen) -> None:
        try:
            assert proc.stdout is not None
            for raw in iter(proc.stdout.readline, b""):
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except Exception:
                    continue
                kind = evt.get("event")
                if kind == "ready":
                    self._ready_ev.set()
                elif kind == "close":
                    cb = self._on_close
                    if cb:
                        threading.Thread(target=cb, daemon=True).start()
                elif kind == "stop":
                    cb = self._on_stop
                    if cb:
                        threading.Thread(target=cb, daemon=True).start()
        except Exception:
            pass

    def _send_locked(self, payload: dict[str, Any]) -> None:
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return
        try:
            data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
            proc.stdin.write(data)
            proc.stdin.flush()
        except Exception:
            pass

    def update(
        self,
        status: str | None = None,
        mood: str | None = None,
        level: float | None = None,
    ) -> None:
        payload: dict[str, Any] = {}
        if status is not None:
            payload["status"] = str(status)[:40]
        if mood is not None:
            payload["mood"] = str(mood)
        if level is not None:
            now = time.monotonic()
            if not payload and (now - self._last_level_ts < 0.03):
                return
            self._last_level_ts = now
            payload["level"] = round(max(0.0, min(1.0, float(level))), 3)
        if not payload:
            return
        with self._lock:
            self._send_locked(payload)

    def glide_to(self, nx: float, ny: float) -> None:
        with self._lock:
            self._send_locked({"op": "move", "nx": float(nx), "ny": float(ny)})

    def reset_pos(self) -> None:
        with self._lock:
            self._send_locked({"op": "reset"})

    def stop(self) -> None:
        with self._lock:
            self._cleanup_locked()

    def _cleanup_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.poll() is None:
                    self._send_proc_quit(proc)
                    try:
                        proc.wait(timeout=1.2)
                    except Exception:
                        proc.terminate()
                        try:
                            proc.wait(timeout=0.8)
                        except Exception:
                            proc.kill()
            except Exception:
                pass
        if self._script_path:
            try:
                os.unlink(self._script_path)
            except OSError:
                pass
            self._script_path = ""

    @staticmethod
    def _send_proc_quit(proc: subprocess.Popen) -> None:
        if proc.stdin is not None:
            try:
                proc.stdin.write(b'{"op":"quit"}\n')
                proc.stdin.flush()
            except Exception:
                pass
