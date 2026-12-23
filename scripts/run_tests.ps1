# Run every software test suite (no models, no hardware needed for most).
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
$failed = 0
foreach ($dir in "app", "backend", "firmware\pico_w") {
    Write-Output "=== $dir"
    Push-Location (Join-Path $root $dir)
    & $py -m pytest -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { $failed++ }
    Pop-Location
}
if ($failed) { Write-Output "$failed suite(s) failed"; exit 1 } else { Write-Output "All suites passed" }
