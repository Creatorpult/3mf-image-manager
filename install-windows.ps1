#requires -Version 5.1
param(
    [string]$PythonPath,
    [string]$InstallDir,
    [switch]$NoDesktop
)
$ErrorActionPreference = 'Stop'
try {
    $candidates = @()
    if ($PythonPath) { $candidates += $PythonPath }
    else {
        if ($env:MSYS2_ROOT) { $candidates += (Join-Path $env:MSYS2_ROOT 'ucrt64\bin\python.exe') }
        $candidates += 'C:\msys64\ucrt64\bin\python.exe'
        $candidates += (Join-Path $env:LOCALAPPDATA 'msys64\ucrt64\bin\python.exe')
    }
    $runtime = $null
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            try {
                $env:PATH = (Split-Path -Parent $candidate) + ';' + $env:PATH
                & $candidate -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk,GdkPixbuf" *> $null
                if ($LASTEXITCODE -eq 0) { $runtime = $candidate; break }
            } catch { continue }
        }
    }
    if (-not $runtime) {
        Write-Host 'Install MSYS2 from https://www.msys2.org/ and open MSYS2 UCRT64.'
        Write-Host 'Run pacman -Syu, restart that terminal if requested, then run:'
        Write-Host 'pacman -S --needed mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-gtk3'
        throw 'Python/GTK runtime not found. See WINDOWS.md; use -PythonPath for a custom MSYS2 installation.'
    }
    $arguments = @((Join-Path $PSScriptRoot 'install_windows.py'))
    if ($InstallDir) { $arguments += @('--prefix', $InstallDir) }
    if ($NoDesktop) { $arguments += '--no-desktop' }
    & $runtime @arguments
    exit $LASTEXITCODE
} catch {
    Write-Host ('Install failed: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
