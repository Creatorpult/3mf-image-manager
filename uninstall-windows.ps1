#requires -Version 5.1
$ErrorActionPreference = 'Stop'
try {
    $python = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'python-path.txt') -Raw -Encoding UTF8).Trim()
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Recorded MSYS2 Python was not found. Restore it before uninstalling.'
    }
    & $python (Join-Path $PSScriptRoot 'uninstall.py')
    exit $LASTEXITCODE
} catch {
    Write-Host ('Uninstall failed: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
