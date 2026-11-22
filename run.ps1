# HydroPlon - local start (Windows PowerShell 5.1+ / PowerShell 7)
# ASCII only on purpose: Windows PowerShell 5.1 reads BOM-less UTF-8 scripts as ANSI.
# 1) creates .venv on first run, 2) installs dependencies, 3) starts the server.
#   .\run.ps1        - this computer only (http://127.0.0.1:8000)
#   .\run.ps1 -Jury  - Jury verification mode with 1-click scenarios & SLA timer (http://127.0.0.1:8000/jury)
#   .\run.ps1 -Lan   - also reachable from a phone in the same Wi-Fi (mobile app via QR code)
param([switch]$Lan, [switch]$Jury)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment .venv ..."
    python -m venv .venv
    & .venv\Scripts\python.exe -m pip install --upgrade pip
    & .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
}
if (-not (Test-Path "backend\data\imgw\imgw_daily.npz")) {
    Write-Host "IMGW archive missing - downloading (about 3-5 min) ..."
    & .venv\Scripts\python.exe backend\scripts\fetch_imgw_archive.py --start-year 2005
}
if (-not (Test-Path "backend\data\soilgrids\soilgrids_pl_1km.npz")) {
    Write-Host "SoilGrids extract missing - downloading ..."
    & .venv\Scripts\python.exe backend\scripts\fetch_soilgrids_poland.py
}
$suffix = if ($Jury) { "/jury" } else { "" }
if ($Lan) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.PrefixOrigin -ne "WellKnown" } |
        Select-Object -First 1).IPAddress
    Write-Host "HydroPlon (LAN): open http://${ip}:8000${suffix} on this computer to show a QR code the phone can use (Ctrl+C stops the server)"
    Write-Host "Windows may ask to allow Python in the firewall for private networks."
    if ($Jury) { Start-Process "http://${ip}:8000/jury" }
    & .venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
} else {
    Write-Host "HydroPlon: open http://127.0.0.1:8000${suffix} in your browser (Ctrl+C stops the server)"
    if ($Jury) { Start-Process "http://127.0.0.1:8000/jury" }
    & .venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
}
