import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from extract_3mf_images import extract, main, organize


class ExtractionTests(unittest.TestCase):
    def test_multiple_archives_collisions_and_original_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'part.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('Metadata/preview.png', b'first image')
                archive.writestr('Textures/preview.png', b'second image')
                archive.writestr('../../escape.png', b'third image')
                archive.writestr('3D/model.model', b'model')
            with zipfile.ZipFile(root / 'other.3MF', 'w') as archive:
                archive.writestr('preview.JPG', b'other image')
            original = source.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(root)]), 0)
            self.assertEqual((root / 'part/part-1.png').read_bytes(), b'first image')
            self.assertEqual((root / 'part/part-2.png').read_bytes(), b'second image')
            self.assertEqual((root / 'part/part-3.png').read_bytes(), b'third image')
            self.assertFalse((root / 'escape.png').exists())
            self.assertFalse(source.exists())
            self.assertTrue((root / 'other/other-1.JPG').exists())
            self.assertEqual((root / 'part/part.3mf').read_bytes(), original)

    def test_occupied_destinations_leave_original_unchanged(self):
        for occupied_folder in (True, False):
            with self.subTest(folder=occupied_folder), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                source = root / 'dragon.3mf'
                with zipfile.ZipFile(source, 'w') as archive:
                    archive.writestr('preview.png', b'image')
                original = source.read_bytes()
                occupied = root / 'dragon'
                if occupied_folder:
                    occupied.mkdir()
                    (occupied / 'dragon.3mf').write_bytes(b'existing archive')
                else:
                    occupied.write_bytes(b'existing file')
                with self.assertRaises(FileExistsError):
                    organize(source)
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual((occupied / 'dragon.3mf').read_bytes() if occupied_folder
                                 else occupied.read_bytes(),
                                 b'existing archive' if occupied_folder else b'existing file')

    def test_extraction_failure_preserves_source(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dragon.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('image.png', b'image')
            original = source.read_bytes()
            with patch('extract_3mf_images.extract', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    organize(source)
            self.assertEqual(source.read_bytes(), original)
            self.assertFalse((source.parent / 'dragon').exists())

    def test_mime_detection_and_no_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'mime.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('[Content_Types].xml',
                    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                    '<Default Extension="dat" ContentType="image/png"/>'
                    '<Override PartName="/photo.blob" ContentType="image/jpeg"/></Types>')
                archive.writestr('texture.dat', b'png bytes')
                archive.writestr('photo.blob', b'jpeg bytes')
            count, destination = extract(source, root / 'output')
            self.assertEqual(count, 2)
            self.assertEqual((destination / 'mime-1.dat').read_bytes(), b'png bytes')
            empty = root / 'empty.3mf'
            with zipfile.ZipFile(empty, 'w') as archive:
                archive.writestr('3D/model.model', b'model')
            self.assertEqual(extract(empty, root), (0, None))
            self.assertFalse((root / 'empty-1.png').exists())

    def test_corruption_continues_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'broken.3mf').write_bytes(b'not a zip')
            damaged = root / 'damaged.3mf'
            with zipfile.ZipFile(damaged, 'w', compression=zipfile.ZIP_STORED) as archive:
                archive.writestr('first.png', b'valid')
                archive.writestr('second.png', b'CORRUPT_ME')
            damaged.write_bytes(damaged.read_bytes().replace(b'CORRUPT_ME', b'DAMAGED_ME'))
            with zipfile.ZipFile(root / 'good.3mf', 'w') as archive:
                archive.writestr('image.png', b'good')
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(main([str(root)]), 1)
            self.assertIn('broken.3mf: ERROR', errors.getvalue())
            self.assertIn('damaged.3mf: ERROR', errors.getvalue())
            self.assertFalse((root / 'damaged').exists())
            self.assertTrue(damaged.exists())
            self.assertEqual((root / 'broken.3mf').read_bytes(), b'not a zip')
            self.assertEqual((root / 'good/good-1.png').read_bytes(), b'good')


if __name__ == '__main__':
    unittest.main()


