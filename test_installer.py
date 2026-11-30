import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from install import desktop_text


@unittest.skipUnless(os.name == 'posix', 'Linux desktop installer tests')
class InstallerTests(unittest.TestCase):
    def test_isolated_install_validate_and_uninstall_preserves_other_files(self):
        try:
            import gi
            gi.require_version('Gtk', '3.0')
        except (ImportError, ValueError):
            self.skipTest('GTK dependencies unavailable')
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / 'Other User Home'
            home.mkdir()
            data = home / 'Custom Data'
            desktop = home / 'Custom Desktop'
            root = data / 'App with spaces 雪'
            env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(data),
                       XDG_CONFIG_HOME=str(home / 'Config'))
            (home / 'Config').mkdir()
            previous = data / 'applications/previous-3mf-viewer.desktop'
            previous.parent.mkdir(parents=True)
            previous.write_text('[Desktop Entry]\nType=Application\nName=Previous viewer\n'
                                'Exec=/bin/true %F\nMimeType=model/3mf;\n')
            if shutil.which('xdg-mime'):
                subprocess.run(['xdg-mime', 'default', previous.name, 'model/3mf'], env=env, check=True)
            command = [sys.executable, str(Path(__file__).with_name('install.py')),
                       '--prefix', str(root), '--desktop-dir', str(desktop)]
            result = subprocess.run(command, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            if shutil.which('xdg-mime'):
                actual = subprocess.check_output(['xdg-mime', 'query', 'default', 'model/3mf'], env=env, text=True).strip()
                self.assertEqual(actual, previous.name)
            for shortcut in (desktop / '3mf-image-manager.desktop',
                             data / 'applications/3mf-image-manager.desktop'):
                self.assertTrue(os.access(shortcut, os.X_OK))
                self.assertIn(str(root), shortcut.read_text())
                if shutil.which('desktop-file-validate'):
                    valid = subprocess.run(['desktop-file-validate', str(shortcut)], capture_output=True, text=True)
                    self.assertEqual(valid.returncode, 0, valid.stderr + valid.stdout)
            self.assertTrue((root / 'app-icon.svg').is_file())
            self.assertTrue(os.access(root / 'launch.sh', os.X_OK))
            repeated = subprocess.run(command, env=env, capture_output=True)
            self.assertNotEqual(repeated.returncode, 0)
            other = root / 'keep-user-file.txt'
            other.write_text('keep me')
            removed = subprocess.run([sys.executable, str(root / 'uninstall.py')], env=env,
                                     capture_output=True, text=True)
            self.assertEqual(removed.returncode, 0, removed.stderr)
            self.assertEqual(other.read_text(), 'keep me')
            self.assertEqual(list(root.iterdir()), [other])
            self.assertFalse((desktop / '3mf-image-manager.desktop').exists())
            self.assertFalse((data / 'applications/3mf-image-manager.desktop').exists())
            clean_root = data / 'Clean Install'
            command[command.index('--prefix') + 1] = str(clean_root)
            clean = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(clean.returncode, 0, clean.stderr)
            clean_removed = subprocess.run([sys.executable, str(clean_root / 'uninstall.py')],
                                           env=env, capture_output=True, text=True)
            self.assertEqual(clean_removed.returncode, 0, clean_removed.stderr)
            self.assertFalse(clean_root.exists())

    def test_exec_quoting_with_native_desktop_parser(self):
        try:
            import gi
            from gi.repository import Gio
            if not hasattr(Gio, 'DesktopAppInfo'):
                self.skipTest('Gio DesktopAppInfo unavailable')
        except ImportError:
            self.skipTest('Gio unavailable')
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / 'space 雪 $literal `literal` "quote" back\\slash 100%'
            folder.mkdir()
            launcher = folder / 'launch.sh'
            marker = Path(temp) / 'launched'
            launcher.write_text("#!/bin/sh\nprintf '%s\\0' \"$0\" \"$@\" > \"$THREEMF_TEST_MARKER\"\n")
            launcher.chmod(0o755)
            desktop = Path(temp) / 'test.desktop'
            desktop.write_text(desktop_text(launcher, folder / 'icon.svg'))
            old = os.environ.get('THREEMF_TEST_MARKER')
            os.environ['THREEMF_TEST_MARKER'] = str(marker)
            try:
                app = Gio.DesktopAppInfo.new_from_filename(str(desktop))
                self.assertIsNotNone(app)
                self.assertTrue(app.launch([], None))
                until = time.monotonic() + 5
                while not marker.exists() and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertEqual(marker.read_bytes().split(b'\0')[:-1], [os.fsencode(launcher)])
                marker.unlink()
                files = [Path(temp) / 'Model+Art.3mf',
                         Path(temp) / '雪 space $literal `literal` 100%.3mf']
                for file in files:
                    file.write_bytes(b'test archive placeholder')
                self.assertTrue(app.supports_files())
                self.assertTrue(app.launch([Gio.File.new_for_path(str(file)) for file in files], None))
                until = time.monotonic() + 5
                while not marker.exists() and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertEqual(marker.read_bytes().split(b'\0')[:-1],
                                 [os.fsencode(launcher), *(os.fsencode(file) for file in files)])
            finally:
                if old is None:
                    os.environ.pop('THREEMF_TEST_MARKER', None)
                else:
                    os.environ['THREEMF_TEST_MARKER'] = old


@unittest.skipUnless(os.name == 'posix', 'POSIX shell launcher tests')
class LauncherTests(unittest.TestCase):
    def test_shell_launcher_forwards_arguments_exactly(self):
        import json
        with tempfile.TemporaryDirectory(prefix='3mf launcher 雪 ') as temp:
            folder = Path(temp)
            shutil.copy2(Path(__file__).with_name('launch.sh'), folder / 'launch.sh')
            (folder / 'image_extractor_gui.py').write_text(
                'import sys,os,json\n'
                'open(os.environ["THREEMF_ARGV_TEST"],"w").write(json.dumps(sys.argv[1:]))\n')
            marker = folder / 'argv.json'
            env = dict(os.environ, THREEMF_ARGV_TEST=str(marker))
            for args in ([], ['/tmp/Model+Art.3mf', '/tmp/雪 space $cash `literal`.3mf']):
                subprocess.run([str(folder / 'launch.sh'), *args], env=env, check=True)
                self.assertEqual(json.loads(marker.read_text()), args)
