# Start the backend (sensors/GPS/falls/geofence/alerts) for the Pico on port 8100.
# Allow port 8100 only on your private network in Windows Firewall.
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root "backend")
& (Join-Path $root ".venv\Scripts\python.exe") -m uvicorn app.main:app --host 0.0.0.0 --port 8100
