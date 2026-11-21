# Full prediction benchmark on a local NVIDIA GPU (e.g. 16 GB VRAM), Windows PowerShell 5.1+.
# Run in the repository folder:
#   powershell -ExecutionPolicy Bypass -File ml\run_benchmark_gpu.ps1
#   powershell -ExecutionPolicy Bypass -File ml\run_benchmark_gpu.ps1 -Push        # commit + push results
#   powershell -ExecutionPolicy Bypass -File ml\run_benchmark_gpu.ps1 -Models tft  # only selected models
# Needs: Python 3.10-3.12, NVIDIA driver, ml\data\power_pl.npz (copy from the laptop, 9 MB).
# Results: ml\results\benchmark_full.md / .json (appended after every model - safe to resume).
param(
    [string]$Models = "persistence,wb,lgb,xgb,cat,hyb_lgb,hyb_cat,dlstm_prod,dlstm,tft",
    [switch]$Push
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path "ml\data\power_pl.npz")) {
    Write-Host "Missing ml\data\power_pl.npz - copy it from the laptop or run: python ml\build_dataset.py --n 120"
    exit 1
}

$py = "ml\.venv-gpu\Scripts\python.exe"
if (-not (Test-Path $py)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv ml\.venv-gpu } else { python -m venv ml\.venv-gpu }
    & $py -m pip install --upgrade pip
    & $py -m pip install torch --index-url https://download.pytorch.org/whl/cu126
    & $py -m pip install "numpy>=1.26" httpx "lightgbm>=4.3" "xgboost>=2.1" "catboost>=1.2"
}
& $py -c "import torch; print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO CUDA - check NVIDIA driver')"

$env:PYTHONIOENCODING = "utf-8"
$ErrorActionPreference = "Continue"   # PS 5.1: stderr warnings of native tools must not stop the run
$log = "ml\results\benchmark_full.log"
New-Item -ItemType Directory -Force ml\results | Out-Null
& $py ml\benchmark.py --profile full --device auto --models $Models 2>&1 | Tee-Object -FilePath $log -Append

if ($Push) {
    git add ml/results/benchmark_full.md ml/results/benchmark_full.json
    git commit -m "Benchmark modeli predykcji - pelny profil (lokalne GPU)"
    git pull --rebase
    git push
}
