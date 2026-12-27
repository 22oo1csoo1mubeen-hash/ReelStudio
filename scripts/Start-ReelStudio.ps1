Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$reel = Join-Path $projectRoot '.venv\Scripts\reel.exe'
if (-not (Test-Path -LiteralPath $reel -PathType Leaf)) {
    throw "ReelStudio virtual environment was not found: $reel"
}

Set-Location -LiteralPath $projectRoot
Write-Host 'Starting ReelStudio on http://127.0.0.1:8765/'
Write-Host 'Keep this window open while using the studio. Press Ctrl+C to stop it.'
& $reel ui
if ($LASTEXITCODE -ne 0) {
    throw "ReelStudio exited with code $LASTEXITCODE."
}
