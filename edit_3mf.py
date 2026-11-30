"""Transactional image editing of OPC/3MF archives; no model rewriting."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from urllib.parse import quote, unquote
from xml.etree import ElementTree as ET
import zipfile

from extract_3mf_images import image_members, safe_name

REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
THUMB = REL + '/metadata/thumbnail'
PRESERVE = REL + '/mustpreserve'


def xml_part(archive, name, namespace, tag):
    if name in archive.namelist():
        return ET.fromstring(archive.read(name))
    return ET.Element(f'{{{namespace}}}{tag}')


def preview_member(archive):
    root = xml_part(archive, '_rels/.rels', REL, 'Relationships')
    for rel in root:
        if rel.get('Type') == THUMB and rel.get('TargetMode') != 'External':
            return unquote(rel.get('Target', '').lstrip('/'))
    return None


def digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
        return result.digest()


def edit_images(source, additions=(), preview=None, convert_preview=None):
    """Add (filename, bytes, MIME) tuples and/or choose an internal preview part.

    convert_preview(data) must return PNG bytes for non-PNG/JPEG selections.
    Returns the pre-edit backup path. Existing image parts are never removed.
    """
    source = Path(source).absolute()
    if source.is_symlink():
        raise ValueError('Refusing to edit a symlink')
    original_hash = digest(source)
    temp = None
    backup = None
    try:
        with zipfile.ZipFile(source) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError('Duplicate archive entry names; editing is ambiguous')
            if archive.testzip() is not None:
                raise ValueError('Archive CRC validation failed')
            members = list(image_members(archive))
            root = xml_part(archive, '_rels/.rels', REL, 'Relationships')
            types = xml_part(archive, '[Content_Types].xml', CT, 'Types')
            added = {}
            used = set(names)
            ids = {r.get('Id') for r in root}

            def relationship(part, kind):
                index = 1
                while f'image-app-{index}' in ids:
                    index += 1
                rid = f'image-app-{index}'
                ids.add(rid)
                ET.SubElement(root, f'{{{REL}}}Relationship',
                              Id=rid, Type=kind, Target='/' + quote(part, safe='/'))

            def add(name, data, mime):
                if not mime.startswith('image/') or not data:
                    raise ValueError('Expected a nonempty image')
                base = 'Metadata/AddedImages/' + safe_name(Path(name).name)
                part = base
                index = 2
                while part in used:
                    part = str(PurePosixPath(base).with_name(f'{PurePosixPath(base).stem}-{index}{PurePosixPath(base).suffix}'))
                    index += 1
                used.add(part)
                added[part] = data
                ET.SubElement(types, f'{{{CT}}}Override',
                              PartName='/' + quote(part, safe='/'), ContentType=mime)
                relationship(part, PRESERVE)
                return part

            first = None
            for name, data, mime in additions:
                part = add(name, data, mime)
                if first is None:
                    first = part
            if not members and first is not None and preview is None:
                preview = first
            if preview is not None:
                valid = {m.filename for m in members} | set(added)
                if preview not in valid:
                    raise ValueError('Preview must be an embedded image')
                data = added.get(preview)
                if data is None:
                    data = archive.read(preview)
                if not (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff')):
                    if convert_preview is None:
                        raise ValueError('Preview requires PNG/JPEG or a PNG converter')
                    data = convert_preview(data)
                    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise ValueError('Preview converter did not return PNG')
                    preview = add('preview.png', data, 'image/png')
                part_name = '/' + quote(preview, safe='/')
                for item in list(types):
                    if unquote(item.get('PartName', '')) == '/' + preview:
                        types.remove(item)
                ET.SubElement(types, f'{{{CT}}}Override', PartName=part_name,
                              ContentType='image/png' if data.startswith(b'\x89PNG') else 'image/jpeg')
                for rel in list(root):
                    if rel.get('Type') == THUMB:
                        root.remove(rel)
                relationship(preview, THUMB)
            if not added and preview is None:
                raise ValueError('No changes requested')
            # Explicit relationship content type is needed when creating .rels.
            if not any(t.get('Extension') == 'rels' for t in types):
                ET.SubElement(types, f'{{{CT}}}Default', Extension='rels',
                              ContentType='application/vnd.openxmlformats-package.relationships+xml')
            replaced = {'_rels/.rels': ET.tostring(root, encoding='utf-8', xml_declaration=True),
                        '[Content_Types].xml': ET.tostring(types, encoding='utf-8', xml_declaration=True)}
            fd, filename = tempfile.mkstemp(prefix='.3mf-edit-', dir=source.parent)
            os.close(fd)
            temp = Path(filename)
            with zipfile.ZipFile(temp, 'w', compression=zipfile.ZIP_DEFLATED) as output:
                output.comment = archive.comment
                for member in archive.infolist():
                    if member.filename not in replaced:
                        with archive.open(member) as inp, output.open(member, 'w') as out:
                            shutil.copyfileobj(inp, out)
                for name, data in {**replaced, **added}.items():
                    output.writestr(name, data)
        with zipfile.ZipFile(temp) as check:
            if check.testzip() is not None:
                raise ValueError('Edited archive failed integrity check')
        index = 1
        while True:
            candidate = source.with_name(source.name + ('.bak' if index == 1 else f'.bak-{index}'))
            try:
                handle = candidate.open('xb')
                backup = candidate
                break
            except FileExistsError:
                index += 1
        with handle, source.open('rb') as inp:
            shutil.copyfileobj(inp, handle)
            handle.flush()
            os.fsync(handle.fileno())
        if digest(backup) != original_hash or digest(source) != original_hash:
            raise ValueError('Archive changed during edit; original was not replaced')
        with temp.open('rb+') as inp:
            os.fsync(inp.fileno())
        shutil.copystat(source, temp)
        os.replace(temp, source)
        temp = None
        return backup
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
