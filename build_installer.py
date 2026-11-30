#!/usr/bin/env python3
"""Build a redistributable archive from an explicit source/asset allowlist."""
import hashlib
from pathlib import Path
import tarfile

from install import FILES


def main():
    source = Path(__file__).resolve().parent
    output = source / 'dist'
    output.mkdir(exist_ok=True)
    archive = output / '3mf-image-manager-linux.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for name in FILES + ['PORTABLE_README.md', 'build_installer.py']:
            def metadata(info):
                info.uid = info.gid = 0
                info.uname = info.gname = ''
                info.mode = 0o755 if info.name.endswith('.sh') else 0o644
                return info
            bundle.add(source / name, arcname='3mf-image-manager/' + name,
                       recursive=False, filter=metadata)
        bundle.add(source / 'PORTABLE_README.md',
                   arcname='3mf-image-manager/README.md', recursive=False, filter=metadata)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + '.sha256').write_text(f'{checksum}  {archive.name}\n')
    print(archive)
    print('SHA256:', checksum)


if __name__ == '__main__':
    main()
