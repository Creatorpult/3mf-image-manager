#!/usr/bin/env python3
"""Remove only unchanged, recorded installation files and shortcuts."""
import hashlib
import json
import sys
from pathlib import Path


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='backslashreplace')
    root = Path(__file__).resolve().parent
    manifest = root / 'installation.json'
    if not manifest.is_file():
        raise SystemExit('No installation manifest here; nothing removed.')
    state = json.loads(manifest.read_text())
    for path, expected in [(Path(p), h) for p, h in state['shortcuts'].items()] + [
            (root / name, h) for name, h in state['files'].items()]:
        if not path.exists() and not path.is_symlink():
            continue
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            print(f'Preserved changed file: {path}')
            continue
        path.unlink()
    cache = root / '__pycache__'
    if cache.is_dir() and not cache.is_symlink():
        stems = {Path(name).stem for name in state['files'] if name.endswith('.py')}
        for path in cache.iterdir():
            if path.is_file() and not path.is_symlink() and path.suffix == '.pyc' and path.name.split('.')[0] in stems:
                path.unlink()
        if not any(cache.iterdir()):
            cache.rmdir()
    manifest.unlink()
    if not any(root.iterdir()):
        root.rmdir()
        print('Uninstalled 3MF Image Manager.')
    else:
        print(f'Uninstalled; preserved other files in {root}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f'Uninstall failed: {error}')
