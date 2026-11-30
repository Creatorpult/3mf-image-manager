"""Per-user Windows installer, invoked by install-windows.ps1 with GTK Python."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from install import FILES, checksum


def known_folder(identifier):
    buffer = ctypes.create_unicode_buffer(32768)
    result = ctypes.windll.shell32.SHGetFolderPathW(None, identifier, None, 0, buffer)
    if result != 0:
        raise OSError(f'Could not locate Windows known folder {identifier}: {result}')
    return Path(buffer.value)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='backslashreplace')
    if os.name != 'nt':
        raise SystemExit('Use install.sh on Linux; this installer is for Windows.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path)
    parser.add_argument('--desktop-dir', type=Path)
    parser.add_argument('--start-menu-dir', type=Path)
    parser.add_argument('--no-desktop', action='store_true')
    args = parser.parse_args()
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk, GdkPixbuf  # noqa: F401
    root = (args.prefix or Path(os.environ['LOCALAPPDATA']) / 'Programs/3MFImageManager').absolute()
    source = Path(__file__).resolve().parent
    start_menu = args.start_menu_dir or known_folder(2)
    desktop = args.desktop_dir or known_folder(16)
    shortcuts = [start_menu / '3MF Image Manager.lnk']
    if not args.no_desktop:
        shortcuts.append(desktop / '3MF Image Manager.lnk')
    for path in [root, *shortcuts]:
        if path.exists() or path.is_symlink():
            parser.error(f'Refusing to overwrite existing path: {path}')
    names = FILES + ['PORTABLE_README.md']
    for name in names:
        if not (source / name).is_file():
            parser.error(f'Missing installer file: {name}')
    root.mkdir(parents=True)
    created = []
    try:
        files = {}
        for name in names:
            shutil.copy2(source / name, root / name)
            files[name] = checksum(root / name)
        python = Path(sys.executable).resolve()
        (root / 'python-path.txt').write_text(str(python), encoding='utf-8')
        files['python-path.txt'] = checksum(root / 'python-path.txt')
        pythonw = python.with_name('pythonw.exe')
        target = pythonw if pythonw.is_file() else python
        arguments = subprocess.list2cmdline([str(root / 'windows_launcher.py')])
        records = {}
        for shortcut in shortcuts:
            shortcut.parent.mkdir(parents=True, exist_ok=True)
            # The per-user known folder was checked above; never replace a link.
            if shortcut.exists():
                raise FileExistsError(shortcut)
            created.append(shortcut)
            subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                            '-File', str(root / 'create_windows_shortcut.ps1'),
                            '-ShortcutPath', str(shortcut), '-TargetPath', str(target),
                            '-Arguments', arguments, '-WorkingDirectory', str(root),
                            '-IconPath', str(root / 'app-icon.ico')], check=True)
            records[str(shortcut)] = checksum(shortcut)
        (root / 'installation.json').write_text(json.dumps(
            {'files': files, 'shortcuts': records}, indent=2) + '\n', encoding='utf-8')
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        shutil.rmtree(root)
        raise
    print(f'Installed experimental Windows app: {root}')
    for shortcut in shortcuts:
        print(f'Shortcut: {shortcut}')
    print(f'Uninstall: run {root / "uninstall-windows.cmd"}')
    print('MSYS2 runtime is a prerequisite and is not removed by uninstalling.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Install failed: {error}')
