#!/usr/bin/env python3
"""Install 3MF Image Manager per user without root or network access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

FILES = ['extract_3mf_images.py', 'edit_3mf.py', 'image_extractor_gui.py',
         'launch.sh', 'app-icon.svg', 'install.py', 'install.sh', 'uninstall.py',
         'test_edit_3mf.py', 'test_extract_3mf_images.py', 'test_gui.py', 'test_installer.py', 'drop-check.html', 'LICENSE', 'VERSION', 'WINDOWS.md', 'windows_launcher.py',
         'install_windows.py', 'install-windows.ps1', 'install-windows.cmd',
         'uninstall-windows.ps1', 'uninstall-windows.cmd', 'launch-windows.ps1',
         'create_windows_shortcut.ps1', 'app-icon.ico', 'test_windows.py']


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def desktop_exec(path):
    # Desktop Exec has two escape layers: key-value decoding, then Exec quoting.
    result = ''
    for char in str(path):
        if char == '\\': result += '\\\\\\\\'
        elif char in '\"$`': result += '\\\\' + char
        elif char == '%': result += '%%'
        elif ord(char) < 32: raise ValueError('Control characters in install path')
        else: result += char
    return '"' + result + '"'


def desktop_text(launcher, icon):
    return ('[Desktop Entry]\nType=Application\nVersion=1.0\n'
            'Name=3MF Image Manager\nComment=Extract embedded images and edit 3MF previews\n'
            f'Exec=/bin/sh {desktop_exec(launcher)} %F\n'
            f'Icon={str(icon).replace(chr(92), chr(92)*2)}\n'
            'Terminal=false\nCategories=Graphics;\nMimeType=model/3mf;\nStartupNotify=true\n')


def desktop_dir():
    if shutil.which('xdg-user-dir'):
        result = subprocess.run(['xdg-user-dir', 'DESKTOP'], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip())
    return Path.home() / 'Desktop'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, help='installation directory (must not exist)')
    parser.add_argument('--desktop-dir', type=Path, help='desktop shortcut directory')
    parser.add_argument('--no-desktop', action='store_true')
    parser.add_argument('--link-source', action='store_true', help='shortcut launches unpacked source directory')
    args = parser.parse_args()
    if sys.version_info < (3, 8):
        parser.error('Python 3.8+ is required')
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import Gtk, GdkPixbuf, Gio  # noqa: F401
    except (ImportError, ValueError) as error:
        parser.error(f'Missing GTK/PyGObject: {error}. See PORTABLE_README.md for distro packages.')
    previous_handler = Gio.AppInfo.get_default_for_type('model/3mf', False)
    source = Path(__file__).resolve().parent
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share').absolute()
    root = (args.prefix or data / '3mf-image-manager').absolute()
    desktop = (args.desktop_dir or desktop_dir()).absolute()
    external = [data / 'applications/3mf-image-manager.desktop']
    if not args.no_desktop and (args.desktop_dir or desktop != Path.home()):
        external.append(desktop / '3mf-image-manager.desktop')
    for path in [root, *external]:
        if path.exists() or path.is_symlink():
            parser.error(f'Refusing to overwrite existing path: {path}')
    for name in FILES:
        if not (source / name).is_file():
            parser.error(f'Installer file missing: {name}')
    readme = source / 'PORTABLE_README.md'
    if not readme.is_file():
        parser.error('Missing PORTABLE_README.md')
    root.mkdir(parents=True)
    created = []
    try:
        installed = {}
        for name in FILES + ['PORTABLE_README.md']:
            target = root / name
            shutil.copy2(source / name, target)
            if name.endswith('.sh') or name in ('uninstall.py', 'install.py'):
                target.chmod(0o755)
            installed[name] = checksum(target)
        launcher = (source if args.link_source else root) / 'launch.sh'
        text = desktop_text(launcher, root / 'app-icon.svg')
        records = {}
        for path in external:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x', encoding='utf-8') as handle:
                created.append(path)
                handle.write(text)
            path.chmod(0o755)
            records[str(path)] = checksum(path)
        (root / 'installation.json').write_text(json.dumps(
            {'files': installed, 'shortcuts': records}, indent=2) + '\n')
    except BaseException:
        for path in created:
            path.unlink()
        shutil.rmtree(root)
        raise
    updater = shutil.which('update-desktop-database')
    if updater:
        subprocess.run([updater, str(data / 'applications')], capture_output=True)
    # Registering a new candidate can change the inferred default even without
    # editing mimeapps.list. Retain the user's previous effective handler.
    if previous_handler is not None:
        current_handler = Gio.AppInfo.get_default_for_type('model/3mf', False)
        if current_handler is None or current_handler.get_id() != previous_handler.get_id():
            previous_handler.set_as_default_for_type('model/3mf')
    print(f'Installed: {root}\nLaunch: {launcher}')
    for path in external:
        print(f'Shortcut: {path}')
    print(f'Uninstall: python3 {shlex_quote(root / "uninstall.py")}')
    print('Your desktop may require right-click → Allow Launching.')


def shlex_quote(path):
    import shlex
    return shlex.quote(str(path))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f'Install failed: {error}')
