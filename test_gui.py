import unittest
from pathlib import Path
from image_extractor_gui import parse_drop_uris


class DropTests(unittest.TestCase):
    def test_encoded_paths_multiple_and_duplicates(self):
        import tempfile
        from urllib.parse import urlsplit, urlunsplit
        root = Path(tempfile.gettempdir()).absolute()
        first = root / 'My Dragon#one.3mf'
        second = root / 'other.3MF'
        uri = urlsplit(second.as_uri())
        localhost = urlunsplit((uri.scheme, 'localhost', uri.path, '', ''))
        self.assertEqual(parse_drop_uris(
            '# comment\r\n' + first.as_uri() + '\r\n' + localhost + '\r\n'
            + second.as_uri() + '\r\n'), [first, second])


    def test_invalid_drops(self):
        for value in ('', 'https://example.com/model.3mf',
                      'file://remote/tmp/model.3mf', 'file:///tmp/model.txt',
                      'file:///tmp/%00.3mf'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_drop_uris(value)


class OutboundTests(unittest.TestCase):
    def test_all_exports_and_real_file_uri_payloads(self):
        import tempfile
        import zipfile
        from urllib.parse import unquote, urlsplit
        from extract_3mf_images import organize
        from image_extractor_gui import exported_files, drag_payload, drag_targets, decode_file_uri_path
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / '雪 dragon.3mf'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('a/image.png', b'first png')
                archive.writestr('b/image.png', b'second png')
                archive.writestr('photo.jpg', b'jpeg')
                archive.writestr('texture.webp', b'webp')
            count, moved = organize(source)
            files = exported_files(moved)
            self.assertEqual(len(files), count)
            self.assertEqual(len(files), 4)
            for file in files:
                payload = drag_payload(file, 'text/uri-list').decode().strip()
                self.assertIn('%20', payload)
                self.assertIn('%E9%9B%AA', payload)
                decoded = Path(decode_file_uri_path(urlsplit(payload).path))
                self.assertTrue(decoded.is_file())
                self.assertTrue(decoded.samefile(file))
                self.assertEqual(drag_targets(file), ['text/uri-list'])
                for unsupported in ('image/png', 'image/jpeg', 'image/webp', 'text/plain', 'text/html'):
                    with self.assertRaises(ValueError):
                        drag_payload(file, unsupported)
            files[0].unlink()
            with self.assertRaises(ValueError):
                drag_payload(files[0], 'text/uri-list')


class FileNegotiationTests(unittest.TestCase):
    def test_selection_uses_gtk_uri_conversion_and_reports_failure(self):
        import tempfile
        from unittest.mock import Mock
        from image_extractor_gui import provide_file_drag
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / '雪 space.png'
            image.write_bytes(b'image')
            selection = Mock()
            selection.set_uris.return_value = True
            provide_file_drag(image, selection)
            selection.set_uris.assert_called_once_with([image.as_uri()])
            selection.set.assert_not_called()
            selection.set_text.assert_not_called()
            selection.set_pixbuf.assert_not_called()
            selection.set_uris.return_value = False
            with self.assertRaises(ValueError):
                provide_file_drag(image, selection)
            image.unlink()
            selection.reset_mock()
            with self.assertRaises(ValueError):
                provide_file_drag(image, selection)
            selection.set_uris.assert_not_called()

    def test_native_card_only_offers_file_transfer_targets(self):
        try:
            import gi
            gi.require_version('Gtk', '3.0')
            from gi.repository import Gtk, Gdk
        except (ImportError, ValueError):
            self.skipTest('GTK unavailable')
        if not Gtk.init_check()[0]:
            self.skipTest('No desktop display')
        from image_extractor_gui import configure_file_drag_source
        card = Gtk.EventBox()
        configure_file_drag_source(card, Gdk)
        targets = card.drag_source_get_target_list()
        expected = Gtk.TargetList.new([])
        expected.add_uri_targets(0)
        for name in ('text/uri-list', 'application/vnd.portal.files'):
            atom = Gdk.Atom.intern(name, False)
            self.assertEqual(targets.find(atom)[0], expected.find(atom)[0])
        self.assertTrue(targets.find(Gdk.Atom.intern('text/uri-list', False))[0])
        for name in ('image/png', 'image/jpeg', 'image/webp', 'text/plain', 'text/html',
                     'application/octet-stream'):
            self.assertFalse(targets.find(Gdk.Atom.intern(name, False))[0], name)
        card.destroy()

    @unittest.skipIf(__import__('os').name == 'nt', 'Private selection test requires X11')
    def test_native_uri_selection_roundtrip(self):
        import tempfile
        try:
            import gi
            gi.require_version('Gtk', '3.0')
            from gi.repository import Gtk, Gdk
        except (ImportError, ValueError):
            self.skipTest('GTK unavailable')
        if not Gtk.init_check()[0]:
            self.skipTest('No desktop display')
        from image_extractor_gui import provide_file_drag
        # Private selection: never replace the user's clipboard contents.
        atom = Gdk.Atom.intern('THREEMF_TEST_FILE_SELECTION', False)
        owner = Gtk.Invisible()
        owner.realize()
        Gtk.selection_add_target(owner, atom, Gdk.Atom.intern('text/uri-list', False), 0)
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / '雪 space # image.png'
            image.write_bytes(b'actual exported bytes')
            errors = []
            def requested(widget, selection, info, timestamp):
                try:
                    provide_file_drag(image, selection)
                except Exception as error:
                    errors.append(error)
            owner.connect('selection-get', requested)
            if not Gtk.selection_owner_set(owner, atom, Gdk.CURRENT_TIME):
                owner.destroy()
                self.skipTest('Private selection unavailable on this backend; run with GDK_BACKEND=x11')
            try:
                clipboard = Gtk.Clipboard.get(atom)
                selection = clipboard.wait_for_contents(Gdk.Atom.intern('text/uri-list', False))
                self.assertFalse(errors)
                self.assertIsNotNone(selection)
                self.assertEqual(selection.get_uris(), [image.as_uri()])
                self.assertEqual(selection.get_format(), 8)
            finally:
                Gtk.selection_owner_set(None, atom, Gdk.CURRENT_TIME)
                owner.destroy()


class BrowseLocationTests(unittest.TestCase):
    def test_startup_and_in_app_drop_use_source_parent_then_project(self):
        import tempfile
        from image_extractor_gui import BrowseLocation
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_folder = root / '雪 folder + spaces'
            source_folder.mkdir()
            source = source_folder / 'Art+print.3mf'
            location = BrowseLocation([source])
            self.assertEqual(location.folder, source_folder)
            location = BrowseLocation(default=root)
            self.assertEqual(location.folder, root)
            location.use_file(source)
            self.assertEqual(location.folder, source_folder)
            project = source_folder / source.stem
            project.mkdir()
            location.use_file(project / source.name)
            self.assertEqual(location.folder, project)
            self.assertEqual(BrowseLocation().folder, Path.home())

    @unittest.skipIf(__import__('os').name != 'posix' or __import__('os').geteuid() == 0,
                     'Requires non-root permission enforcement')
    def test_inaccessible_parent_uses_nearest_accessible_ancestor(self):
        import tempfile
        from image_extractor_gui import BrowseLocation
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            blocked = root / 'Blocked'
            blocked.mkdir()
            blocked.chmod(0)
            try:
                self.assertEqual(BrowseLocation([blocked / 'model.3mf']).folder, root)
            finally:
                blocked.chmod(0o755)


class AboutTests(unittest.TestCase):
    def test_about_has_creator_version_license_and_source_link(self):
        from image_extractor_gui import about_metadata
        metadata = about_metadata()
        self.assertEqual(metadata['credit'], 'Created by Creatorpult Games')
        self.assertEqual(metadata['version'], Path(__file__).with_name('VERSION').read_text().strip())
        self.assertIn('Copyright (c) 2026 Creatorpult Games', metadata['license'])
        self.assertIn('permission notice shall be included', metadata['license'])
        self.assertEqual(metadata['website'], 'https://github.com/Creatorpult/3mf-image-manager')
