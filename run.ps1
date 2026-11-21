# HydroPlon – uruchomienie lokalne (Windows PowerShell)
# 1) tworzy środowisko wirtualne (.venv) przy pierwszym uruchomieniu, 2) instaluje zależności, 3) startuje serwer.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Tworzę środowisko .venv ..."
    python -m venv .venv
    & .venv\Scripts\python.exe -m pip install --upgrade pip
    & .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
}
if (-not (Test-Path "backend\data\imgw\imgw_daily.npz")) {
    Write-Host "Brak archiwum IMGW – pobieram (ok. 3-5 min) ..."
    & .venv\Scripts\python.exe backend\scripts\fetch_imgw_archive.py --start-year 2005
}
if (-not (Test-Path "backend\data\soilgrids\soilgrids_pl_1km.npz")) {
    & .venv\Scripts\python.exe backend\scripts\fetch_soilgrids_poland.py
}
Write-Host "Start: http://127.0.0.1:8000"
& .venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
