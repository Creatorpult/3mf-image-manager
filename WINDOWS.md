# Windows source — developer preview only

**No native Windows executable or installer has been built. No manual Windows
testing has been performed. There is no Windows installer download.**

This source is available for others to adapt and develop. It is not a validated
Windows product. Automated Windows CI attempts did execute some code: core archive
operations and GTK target-registration checks passed, but a Unicode shortcut
argument was corrupted in the installer test. The source now attempts to use
`IShellLinkW` instead of ANSI shortcut automation. Its complete native
installation/uninstallation path remains unverified. Physical dragging, Explorer
shortcuts, browser uploads, and Windows usability have not been tested manually.

The separate **Windows source checks (experimental, not a release gate)** workflow
can be run manually from GitHub Actions. Failures remain visible; these checks do
not gate the Linux release. See the actual run logs rather than treating the
presence of a Windows workflow as a compatibility claim.

## Development prerequisites

The shared GUI uses Python, GTK 3, PyGObject and GdkPixbuf. A plausible native
Windows environment is 64-bit [MSYS2 UCRT64](https://www.msys2.org/). Following the
[official GTK Windows guide](https://www.gtk.org/docs/installations/windows), update
MSYS2 with `pacman -Syu` and restart its terminal if requested, then install:

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-gtk3
```

Use this runtime rather than a separate python.org/Store Python. Optional image
formats may need additional GdkPixbuf loaders. For source exploration in PowerShell:

```powershell
& "C:\msys64\ucrt64\bin\python.exe" .\windows_launcher.py
```

A file argument starts the same organize workflow, which MOVES the source into a
new project folder. Work with copies when exploring this unverified Windows path.
The Linux owner-write correction is disabled on Windows; permission errors retain
the copy-elsewhere fallback. Archive edits have numbered backups as described in
the main README.

## Unverified helper scripts

`install-windows.ps1` / `.cmd`, `install_windows.py`, `windows_shortcuts.py`,
`launch-windows.ps1` and `uninstall-windows.ps1` / `.cmd` are included as development
source, not as a tested Windows installer release. Their intended design is a
per-user app under `%LOCALAPPDATA%\Programs\3MFImageManager`, using a detected
MSYS2 runtime and Desktop/Start Menu shortcuts without changing default 3MF
associations. They do not download or silently install system dependencies.

A developer may inspect and try the PowerShell entry point with `-PythonPath`
pointing to the MSYS2 runtime and `-InstallDir` pointing to a disposable test
folder. The process-local `-ExecutionPolicy Bypass` used by the `.cmd` wrapper does
not change system policy. Review the scripts before running them; do not assume
installation, Unicode shortcuts, or uninstallation work until verified in your
environment.

The MIT license permits commercial use, modification and redistribution. Copies
or substantial portions must retain the Creatorpult Games copyright and MIT
permission/license notice. Visible app credit is a courtesy, not an extra license
condition.
