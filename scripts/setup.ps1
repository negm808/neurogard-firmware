# One-time setup: creates .venv (Python 3.11) and installs app + backend dependencies.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11 is required (kokoro/KemeTone has no 3.13 build)." }
}
$py = Join-Path $root ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
# CPU build of PyTorch: this project laptop does not have an NVIDIA CUDA GPU.
& $py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
& $py -m pip install -r app\requirements.txt -r backend\requirements.txt
& $py -m pip install mpremote esptool
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Output "Created .env from .env.example - edit it now." }
Write-Output "Done. Next: .venv\Scripts\python app\scripts\setup_models.py   (downloads the AI models once)"