class PermissionRecoveryTests(unittest.TestCase):
    @unittest.skipIf(__import__('os').name != 'posix' or __import__('os').geteuid() == 0,
                     'Requires real non-root POSIX permission enforcement')
    def test_real_nonwritable_parent_then_copy_recovery(self):
        from extract_3mf_images import ProjectPermissionError
        import os
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            restricted = root / 'Read Only'
            restricted.mkdir()
            source = restricted / 'Model+Art.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('preview.png', b'image')
            original = source.read_bytes()
            restricted.chmod(0o555)
            try:
                self.assertFalse(os.access(restricted, os.W_OK))
                with self.assertRaises(ProjectPermissionError) as failure:
                    organize(source)
                self.assertIn('Original retained', str(failure.exception))
                self.assertFalse((restricted / source.stem).exists())
                output = root / 'Writable Projects'
                count, copied = organize(source, output, copy_only=True)
                self.assertEqual(count, 1)
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(copied.read_bytes(), original)
                self.assertEqual(copied.parent.name, 'Model+Art')
                self.assertEqual((copied.parent / 'Model+Art-1.png').read_bytes(), b'image')
                self.assertEqual(restricted.stat().st_mode & 0o777, 0o555)
                with self.assertRaises(FileExistsError):
                    organize(source, output, copy_only=True)
                self.assertEqual(copied.read_bytes(), original)
            finally:
                restricted.chmod(0o755)

    @unittest.skipIf(__import__('os').name != 'posix' or __import__('os').geteuid() == 0,
                     'Requires real non-root POSIX permission enforcement')
    def test_unlink_permission_failure_rolls_back_before_copy_retry(self):
        from extract_3mf_images import ProjectPermissionError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            restricted = root / 'Read Only'
            restricted.mkdir()
            source = restricted / 'model.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('preview.png', b'image')
            original = source.read_bytes()
            restricted.chmod(0o555)
            try:
                output = root / 'Writable'
                with self.assertRaises(ProjectPermissionError):
                    organize(source, output)
                self.assertEqual(source.read_bytes(), original)
                self.assertFalse((output / 'model').exists())
                count, copied = organize(source, output, copy_only=True)
                self.assertEqual(copied.read_bytes(), original)
                self.assertEqual(count, 1)
            finally:
                restricted.chmod(0o755)


@unittest.skipIf(__import__('os').name != 'posix' or __import__('os').geteuid() == 0,
                 'Requires real non-root ownership and permission enforcement')
class OwnerWriteTests(unittest.TestCase):
    def test_only_owner_write_changes_then_workflow_preserves_archive(self):
        from extract_3mf_images import allow_parent_writing, can_allow_parent_writing
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parent = root / 'Owned'
            parent.mkdir()
            sibling = root / 'Unchanged'
            sibling.mkdir()
            source = parent / 'Model+Art.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('preview.png', b'image')
            original = source.read_bytes()
            parent.chmod(0o550)
            sibling.chmod(0o555)
            try:
                self.assertTrue(can_allow_parent_writing(source))
                allow_parent_writing(source)
                self.assertEqual(parent.stat().st_mode & 0o7777, 0o750)
                self.assertEqual(sibling.stat().st_mode & 0o7777, 0o555)
                self.assertEqual(source.stat().st_mode & 0o777, 0o644)
                count, moved = organize(source)
                self.assertFalse(source.exists())
                self.assertEqual(moved.read_bytes(), original)
                self.assertEqual(count, 1)
            finally:
                parent.chmod(0o750)
                sibling.chmod(0o755)

    def test_foreign_owner_recheck_never_changes_mode(self):
        import os
        from types import SimpleNamespace
        from extract_3mf_images import allow_parent_writing
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp) / 'Owned'
            parent.mkdir()
            parent.chmod(0o555)
            try:
                with patch('extract_3mf_images.os.fstat', return_value=SimpleNamespace(
                        st_uid=os.geteuid()+1, st_mode=parent.stat().st_mode)), \
                     patch('extract_3mf_images.os.fchmod') as change:
                    with self.assertRaises(PermissionError):
                        allow_parent_writing(parent / 'model.3mf')
                    change.assert_not_called()
                self.assertEqual(parent.stat().st_mode & 0o777, 0o555)
            finally:
                parent.chmod(0o755)

    def test_symlink_parent_not_eligible(self):
        from extract_3mf_images import allow_parent_writing, can_allow_parent_writing
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            actual = root / 'Actual'
            actual.mkdir()
            actual.chmod(0o555)
            link = root / 'Link'
            link.symlink_to(actual, target_is_directory=True)
            try:
                self.assertFalse(can_allow_parent_writing(link / 'model.3mf'))
                with self.assertRaises(PermissionError):
                    allow_parent_writing(link / 'model.3mf')
                self.assertEqual(actual.stat().st_mode & 0o777, 0o555)
            finally:
                actual.chmod(0o755)
