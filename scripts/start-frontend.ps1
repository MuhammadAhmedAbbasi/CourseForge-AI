$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $repoRoot 'frontend')
try {
    if (-not (Test-Path -LiteralPath 'node_modules')) { throw 'Run npm ci in frontend first.' }
    & npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw 'Frontend exited unsuccessfully.' }
} finally {
    Pop-Location
}
