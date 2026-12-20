# Shows how many of the editor's music tracks and sound effects are made on this PC (updates every 5 s).
$packs = Join-Path $PSScriptRoot '..\data\studio\packs'
$total = 736  # 32 basic sounds + 256 sounds in 8 categories + 448 music tracks in 14 moods
while ($true) {
    $snd = @(Get-ChildItem "$packs\made-sounds\*.m4a", "$packs\sfx-*\*.m4a" -ErrorAction SilentlyContinue).Count
    $mus = @(Get-ChildItem "$packs\music-*\*.m4a" -ErrorAction SilentlyContinue).Count
    $done = $snd + $mus
    $pct = [math]::Floor($done * 100 / $total)
    $bar = ('#' * [math]::Floor($pct / 2)).PadRight(50, '.')
    Clear-Host
    Write-Host 'Fulato editor: making music and sounds on this PC (no internet, no Claude tokens)'
    Write-Host ''
    Write-Host ("  Sounds : {0} / 288" -f $snd)
    Write-Host ("  Music  : {0} / 448" -f $mus)
    Write-Host ''
    Write-Host ("  [{0}] {1}%  ({2} of {3})" -f $bar, $pct, $done, $total)
    if ($done -ge $total) { Write-Host ''; Write-Host '  All done.' -ForegroundColor Green; break }
    Start-Sleep -Seconds 5
}
