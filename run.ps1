# HydroPlon - local start (Windows PowerShell 5.1+ / PowerShell 7)
# ASCII only on purpose: Windows PowerShell 5.1 reads BOM-less UTF-8 scripts as ANSI.
# 1) creates .venv on first run, 2) installs dependencies, 3) starts the server.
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
Write-Host "HydroPlon: open http://127.0.0.1:8000 in your browser (Ctrl+C stops the server)"
& .venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
