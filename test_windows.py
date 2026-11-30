import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from image_extractor_gui import decode_file_uri_path


class WindowsPathTests(unittest.TestCase):
    def test_drive_uri_decoding_preserves_plus_spaces_unicode(self):
        result = decode_file_uri_path('///C:/Models/My%20Art%2B%E9%9B%AA.3mf', windows=True)
        self.assertEqual(PureWindowsPath(result), PureWindowsPath('C:/Models/My Art+雪.3mf'))
        result = decode_file_uri_path('/D:/Models/A+B.3mf', windows=True)
        self.assertEqual(PureWindowsPath(result), PureWindowsPath('D:/Models/A+B.3mf'))

    def test_windows_launcher_preserves_file_arguments(self):
        import windows_launcher
        args = ['C:\\Models\\Art+雪 space.3mf', 'D:\\Models\\other.3mf']
        with patch('image_extractor_gui.main') as gui:
            windows_launcher.main(args)
            gui.assert_called_once_with(args)

    def test_icon_is_png_backed_ico(self):
        import struct
        data = Path(__file__).with_name('app-icon.ico').read_bytes()
        self.assertEqual(struct.unpack('<HHH', data[:6]), (0, 1, 1))
        size, offset = struct.unpack('<II', data[14:22])
        self.assertEqual(data[offset:offset+8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(len(data) - offset, size)

    @unittest.skipUnless(os.name == 'nt', 'Windows platform check')
    def test_windows_never_offers_posix_permission_change(self):
        from extract_3mf_images import can_allow_parent_writing
        self.assertFalse(can_allow_parent_writing(Path.home() / 'model.3mf'))


@unittest.skipUnless(os.name == 'nt', 'Native Windows install/shortcut test')
class WindowsInstallerTests(unittest.TestCase):
    def test_install_shortcuts_arguments_and_uninstall(self):
        try:
            import gi
            gi.require_version('Gtk', '3.0')
        except (ImportError, ValueError):
            self.skipTest('MSYS2 GTK runtime required')
        with tempfile.TemporaryDirectory(prefix='3mf Windows test ') as temp:
            base = Path(temp)
            root = base / 'App + 雪 space'
            desktop = base / 'Desktop'
            menu = base / 'Start Menu'
            command = [sys.executable, str(Path(__file__).with_name('install_windows.py')),
                       '--prefix', str(root), '--desktop-dir', str(desktop),
                       '--start-menu-dir', str(menu)]
            subprocess.run(command, check=True)
            for folder in (desktop, menu):
                link = folder / '3MF Image Manager.lnk'
                self.assertTrue(link.is_file())
                # Pass data as argv, never interpolate paths into PowerShell code.
                inspector = base / 'inspect.ps1'
                inspector.write_text('param($Link)\n[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n'
                    '$s=(New-Object -ComObject WScript.Shell).CreateShortcut($Link)\n'
                    '@{target=$s.TargetPath;arguments=$s.Arguments;icon=$s.IconLocation} | ConvertTo-Json\n')
                import json
                raw = subprocess.check_output(['powershell.exe', '-NoProfile', '-File',
                                               str(inspector), str(link)], encoding='utf-8-sig')
                info = json.loads(raw)
                self.assertIn('python', info['target'].lower())
                self.assertEqual(info['arguments'], subprocess.list2cmdline([str(root / 'windows_launcher.py')]))
                self.assertIn('app-icon.ico', info['icon'])
            # The same source runtime can execute the uninstaller after removal.
            subprocess.run([sys.executable, str(root / 'uninstall.py')], check=True)
            self.assertFalse(root.exists())
            self.assertFalse((desktop / '3MF Image Manager.lnk').exists())
            self.assertFalse((menu / '3MF Image Manager.lnk').exists())
