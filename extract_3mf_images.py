#!/usr/bin/env python3
"""Extract embedded images from 3MF ZIP archives using only Python's stdlib."""

import argparse
import errno
import os
import stat
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree


IMAGE_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tif', '.tiff', '.webp',
    '.svg', '.ico', '.avif', '.heic', '.heif', '.jxl', '.dds', '.tga',
}


def safe_name(name):
    """Flatten archive paths and make names portable to Windows too."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).rstrip(' .')
    if not name or name in {'.', '..'}:
        name = 'image'
    if name.split('.')[0].upper() in {
        'CON', 'PRN', 'AUX', 'NUL',
        *(f'COM{i}' for i in range(1, 10)),
        *(f'LPT{i}' for i in range(1, 10)),
    }:
        name = '_' + name
    # Leave room for collision suffixes on common filesystems.
    while len(name.encode('utf-8')) > 180:
        name = name[:-1]
    return name


def image_members(archive):
    defaults, overrides = {}, {}
    try:
        manifest = archive.getinfo('[Content_Types].xml')
    except KeyError:
        manifest = None
    if manifest is not None:
        if manifest.file_size > 4 * 1024 * 1024:
            raise ValueError('content types manifest exceeds 4 MiB')
        root = ElementTree.fromstring(archive.read(manifest))
        for item in root:
            content_type = item.get('ContentType', '').lower()
            if item.tag.rsplit('}', 1)[-1] == 'Default':
                defaults[item.get('Extension', '').lower()] = content_type
            elif item.tag.rsplit('}', 1)[-1] == 'Override':
                overrides[unquote(item.get('PartName', '').lstrip('/'))] = content_type
    for member in archive.infolist():
        suffix = Path(member.filename).suffix.lower()
        mime = overrides.get(member.filename.lstrip('/'), defaults.get(suffix[1:], ''))
        if not member.is_dir() and (suffix in IMAGE_EXTENSIONS or mime.startswith('image/')):
            yield member


def extract(source, output_root):
    """Return (count, destination), rolling back partial output on failure."""
    created = []
    try:
        with zipfile.ZipFile(source) as archive:
            members = list(image_members(archive))
            if not members:
                return 0, None
            output_root.mkdir(parents=True, exist_ok=True)
            base = safe_name(source.stem)
            index = 1
            for member in members:
                name = member.filename.replace('\\', '/').rsplit('/', 1)[-1]
                suffix = safe_name(Path(name).suffix) if Path(name).suffix else ''
                while True:
                    target = output_root / f'{base}-{index}{suffix}'
                    index += 1
                    try:
                        handle = target.open('xb')
                        created.append(target)
                        break
                    except FileExistsError:
                        continue
                with handle, archive.open(member) as image:
                    shutil.copyfileobj(image, handle, length=1024 * 1024)
            return len(members), output_root
    except BaseException:
        for target in created:
            target.unlink()
        raise


def can_allow_parent_writing(source):
    """Offer a narrow correction only for a non-root user's own real directory."""
    if not hasattr(os, 'geteuid') or os.geteuid() == 0:
        return False
    parent = Path(source).absolute().parent
    try:
        info = parent.lstat()
        return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & stat.S_IWUSR)
    except OSError:
        return False


def allow_parent_writing(source):
    """Call only after explicit consent. Add owner-write to ONE owned parent."""
    if not can_allow_parent_writing(source):
        raise PermissionError('Folder is not an eligible user-owned read-only directory')
    parent = Path(source).absolute().parent
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(parent, flags)
    try:
        info = os.fstat(descriptor)
        if info.st_uid != os.geteuid() or not stat.S_ISDIR(info.st_mode):
            raise PermissionError('Folder ownership changed; permissions left unchanged')
        before = stat.S_IMODE(info.st_mode)
        os.fchmod(descriptor, before | stat.S_IWUSR)
        after = stat.S_IMODE(os.fstat(descriptor).st_mode)
        if after != before | stat.S_IWUSR:
            raise PermissionError('Filesystem did not apply the requested owner-write change')
    finally:
        os.close(descriptor)
    return parent


class ProjectPermissionError(PermissionError):
    """The source is safe; the user can retry as a copy in another folder."""


def organize(source, output_root=None, *, copy_only=False):
    """Validate and prepare all output before removing the original source."""
    source = source.absolute()
    if source.suffix.lower() != '.3mf':
        raise ValueError('expected a .3mf file')
    if source.is_symlink() or not source.is_file():
        raise ValueError('expected a regular file, not a symlink')
    with zipfile.ZipFile(source) as archive:
        list(image_members(archive))
        bad = archive.testzip()
        if bad is not None:
            raise zipfile.BadZipFile(f'CRC check failed: {bad}')
    parent = output_root or source.parent
    destination = parent / safe_name(source.stem)
    try:
        parent.mkdir(parents=True, exist_ok=True)
        # Refuse existing folders, files, and symlinks; never merge source archives.
        destination.mkdir()
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            raise ProjectPermissionError(
                f'Cannot create project folder: {destination}. The output parent is '
                'not writable or is read-only. Original retained. Choose a writable '
                'output folder and copy the source there (--copy --output FOLDER).') from error
        raise
    try:
        count, _ = extract(source, destination)
        moved = destination / source.name
        # Exclusive creation also works across filesystems, unlike rename/link.
        with source.open('rb') as original, moved.open('xb') as target:
            shutil.copyfileobj(original, target, length=1024 * 1024)
        shutil.copystat(source, moved)
        if not copy_only:
            source.unlink()
    except BaseException as error:
        shutil.rmtree(destination)
        if isinstance(error, OSError) and error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            raise ProjectPermissionError(
                f'Cannot complete project creation/move for {source}: {error}. '
                'Original retained; partial output removed. Choose a writable '
                'output folder and copy instead (--copy --output FOLDER).') from error
        raise
    return count, moved


def main(argv=None):
    if os.name == 'nt':
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(errors='backslashreplace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='*', type=Path,
                        help='3MF files or directories (default: current directory)')
    parser.add_argument('-o', '--output', type=Path,
                        help='parent for per-source folders (default: beside each source archive)')
    parser.add_argument('--copy', action='store_true',
                        help='copy source into the project; retain original (use with --output for read-only source folders)')
    args = parser.parse_args(argv)
    sources, seen = [], set()
    failures = 0
    for path in args.paths or [Path.cwd()]:
        if path.is_dir():
            candidates = sorted(p for p in path.iterdir()
                                if p.is_file() and p.suffix.lower() == '.3mf')
        else:
            candidates = [path]
        for candidate in candidates:
            if candidate.resolve() not in seen:
                seen.add(candidate.resolve())
                sources.append(candidate)
    if not sources:
        print('No .3mf files found (directory searches are not recursive).')
        return 0
    total = 0
    for source in sources:
        try:
            if source.suffix.lower() != '.3mf':
                raise ValueError('expected a .3mf file')
            count, moved = organize(source, args.output, copy_only=args.copy)
            total += count
            action = 'copied (original retained)' if args.copy else 'moved'
            print(f'{source}: {action} to {moved}; extracted {count} image(s) to {moved.parent}')
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile,
                NotImplementedError, ElementTree.ParseError, EOFError) as error:
            failures += 1
            print(f'{source}: ERROR: {error}', file=sys.stderr)
    print(f'Extracted {total} image(s) from {len(sources)} archive(s); {failures} failed.')
    return 1 if failures else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('\nCancelled.', file=sys.stderr)
        sys.exit(130)
    except OSError as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
