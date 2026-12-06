$ErrorActionPreference = 'Stop'

function Refresh-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @()
    if ($machine) { $parts += $machine.Split(';') }
    if ($user) { $parts += $user.Split(';') }
    $extra = @(
        (Join-Path $env:USERPROFILE '.local\bin'),
        (Join-Path $env:LOCALAPPDATA 'Programs\uv'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Ollama'),
        'C:\Program Files\Git\cmd',
        'C:\Program Files\nodejs'
    )
    foreach ($dir in $extra) {
        if ($dir -and (Test-Path $dir) -and ($parts -notcontains $dir)) {
            $parts += $dir
        }
    }
    $clean = $parts | Where-Object { $_ -and $_.Trim() -ne '' } | Select-Object -Unique
    $env:Path = ($clean -join ';')
}

function Find-Tool([string]$name, [string[]]$extraPaths) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in $extraPaths) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}

function Install-WithWinget([string]$winget, [string]$label, [string]$id) {
    Write-Host "Installing $label ($id)..." -ForegroundColor Cyan
    & $winget install --id $id --exact --accept-source-agreements --accept-package-agreements --silent
    $code = $LASTEXITCODE
    Refresh-SessionPath
    if ($code -ne 0) {
        Write-Host "winget exited with code $code for $label; verifying availability..." -ForegroundColor Yellow
    }
}

Refresh-SessionPath
$wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
$winget = if ($wingetCmd) { $wingetCmd.Source } else { $null }

$tools = @(
    @{ Name = 'uv';     Label = 'uv (Python manager)'; Id = 'astral-sh.uv';      Paths = @((Join-Path $env:USERPROFILE '.local\bin\uv.exe'), (Join-Path $env:LOCALAPPDATA 'Programs\uv\uv.exe')) },
    @{ Name = 'git';    Label = 'Git';                 Id = 'Git.Git';           Paths = @('C:\Program Files\Git\cmd\git.exe', 'C:\Program Files (x86)\Git\cmd\git.exe') },
    @{ Name = 'node';   Label = 'Node.js LTS';         Id = 'OpenJS.NodeJS.LTS'; Paths = @('C:\Program Files\nodejs\node.exe') },
    @{ Name = 'ollama'; Label = 'Ollama';              Id = 'Ollama.Ollama';     Paths = @((Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe')) }
)

$missing = @()
foreach ($t in $tools) {
    if (Find-Tool $t.Name $t.Paths) {
        continue
    }
    if ($winget) {
        Install-WithWinget $winget $t.Label $t.Id
    } elseif ($t.Name -eq 'uv') {
        Write-Host "winget not found; installing uv via official installer..." -ForegroundColor Cyan
        Invoke-RestMethod 'https://astral.sh/uv/install.ps1' | Invoke-Expression
        Refresh-SessionPath
    }
    if (-not (Find-Tool $t.Name $t.Paths)) {
        $missing += "$($t.Label) ($($t.Id))"
    }
}

if ($missing.Count -gt 0) {
    Write-Host ""
    Write-Host "Could not automatically install: $($missing -join ', ')" -ForegroundColor Red
    if (-not $winget) {
        Write-Host "Windows App Installer (winget) was not found on this PC. Install App Installer from Microsoft Store or install the missing tools manually, then run Install-Assistant.bat again." -ForegroundColor Yellow
    } else {
        Write-Host "Please install the missing tool(s) above and run Install-Assistant.bat again." -ForegroundColor Yellow
    }
    exit 1
}

Write-Host "All required tools are ready (uv, Git, Node.js, Ollama)." -ForegroundColor Green
exit 0
