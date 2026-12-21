# Owner only: puts the four Android signing values into this repository's GitHub secrets. Nothing secret is shown.
# It installs GitHub's own command line tool (gh) when missing, and asks you to sign in to GitHub in the browser.
$repo = 'mahbub9179/fulato-ai-assistant'
$dir = Join-Path $PSScriptRoot '..\data\play-store'
function Find-Gh {
    $c = Get-Command gh -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $p = Join-Path $env:ProgramFiles 'GitHub CLI\gh.exe'
    if (Test-Path $p) { return $p }
}
$gh = Find-Gh
if (-not $gh) { winget install --id GitHub.cli -e --source winget; $gh = Find-Gh }
if (-not $gh) { Write-Host 'NOT DONE: GitHub CLI could not be installed.' -ForegroundColor Red; exit 1 }

& $gh auth status --hostname github.com *> $null
$signedInHere = $LASTEXITCODE -ne 0
if ($signedInHere) {
    & $gh auth login --hostname github.com --git-protocol https --skip-ssh-key --web
    if ($LASTEXITCODE -ne 0) { Write-Host 'NOT DONE: the GitHub sign-in was not finished. Run this again.' -ForegroundColor Red; exit 1 }
}
$text = Get-Content (Join-Path $dir 'keystore-secrets.txt')
$names = 'ANDROID_KEYSTORE_B64', 'ANDROID_KEYSTORE_PASSWORD', 'ANDROID_KEY_ALIAS', 'ANDROID_KEY_PASSWORD'
foreach ($name in $names) {
    if ($name -eq 'ANDROID_KEYSTORE_B64') { $value = (Get-Content (Join-Path $dir 'fulato-upload.b64.txt') -Raw) -replace '\s', '' }
    else { $value = (($text | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1) -replace "^\s*$name\s*=\s*", '').Trim() }
    if ($value) { $value | & $gh secret set $name --repo $repo }  # gh drops the line end that PowerShell adds
}
$there = (& $gh secret list --repo $repo) -join "`n"
$missing = $names | Where-Object { $there -notmatch "(?m)^$_\s" }
if ($signedInHere) {
    & $gh auth logout --hostname github.com *> $null
    # gh made itself Git's sign-in helper; signed out it would block "git push", so put Git back as it was.
    foreach ($h in 'github.com', 'gist.github.com') { git config --global --unset-all "credential.https://$h.helper" 2>$null }
}
if ($missing) { Write-Host "NOT DONE. Missing on GitHub: $($missing -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host 'DONE: all four keys are on GitHub.' -ForegroundColor Green
