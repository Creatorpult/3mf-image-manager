import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from edit_3mf import edit_images, preview_member, THUMB, REL
from extract_3mf_images import extract, image_members

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7XcAAAAASUVORK5CYII=')


class EditTests(unittest.TestCase):
    def fixture(self, path, image=False, thumbnail=False):
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('3D/model.model', b'unchanged model data')
            archive.writestr('Metadata/slicer.config', b'unchanged slicer data')
            archive.comment = b'comment'
            if image:
                archive.writestr('old.png', PNG)
            if thumbnail:
                archive.writestr('_rels/.rels',
                    f'<Relationships xmlns="{REL}"><Relationship Id="x" '
                    f'Type="{THUMB}" Target="/old.png"/></Relationships>')

    def test_first_image_preview_and_duplicate_names(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'model.3mf'
            self.fixture(path)
            original = path.read_bytes()
            backup = edit_images(path, [('snow image.png', PNG, 'image/png'),
                                        ('snow image.png', PNG, 'image/png')])
            self.assertEqual(backup.read_bytes(), original)
            with zipfile.ZipFile(path) as archive:
                images = list(image_members(archive))
                self.assertEqual(len(images), 2)
                self.assertNotEqual(images[0].filename, images[1].filename)
                self.assertEqual(preview_member(archive), images[0].filename)
                self.assertEqual(archive.read('3D/model.model'), b'unchanged model data')
                self.assertEqual(archive.read('Metadata/slicer.config'), b'unchanged slicer data')
                self.assertEqual(archive.comment, b'comment')
                self.assertIsNone(archive.testzip())
            count, _ = extract(path, Path(temp) / 'out')
            self.assertEqual(count, 2)

    def test_extra_default_and_deliberate_replacement_preserves_old(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'model.3mf'
            self.fixture(path, image=True, thumbnail=True)
            edit_images(path, [('new.png', PNG, 'image/png')])
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(preview_member(archive), 'old.png')
                new = [m.filename for m in image_members(archive) if m.filename != 'old.png'][0]
            backup = edit_images(path, preview=new)
            self.assertTrue(backup.name.endswith('.bak-2'))
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(preview_member(archive), new)
                self.assertEqual(archive.read('old.png'), PNG)
                self.assertEqual(len(list(image_members(archive))), 2)

    def test_images_without_preview_add_as_extras(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'model.3mf'
            self.fixture(path, image=True)
            edit_images(path, [('extra.png', PNG, 'image/png')])
            with zipfile.ZipFile(path) as archive:
                self.assertIsNone(preview_member(archive))

    def test_non_png_preview_conversion_and_failure_safety(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'model.3mf'
            self.fixture(path)
            original = path.read_bytes()
            with self.assertRaises(ValueError):
                edit_images(path, [('photo.webp', b'webp', 'image/webp')])
            self.assertEqual(path.read_bytes(), original)
            edit_images(path, [('photo.webp', b'webp', 'image/webp')],
                        convert_preview=lambda data: PNG)
            with zipfile.ZipFile(path) as archive:
                self.assertTrue(preview_member(archive).endswith('preview.png'))
                self.assertEqual(len(list(image_members(archive))), 2)
            before = path.read_bytes()
            with patch('edit_3mf.os.replace', side_effect=OSError('write failed')):
                with self.assertRaises(OSError):
                    edit_images(path, [('more.png', PNG, 'image/png')])
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(list(Path(temp).glob('.3mf-edit-*')))
