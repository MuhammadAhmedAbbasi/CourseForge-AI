$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $repoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
    throw 'Create .venv and install backend/requirements-dev.lock first. See README.md.'
}
Push-Location $repoRoot
try {
    & $pythonExecutable -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
    if ($LASTEXITCODE -ne 0) { throw 'Backend exited unsuccessfully.' }
} finally {
    Pop-Location
}
