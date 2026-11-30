# Windows support — experimental

**This Windows version has not been manually tested on a Windows machine.**
Automated Windows CI, when passing, checks only the operations listed below. It
does not verify Explorer drag gestures, native GTK appearance, browser uploads,
or slicer behavior. Report problems through the GitHub issue tracker.

The Windows ZIP contains the same GTK GUI, gallery, image import/preview editing,
archive safeguards, and native file-drag code as the Linux version. It is a source
installer, **not a standalone EXE**. It requires 64-bit Windows and an MSYS2 UCRT64
Python/GTK installation. It does not silently download a runtime or need admin
rights for the app's per-user install.

## 1. Install the runtime

Install [MSYS2](https://www.msys2.org/) using its official instructions. The normal
location is `C:\msys64`. Open **MSYS2 UCRT64**, then run:

```sh
pacman -Syu
```

Restart the terminal and finish updating if MSYS2 requests it. Then install:

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-gtk3
```

Use this Python runtime, not a separate python.org/Store Python. These package
names follow the [official GTK Windows guide](https://www.gtk.org/docs/installations/windows).
Optional image formats may need additional GdkPixbuf loaders.

## 2. Install the app

Download `3mf-image-manager-windows.zip` from the release page. Extract the entire
ZIP, then double-click **install-windows.cmd**. It checks the runtime and installs
the app under `%LOCALAPPDATA%\Programs\3MFImageManager`. Desktop and Start Menu
shortcuts target the runtime's Python directly, with the GUI launcher as an
argument. Existing files and shortcuts are not overwritten.

For a custom MSYS2 path, open PowerShell in the extracted folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install-windows.ps1 -PythonPath "D:\msys64\ucrt64\bin\python.exe"
```

Optional arguments: `-InstallDir "D:\Apps\3MF Image Manager"`, `-NoDesktop`.
The `Bypass` flag applies to this process only; the installer does not change your
system execution policy. Windows may show warnings for unsigned downloaded scripts;
review the source before deciding whether to run them.

Launch from the shortcut. You may try dropping local 3MF files onto it; support
is determined by Windows Explorer, and physical drops are unverified. No default
`.3mf` file association is changed. Alternatively use the app's file chooser or
drop files into the running window. Keep the app open while browser uploads read
its temporary gallery exports.

The normal organize operation MOVES the source into a new same-name folder and
extracts images beside it. Use **Open existing 3MF** for viewing/editing without
moving, or use copy recovery if the source cannot be moved. Edits create numbered
`.bak` backups before atomic replacement. The Linux owner-write repair control is
not shown on Windows; Windows ACL/read-only issues use the copy-elsewhere fallback.

For direct source use, without installing:

```powershell
& "C:\msys64\ucrt64\bin\python.exe" .\windows_launcher.py "C:\Models\dragon.3mf"
```

## Uninstall/update

Double-click **uninstall-windows.cmd** in the installed app folder. It uses the
recorded runtime path and removes unchanged registered files and shortcuts only.
Modified/unrelated files are retained. Your model projects, image exports, and
archive backups are not deleted. MSYS2 and its runtime packages remain installed.
Uninstall the prior app version before installing a new one.

If MSYS2 was moved or removed, restore it or run `uninstall.py` from the installed
folder with another Python 3.8+ interpreter. The uninstaller uses no GTK packages.

## Automated tests

Windows CI provisions MSYS2 UCRT64, runs the Python tests, performs a temporary
per-user installation and shortcut inspection, and uninstalls that copy. Core
checks include Windows file-URI decoding, paths with spaces/plus signs/Unicode,
archive integrity, preview changes, and no POSIX permission-repair offer. Linux
installer and non-root POSIX permission tests are skipped on Windows.

CI is not a manual Windows usability or end-to-end drag-and-drop test. See the
Actions tab for the actual status of each run. The MIT license permits using,
modifying and redistributing the code, including commercially. Redistribution of
the software or substantial portions must retain the Creatorpult Games copyright
and MIT permission/license notice; no prominent UI or advertising credit is required.
