#requires -Version 5.1
param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Files)
$ErrorActionPreference = 'Stop'
$python = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'python-path.txt') -Raw -Encoding UTF8).Trim()
& $python (Join-Path $PSScriptRoot 'windows_launcher.py') @Files
exit $LASTEXITCODE
