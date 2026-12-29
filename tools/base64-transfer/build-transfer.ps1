param([string]$Python)
$ErrorActionPreference = 'Stop'

if (-not $Python) {
    $local = Join-Path $PSScriptRoot '..\..\.venv\Scripts\python.exe'
    $Python = if (Test-Path -LiteralPath $local) { $local } else { 'python' }
}
& $Python (Join-Path $PSScriptRoot 'transfer.py') build
if ($LASTEXITCODE -ne 0) { throw "Transfer failed with exit code $LASTEXITCODE" }
