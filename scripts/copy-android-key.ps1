# Owner only: copies the four Android signing values to the clipboard, one at a time, without showing them.
# Paste each one at GitHub: Settings, Secrets and variables, Actions, New repository secret.
$dir = Join-Path $PSScriptRoot '..\data\play-store'
$text = Get-Content (Join-Path $dir 'keystore-secrets.txt')
$n = 0
try {
    foreach ($name in 'ANDROID_KEYSTORE_B64', 'ANDROID_KEYSTORE_PASSWORD', 'ANDROID_KEY_ALIAS', 'ANDROID_KEY_PASSWORD') {
        $n++
        if ($name -eq 'ANDROID_KEYSTORE_B64') { $value = (Get-Content (Join-Path $dir 'fulato-upload.b64.txt') -Raw) -replace '\s', '' }
        else { $value = (($text | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1) -replace "^\s*$name\s*=\s*", '').Trim() }
        if (-not $value) { throw "$name was not found in data\play-store." }
        Set-Clipboard -Value $name
        Read-Host "[$n/4] The NAME $name is copied. Paste it in the Name box, then press Enter here" | Out-Null
        Set-Clipboard -Value $value
        Read-Host "[$n/4] The hidden VALUE is copied. Paste it in the Secret box, press Add secret, then press Enter here" | Out-Null
    }
    Write-Host 'Done. All four are copied over.'
} finally { Set-Clipboard -Value ' ' }
