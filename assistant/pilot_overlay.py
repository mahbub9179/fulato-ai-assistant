"""Native Windows WPF always-on-top floating FULATO Bloom overlay.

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


_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName PresentationCore
Add-Type -AssemblyName WindowsBase
Add-Type -Namespace Fulato -Name Win -MemberDefinition @"
[StructLayout(LayoutKind.Sequential)] public struct PT { public int X; public int Y; }
[StructLayout(LayoutKind.Sequential)] public struct RC { public int L; public int T; public int R; public int B; }
[StructLayout(LayoutKind.Sequential)] public struct MI { public int Size; public RC Mon; public RC Work; public int Flags; }
[DllImport("user32.dll")] public static extern bool GetCursorPos(out PT p);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RC r);
[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
[DllImport("user32.dll", EntryPoint="GetWindowLongPtrW")] public static extern IntPtr GetLong(IntPtr h, int i);
[DllImport("user32.dll", EntryPoint="SetWindowLongPtrW")] public static extern IntPtr SetLong(IntPtr h, int i, IntPtr v);
[DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr h, uint a);
[DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
[DllImport("user32.dll")] public static extern IntPtr MonitorFromPoint(PT p, uint f);
[DllImport("user32.dll", EntryPoint="GetMonitorInfoW")] public static extern bool GetMonitorInfo(IntPtr m, ref MI i);
[DllImport("user32.dll")] public static extern short GetAsyncKeyState(int k);
"@
try { [void][Fulato.Win]::SetThreadDpiAwarenessContext([IntPtr](-4)) } catch {}

$xaml = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="FULATO Bloom"
        Width="360"
        Height="250"
        WindowStyle="None"
        AllowsTransparency="True"
        Background="Transparent"
        Topmost="True"
        ShowInTaskbar="False"
        ResizeMode="NoResize"
        ShowActivated="False"
        Focusable="False">
  <Grid x:Name="Root" HorizontalAlignment="Center" VerticalAlignment="Top">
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
              <TextBlock x:Name="StatusText" Text="@@STATUS@@" FontFamily="Segoe UI" FontSize="12"
                         FontWeight="SemiBold" Foreground="#FFFFFF" VerticalAlignment="Center" MaxWidth="230"
                         TextTrimming="CharacterEllipsis"/>
            </StackPanel>
          </Border>
          <Button x:Name="CloseBtn" Content="&#x00D7;" Width="18" Height="18" Padding="0"
                  FontFamily="Segoe UI" FontSize="13" FontWeight="Bold" Foreground="#CCFFFFFF"
                  Background="#22FFFFFF" BorderThickness="0" Cursor="Hand" VerticalAlignment="Center">
            <Button.Template>
              <ControlTemplate TargetType="Button">
                <Border x:Name="Bg" Background="{TemplateBinding Background}" CornerRadius="9">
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

      <Border x:Name="AskBox" Visibility="Collapsed" Background="#F2111623" BorderBrush="#38FFFFFF" BorderThickness="1"
              CornerRadius="16" Padding="14,12" Margin="0,8,0,0" HorizontalAlignment="Center" MaxWidth="330">
        <StackPanel>
          <TextBlock x:Name="AskText" FontFamily="Segoe UI" FontSize="13" Foreground="#FFFFFF" TextWrapping="Wrap"
                     TextAlignment="Center" MaxHeight="54" TextTrimming="CharacterEllipsis"/>
          <StackPanel Orientation="Horizontal" HorizontalAlignment="Center" Margin="0,10,0,0">
            <Border x:Name="NoBtn" Background="#2EFFFFFF" CornerRadius="10" Padding="20,7" Cursor="Hand" Margin="0,0,8,0">
              <TextBlock Text="No" FontFamily="Segoe UI" FontSize="13" FontWeight="SemiBold" Foreground="#FFFFFF"/>
            </Border>
            <Border x:Name="YesBtn" Background="#2CCDB2" CornerRadius="10" Padding="20,7" Cursor="Hand">
              <TextBlock Text="Yes" FontFamily="Segoe UI" FontSize="13" FontWeight="SemiBold" Foreground="#06231E"/>
            </Border>
          </StackPanel>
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
$root = $window.FindName('Root')
$askBox = $window.FindName('AskBox')
$askText = $window.FindName('AskText')
$window.FindName('YesBtn').Add_MouseLeftButtonUp({ $askBox.Visibility = 'Collapsed'; Emit-Event 'yes' })
$window.FindName('NoBtn').Add_MouseLeftButtonUp({ $askBox.Visibility = 'Collapsed'; Emit-Event 'no' })

$wa = [System.Windows.SystemParameters]::WorkArea
$homeLeft = $wa.Left + ($wa.Width - $window.Width) / 2.0
$homeTop = $wa.Top + 14.0
$window.Left = $homeLeft
$window.Top = $homeTop

$state = @{
  mood = 'calm'
  level = 0.0
  smoothLevel = 0.0
  gliding = $false
  follow = $false
  px = 0.0
  py = 0.0
  homeX = 0
  homeY = 0
  tick = 0
  hwnd = [IntPtr]::Zero
  scale = 1.0
  hidden = $true
  pen = $null
  penHwnd = [IntPtr]::Zero
  canvas = $null
  wipe = 0
  wasDown = $false
  closing = $false
}

function Emit-Event([string]$evtName) {
  try {
    $line = '{"event":"' + $evtName + '"}'
    [Console]::Out.WriteLine($line)
    [Console]::Out.Flush()
  } catch {}
}

function Set-DotColor([string]$hex) {
  try {
    $brush = (New-Object System.Windows.Media.BrushConverter).ConvertFromString($hex)
    $statusDot.Fill = $brush
  } catch {}
}

# Styles: 0x20 clicks go through, 0x80 not in Alt+Tab, 0x08000000 never takes the keyboard from the program in front
function Set-Through([IntPtr]$h, [bool]$through) {
  $v = [Fulato.Win]::GetLong($h, -20).ToInt64() -bor 0x08000080
  if ($through) { $v = $v -bor 0x20 } else { $v = $v -band (-bnot 0x20) }
  [void][Fulato.Win]::SetLong($h, -20, [IntPtr]$v)
}

function Set-Hidden([IntPtr]$h) {
  if ($h -ne [IntPtr]::Zero) { [void][Fulato.Win]::SetWindowDisplayAffinity($h, $(if ($state.hidden) { 0x11 } else { 0 })) }
}

function Set-Follow([bool]$on) {
  if ($state.follow -eq $on) { return }
  $state.follow = $on
  Set-Through $state.hwnd $on
  $k = if ($on) { 0.8 } else { 1.0 }
  $root.LayoutTransform = New-Object System.Windows.Media.ScaleTransform $k, $k
  $closeBtn.Visibility = $(if ($on) { 'Collapsed' } else { 'Visible' })
  $state.gliding = -not $on
}

function Clear-Marks {
  if ($null -ne $state.canvas) { $state.canvas.Children.Clear() }
  $state.wipe = 0
}

function New-Brush([string]$hex) { (New-Object System.Windows.Media.BrushConverter).ConvertFromString($hex) }

# Circles, arrows and words over the real screen. Nothing of it can be clicked.
function Show-Marks($msg) {
  if ($null -eq $state.pen) {
    $pen = New-Object System.Windows.Window
    $pen.WindowStyle = 'None'; $pen.AllowsTransparency = $true; $pen.Background = [System.Windows.Media.Brushes]::Transparent
    $pen.Topmost = $true; $pen.ShowInTaskbar = $false; $pen.ShowActivated = $false; $pen.IsHitTestVisible = $false
    $pen.ResizeMode = 'NoResize'; $pen.Title = 'FULATO Bloom drawing'; $pen.Width = 10; $pen.Height = 10
    $cv = New-Object System.Windows.Controls.Canvas
    $pen.Content = $cv
    $pen.Show()
    $state.pen = $pen; $state.canvas = $cv
    $state.penHwnd = (New-Object System.Windows.Interop.WindowInteropHelper $pen).Handle
    Set-Through $state.penHwnd $true
    Set-Hidden $state.penHwnd
  }
  if ($msg.fresh) { Clear-Marks }
  $a = $msg.area
  [void][Fulato.Win]::SetWindowPos($state.penHwnd, [IntPtr](-1), [int]$a[0], [int]$a[1], [int]$a[2], [int]$a[3], 0x10)
  $k = [System.Windows.PresentationSource]::FromVisual($state.pen).CompositionTarget.TransformToDevice.M11
  $wide = $a[2] / $k; $high = $a[3] / $k
  foreach ($m in $msg.marks) {
    $x = ($m.x - $a[0]) / $k; $y = ($m.y - $a[1]) / $k
    $w = [Math]::Max(46, $m.w / $k + 22); $h = [Math]::Max(40, $m.h / $k + 18)
    $line = New-Object System.Windows.Media.LinearGradientBrush
    $line.GradientStops.Add((New-Object System.Windows.Media.GradientStop ([System.Windows.Media.ColorConverter]::ConvertFromString('#2CCDB2')), 0))
    $line.GradientStops.Add((New-Object System.Windows.Media.GradientStop ([System.Windows.Media.ColorConverter]::ConvertFromString('#6C6EF5')), 1))
    $below = $y + $h / 2 + 96 -lt $high
    if ($m.shape -eq 'arrow') {
      $way = if ($below) { 1 } else { -1 }
      $y1 = $y + $way * ($m.h / $k / 2 + 6)
      $y2 = $y1 + $way * 58
      $geo = [System.Windows.Media.Geometry]::Parse(('M {0},{1} C {0},{2} {3},{4} {3},{5} M {6},{7} L {3},{5} L {8},{7}' -f
        ($x + 34), $y2, ($y2 - $way * 30), $x, ($y1 + $way * 30), $y1, ($x - 10), ($y1 + $way * 13), ($x + 12)))
      $edge = $y2
    } else {
      $r = New-Object System.Windows.Rect ($x - $w / 2), ($y - $h / 2), $w, $h
      $rad = [Math]::Min(26, $h / 2)
      $geo = New-Object System.Windows.Media.RectangleGeometry $r, $rad, $rad
      $edge = if ($below) { $y + $h / 2 } else { $y - $h / 2 }
    }
    foreach ($t in 1, 2) {  # a white line under the colored one is seen on every background
      $p = New-Object System.Windows.Shapes.Path
      $p.Data = $geo; $p.StrokeStartLineCap = 'Round'; $p.StrokeEndLineCap = 'Round'; $p.StrokeLineJoin = 'Round'
      $p.Stroke = $(if ($t -eq 1) { New-Brush '#E6FFFFFF' } else { $line })
      $p.StrokeThickness = $(if ($t -eq 1) { 8 } else { 4.5 })
      $p.Opacity = 0
      [void]$state.canvas.Children.Add($p)
      $an = New-Object System.Windows.Media.Animation.DoubleAnimation 0, 1, ([TimeSpan]::FromMilliseconds(220))
      $p.BeginAnimation([System.Windows.UIElement]::OpacityProperty, $an)
    }
    if ($m.label) {
      $tx = New-Object System.Windows.Controls.TextBlock
      $tx.Text = [string]$m.label; $tx.FontFamily = 'Segoe UI'; $tx.FontSize = 16; $tx.FontWeight = 'SemiBold'
      $tx.Foreground = [System.Windows.Media.Brushes]::White; $tx.TextWrapping = 'Wrap'; $tx.MaxWidth = 320
      $box = New-Object System.Windows.Controls.Border
      $box.Background = New-Brush '#F2111623'; $box.CornerRadius = 12; $box.Padding = '14,8'; $box.Child = $tx
      $box.BorderBrush = New-Brush '#40FFFFFF'; $box.BorderThickness = 1
      $box.Measure((New-Object System.Windows.Size 360, 300))
      $bx = [Math]::Max(8, [Math]::Min($wide - $box.DesiredSize.Width - 8, $x - $box.DesiredSize.Width / 2))
      $by = if ($below) { $edge + 10 } else { $edge - $box.DesiredSize.Height - 10 }
      [System.Windows.Controls.Canvas]::SetLeft($box, $bx)
      [System.Windows.Controls.Canvas]::SetTop($box, [Math]::Max(8, $by))
      [void]$state.canvas.Children.Add($box)
    }
  }
  $state.wipe = 0
  $state.wasDown = $true
}

$handleDrag = {
  param($sender, $e)
  if ($e.ButtonState -ne [System.Windows.Input.MouseButtonState]::Pressed) { return }
  $startLeft = $window.Left
  $startTop = $window.Top
  $state.gliding = $false
  try {
    $window.DragMove()
  } catch {}
  $state.px = $null
  $dx = [Math]::Abs($window.Left - $startLeft)
  $dy = [Math]::Abs($window.Top - $startTop)
  if ($dx -lt 4 -and $dy -lt 4 -and $sender -eq $orbArea) {
    Emit-Event 'stop'
  }
}

$orbArea.Add_MouseLeftButtonDown($handleDrag)
$pillDragArea.Add_MouseLeftButtonDown($handleDrag)

$closeBtn.Add_Click({
  $state.closing = $true
  Emit-Event 'close'
  $window.Close()
})

# Synchronized queue + background runspace to read JSON lines from Python stdin without blocking UI
$queue = [System.Collections.Queue]::Synchronized((New-Object System.Collections.Queue))
$rs = [System.Management.Automation.Runspaces.RunspaceFactory]::CreateRunspace()
$rs.Open()
$psReader = [System.Management.Automation.PowerShell]::Create()
$psReader.Runspace = $rs
[void]$psReader.AddScript({
  param($q)
  while ($true) {
    try {
      $ln = [Console]::In.ReadLine()
      if ($null -eq $ln) {
        $q.Enqueue('{"op":"quit"}')
        break
      }
      if ($ln.Length -gt 0) {
        $q.Enqueue($ln)
      }
    } catch {
      $q.Enqueue('{"op":"quit"}')
      break
    }
  }
}).AddArgument($queue)
$readerHandle = $psReader.BeginInvoke()

$timer = New-Object System.Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(25)
$timer.Add_Tick({
  while ($queue.Count -gt 0) {
    $raw = [string]$queue.Dequeue()
    try {
      $msg = $raw | ConvertFrom-Json
      if ($msg.op -eq 'quit') {
        $state.closing = $true
        $timer.Stop()
        $window.Close()
        return
      }
      if ($null -ne $msg.status) {
        $statusText.Text = [string]$msg.status
      }
      if ($null -ne $msg.mood) {
        $state.mood = [string]$msg.mood
        switch ($state.mood) {
          'dance' { Set-DotColor '#38BDF8' }
          'think' { Set-DotColor '#818CF8' }
          'glad'  { Set-DotColor '#2CCDB2' }
          'rest'  { Set-DotColor '#F59E0B' }
          default { Set-DotColor '#22C55E' }
        }
      }
      if ($null -ne $msg.level) {
        $lv = [double]$msg.level
        if ($lv -lt 0) { $lv = 0 }
        if ($lv -gt 1) { $lv = 1 }
        $state.level = $lv
      }
      switch ([string]$msg.op) {
        'follow' { Set-Follow ([bool]$msg.on) }
        'reset' { Set-Follow $false; $state.gliding = $true }
        'ask' {
          Set-Follow $false
          $askText.Text = [string]$msg.text
          $askBox.Visibility = 'Visible'
          $state.gliding = $true
        }
        'asked' { $askBox.Visibility = 'Collapsed' }
        'draw' { Show-Marks $msg }
        'wipe' { Clear-Marks }
        'hidden' { $state.hidden = [bool]$msg.on; Set-Hidden $state.hwnd; Set-Hidden $state.penHwnd }
      }
    } catch {}
  }

  # Smooth 30 FPS living Flower animation
  $state.tick++
  $t = $state.tick * 0.11
  $state.smoothLevel = $state.smoothLevel * 0.72 + $state.level * 0.28
  $floatAmp = if ($state.mood -eq 'dance') { 4.5 } elseif ($state.mood -eq 'think') { 3.0 } else { 2.2 }
  $flowerFloat.Y = [Math]::Sin($t) * $floatAmp

  if ($state.mood -eq 'dance') {
    $flowerRotate.Angle = [Math]::Sin($t * 1.9) * 8.5
    $sc = 1.0 + 0.045 * [Math]::Abs([Math]::Sin($t * 2.1)) + $state.smoothLevel * 0.06
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  } elseif ($state.mood -eq 'think') {
    $flowerRotate.Angle = [Math]::Sin($t * 1.3) * 5.0
    $sc = 1.0 + $state.smoothLevel * 0.05
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  } else {
    $flowerRotate.Angle = [Math]::Sin($t * 0.6) * 2.0
    $sc = 1.0 + $state.smoothLevel * 0.04
    $flowerScale.ScaleX = $sc
    $flowerScale.ScaleY = $sc
  }

  $aScale = 1.0 + $state.smoothLevel * 0.50 + 0.04 * [Math]::Sin($t * 1.4)
  $auraScale.ScaleX = $aScale
  $auraScale.ScaleY = $aScale
  $auraEllipse.Opacity = [Math]::Min(0.95, 0.36 + $state.smoothLevel * 0.55)

  # Natural blink roughly every 3.4s
  $phase = $state.tick % 104
  if ($phase -ge 98 -and $phase -le 102) {
    $eyeY = if ($phase -eq 100) { 0.14 } else { 0.55 }
  } else {
    $eyeY = 1.0
  }
  $eyeLeftScale.ScaleY = $eyeY
  $eyeRightScale.ScaleY = $eyeY

  if ($state.follow -or $state.gliding) {
    if ($null -eq $state.px) {
      $r = New-Object Fulato.Win+RC
      [void][Fulato.Win]::GetWindowRect($state.hwnd, [ref]$r)
      $state.px = [double]$r.L; $state.py = [double]$r.T
    }
    if ($state.follow) {
      $c = New-Object Fulato.Win+PT
      [void][Fulato.Win]::GetCursorPos([ref]$c)
      $mi = New-Object Fulato.Win+MI
      $mi.Size = [System.Runtime.InteropServices.Marshal]::SizeOf($mi)
      [void][Fulato.Win]::GetMonitorInfo([Fulato.Win]::MonitorFromPoint($c, 2), [ref]$mi)
      $half = 180 * $state.scale
      # beside the pointer, on the side that has room
      $side = if ($c.X + 150 * $state.scale -gt $mi.Work.R) { -72 } else { 72 }
      $drop = if ($c.Y + 110 * $state.scale -gt $mi.Work.B) { -112 } else { 12 }
      $tx = $c.X + $side * $state.scale - $half
      $ty = $c.Y + $drop * $state.scale
      $ease = 0.34
    } else {
      $tx = [double]$state.homeX; $ty = [double]$state.homeY
      $ease = 0.24
    }
    $dl = $tx - $state.px; $dt = $ty - $state.py
    if ([Math]::Abs($dl) -lt 1.0 -and [Math]::Abs($dt) -lt 1.0) {
      $state.px = $tx; $state.py = $ty
      $state.gliding = $false
    } else {
      $state.px += $dl * $ease; $state.py += $dt * $ease
    }
    [void][Fulato.Win]::SetWindowPos($state.hwnd, [IntPtr](-1), [int]$state.px, [int]$state.py, 0, 0, 0x11)
  }

  # a mark has done its work when the person has clicked
  if ($null -ne $state.canvas -and $state.canvas.Children.Count -gt 0) {
    $down = ([Fulato.Win]::GetAsyncKeyState(1) -band 0x8000) -ne 0
    if ($down -and -not $state.wasDown -and $state.wipe -eq 0) { $state.wipe = $state.tick + 12 }
    $state.wasDown = $down
    if ($state.wipe -gt 0 -and $state.tick -ge $state.wipe) { Clear-Marks; Emit-Event 'pressed' }
  }
})

$window.Add_ContentRendered({
  $state.hwnd = (New-Object System.Windows.Interop.WindowInteropHelper $window).Handle
  $state.scale = [System.Windows.PresentationSource]::FromVisual($window).CompositionTarget.TransformToDevice.M11
  Set-Through $state.hwnd $false
  Set-Hidden $state.hwnd
  $r = New-Object Fulato.Win+RC
  [void][Fulato.Win]::GetWindowRect($state.hwnd, [ref]$r)
  $state.homeX = $r.L; $state.homeY = $r.T; $state.px = [double]$r.L; $state.py = [double]$r.T
  $timer.Start()
  Emit-Event 'ready'
})

$window.Add_Closed({
  if ($null -ne $state.pen) { try { $state.pen.Close() } catch {} }
  try { $timer.Stop() } catch {}
  try { $psReader.Stop() } catch {}
  try { $rs.Close() } catch {}
})

[void]$window.ShowDialog()
'''


def build_wpf_script(initial_status: str = "Listening") -> str:
    """Build the self-contained Windows PowerShell WPF script for the floating Flower orb."""
    safe_status = (
        str(initial_status or "Listening")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return _SCRIPT.replace("@@STATUS@@", safe_status)


class DesktopPilotOverlay:
    """Manages the out-of-process Windows WPF always-on-top FULATO Flower overlay."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._script_path = ""
        self._on_close: Callable[[], None] | None = None
        self._on_stop: Callable[[], None] | None = None
        self.on_event: Callable[[str], None] = lambda kind: None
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
                log.warning("Failed starting WPF Bloom overlay: %s", exc)
                self._cleanup_locked()
                return False

        ready = self._ready_ev.wait(timeout=9)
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
            log.warning("WPF Bloom overlay did not signal ready in time. %s", err_txt)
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
                elif kind in ("yes", "no", "pressed"):
                    threading.Thread(target=self.on_event, args=(kind,), daemon=True).start()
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

    def send(self, op: str, **what) -> None:
        """follow (on), ask (text), asked, draw (area, marks, fresh), wipe, hidden (on)."""
        with self._lock:
            self._send_locked({"op": op, **what})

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
