# Screenshots tools/_html/*.html with headless Edge and crops to 1600x900 PNGs in dashboard-screenshots/.
# Run tools/render_mockups.py first. Headless Edge's viewport is smaller than --window-size, so render
# oversized and crop.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$repo = Split-Path -Parent $PSScriptRoot
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$tmp = Join-Path $env:TEMP 'acct-mockups'; New-Item -ItemType Directory -Force $tmp | Out-Null
$outDir = Join-Path $repo 'dashboard-screenshots'
Get-ChildItem (Join-Path $repo 'tools\_html\*.html') | ForEach-Object {
  $raw = Join-Path $tmp ($_.BaseName + '.png')
  $out = Join-Path $outDir ($_.BaseName + '.png')
  $profileDir = Join-Path $tmp 'edge-profile'
  Start-Process -FilePath $edge -Wait -WindowStyle Hidden -ArgumentList @('--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', "--user-data-dir=$profileDir", '--force-device-scale-factor=1', '--window-size=1700,1100', "--screenshot=$raw", ('file:///' + ($_.FullName -replace '\\', '/')))
  $src = [System.Drawing.Image]::FromFile($raw)
  $bmp = New-Object System.Drawing.Bitmap 1600, 900
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.DrawImage($src, (New-Object System.Drawing.Rectangle 0, 0, 1600, 900), (New-Object System.Drawing.Rectangle 0, 0, 1600, 900), [System.Drawing.GraphicsUnit]::Pixel)
  $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose(); $src.Dispose(); Remove-Item $raw
  "$out  ($((Get-Item $out).Length) bytes)"
}
