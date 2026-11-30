"""Run the GTK app using MSYS2's native Windows Python/GTK runtime."""
import os
from pathlib import Path
import sys


def main(argv=None):
    runtime = Path(sys.executable).parent
    os.environ['PATH'] = str(runtime) + os.pathsep + os.environ.get('PATH', '')
    dll_directory = None
    if os.name == 'nt' and hasattr(os, 'add_dll_directory'):
        dll_directory = os.add_dll_directory(str(runtime))
    try:
        from image_extractor_gui import main as gui_main
        gui_main(sys.argv[1:] if argv is None else argv)
    finally:
        if dll_directory is not None:
            dll_directory.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        if os.name == 'nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(error) + '\nSee WINDOWS.md for runtime setup.',
                                           '3MF Image Manager could not start', 0x10)
        raise
