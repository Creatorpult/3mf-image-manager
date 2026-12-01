#!/usr/bin/env python3
"""Linux GTK desktop drop target for the 3MF image extractor."""

import argparse
import mimetypes
import os
from pathlib import Path
import threading
import tempfile
import zipfile
from urllib.parse import unquote, urlsplit

from extract_3mf_images import organize, extract, image_members, ProjectPermissionError, can_allow_parent_writing, allow_parent_writing
from edit_3mf import edit_images, preview_member


def decode_file_uri_path(value, windows=None):
    if windows is None:
        windows = os.name == 'nt'
    if windows:
        from nturl2path import url2pathname
        return url2pathname(value).replace(chr(92), "/")
    return unquote(value, errors='strict')


def parse_drop_uris(data, allow_images=False):
    paths = []
    for line in data.splitlines():
        if not line or line.startswith('#'):
            continue
        uri = urlsplit(line)
        if uri.scheme != 'file' or uri.netloc not in ('', 'localhost'):
            raise ValueError('Drop local files from your file manager.')
        path = Path(decode_file_uri_path(uri.path))
        if not path.is_absolute() or '\x00' in str(path):
            raise ValueError('Invalid dropped file path.')
        if path.suffix.lower() != '.3mf' and not (allow_images and
                (mimetypes.guess_type(path.name)[0] or '').startswith('image/')):
            raise ValueError(f'Expected a .3mf file: {path.name}')
        if path not in paths:
            paths.append(path)
    if not paths:
        raise ValueError('No files were dropped.')
    return paths


def exported_files(moved):
    """The newly created destination contains only its archive and exports."""
    return sorted((p for p in moved.parent.iterdir()
                   if p.is_file() and p.name.casefold() != moved.name.casefold()),
                  key=lambda p: int(p.stem.rsplit('-', 1)[-1]))


def drag_targets(path):
    """Base file target; GTK adds portal file targets when available."""
    return ['text/uri-list']


def file_drag_uris(path):
    path = path.absolute()
    if not path.is_file():
        raise ValueError(f'Exported file no longer exists: {path}')
    return [path.as_uri()]


def drag_payload(path, target):
    """URI serialization for diagnostics; native drags use set_uris below."""
    if target != 'text/uri-list':
        raise ValueError(f'Unsupported drag target: {target}')
    return ('\r\n'.join(file_drag_uris(path)) + '\r\n').encode('utf-8')


def provide_file_drag(path, selection):
    # Do not serialize portal selections ourselves. GTK negotiates the requested
    # URI/portal target, including file access grants for sandboxed destinations.
    if not selection.set_uris(file_drag_uris(path)):
        raise ValueError('GTK could not provide the requested file transfer format')


def configure_file_drag_source(card, Gdk):
    # File managers transfer files, not an image/png clipboard representation.
    # Let GTK register its complete URI target list (including portal support).
    card.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [], Gdk.DragAction.COPY)
    card.drag_source_add_uri_targets()


def add_gallery_card(flow, path, pixbuf, Gtk, Gdk, on_error, member=None, primary=False, on_preview=None):
    card = Gtk.EventBox()
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    content.set_border_width(8)
    card.add(content)
    if pixbuf is not None:
        thumbnail = Gtk.Image.new_from_pixbuf(pixbuf)
    else:
        thumbnail = Gtk.Image.new_from_icon_name('image-x-generic', Gtk.IconSize.DIALOG)
    thumbnail.set_size_request(160, 120)
    content.pack_start(thumbnail, False, False, 0)
    label = Gtk.Label(label=path.name)
    label.set_line_wrap(True)
    label.set_max_width_chars(24)
    content.pack_start(label, False, False, 0)
    if pixbuf is None:
        content.pack_start(Gtk.Label(label='Preview unavailable; file can be dragged'), False, False, 0)
    if member is not None:
        internal_label = Gtk.Label(label=member)
        internal_label.set_line_wrap(True)
        internal_label.set_max_width_chars(26)
        content.pack_start(internal_label, False, False, 0)
    if primary:
        content.pack_start(Gtk.Label(label='PRIMARY PREVIEW'), False, False, 0)
    if on_preview is not None:
        button = Gtk.Button(label='Use as preview')
        button.set_sensitive(not primary)
        button.connect('clicked', lambda *_: on_preview(member))
        content.pack_start(button, False, False, 0)
    card.set_tooltip_text(str(path) + '\nDrag to a folder or a webpage upload area')
    configure_file_drag_source(card, Gdk)

    def provide(widget, context, selection, info, timestamp):
        try:
            provide_file_drag(path, selection)
        except (OSError, ValueError) as error:
            on_error(f'DRAG ERROR: {error}')
    card.connect('drag-data-get', provide)
    if pixbuf is not None:
        card.drag_source_set_icon_pixbuf(pixbuf)
    flow.add(card)
    card.show_all()
    return False


def nearest_accessible_folder(folder):
    folder = Path(folder).absolute()
    while True:
        try:
            if folder.is_dir() and os.access(folder, os.R_OK | os.X_OK):
                return folder
        except OSError:
            pass
        if folder.parent == folder:
            return Path.home()
        folder = folder.parent


class BrowseLocation:
    """Dialog location follows the source/project, independent of launcher cwd."""
    def __init__(self, startup_paths=(), default=None):
        self.folder = nearest_accessible_folder(default or Path.home())
        if startup_paths:
            self.use_file(startup_paths[0])

    def use_file(self, path):
        self.folder = nearest_accessible_folder(Path(path).absolute().parent)


def about_metadata():
    root = Path(__file__).resolve().parent
    return dict(name='3MF Image Manager', version=(root / 'VERSION').read_text().strip(),
                credit='Created by Creatorpult Games',
                ai_disclaimer='AI was used to help create this app. No AI-generated artwork '
                              'was used or created, and the app itself does not use AI.',
                copyright='Copyright (c) 2026 Creatorpult Games',
                website='https://github.com/Creatorpult/3mf-image-manager',
                license=(root / 'LICENSE').read_text(encoding='utf-8'))


def build_window(Gtk, Gdk, GLib, startup_paths=()):
    from gi.repository import GdkPixbuf
    window = Gtk.Window(title='3MF Image Manager')
    window.set_default_size(1000, 800)
    window.set_border_width(16)
    busy = [False]
    current = [None]
    browse = BrowseLocation(startup_paths)
    cache = tempfile.TemporaryDirectory(prefix='3mf-gallery-')
    window.connect('delete-event', lambda *_: busy[0])
    window.connect('destroy', lambda *_: (cache.cleanup(), Gtk.main_quit()))
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    window.add(box)
    box.pack_start(Gtk.Label(label='Drop 3MF files to organize and extract. Drop images to add to the current 3MF.'), False, False, 0)
    toolbar = Gtk.Box(spacing=8)
    box.pack_start(toolbar, False, False, 0)
    organize_button = Gtk.Button(label='Organize 3MF…')
    open_button = Gtk.Button(label='Open existing 3MF…')
    add_button = Gtk.Button(label='Add images…')
    for button in (organize_button, open_button, add_button):
        toolbar.pack_start(button, False, False, 0)
    about_button = Gtk.Button(label='About')
    toolbar.pack_end(about_button, False, False, 0)

    def show_about(button):
        metadata = about_metadata()
        dialog = Gtk.AboutDialog(transient_for=window, modal=True)
        dialog.set_program_name(metadata['name'])
        dialog.set_version(metadata['version'])
        dialog.set_comments(metadata['credit'] + '\n\nAI Disclaimer\n' + metadata['ai_disclaimer'])
        dialog.set_authors(['Creatorpult Games'])
        dialog.set_copyright(metadata['copyright'])
        dialog.set_website(metadata['website'])
        dialog.set_website_label('Source code and downloads')
        dialog.set_license(metadata['license'])
        dialog.set_wrap_license(True)
        try:
            logo = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                str(Path(__file__).with_name('app-icon.ico')), 96, 96, True)
            dialog.set_logo(logo)
        except Exception:
            pass
        dialog.run()
        dialog.destroy()
    about_button.connect('clicked', show_about)
    selector = Gtk.ComboBoxText()
    box.pack_start(selector, False, False, 0)
    archives = []
    location = Gtk.Label(label='Current 3MF: none. Open or drop a 3MF first.')
    location.set_line_wrap(True)
    location.set_selectable(True)
    box.pack_start(location, False, False, 0)
    box.pack_start(Gtk.Label(label='One standard package preview. Slicer-specific covers are preserved. Drag thumbnails out to copy files.'), False, False, 0)
    status = Gtk.Label(label='Ready')
    box.pack_start(status, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    gallery = Gtk.FlowBox()
    gallery.set_selection_mode(Gtk.SelectionMode.NONE)
    gallery.set_max_children_per_line(5)
    scroll.add(gallery)
    box.pack_start(scroll, True, True, 0)
    log = Gtk.TextView(editable=False, cursor_visible=False)
    log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    logs = Gtk.ScrolledWindow()
    logs.set_size_request(-1, 110)
    logs.add(log)
    box.pack_start(logs, False, True, 0)

    def append(message):
        buffer = log.get_buffer()
        buffer.insert(buffer.get_end_iter(), message + '\n\n')
        return False

    def png_bytes(data):
        loader = GdkPixbuf.PixbufLoader.new()
        loader.write(data)
        loader.close()
        return bytes(loader.get_pixbuf().save_to_bufferv('png', [], [])[1])

    def snapshot(path):
        destination = Path(tempfile.mkdtemp(dir=cache.name))
        extract(path, destination)
        with zipfile.ZipFile(path) as archive:
            members = list(image_members(archive))
            primary = preview_member(archive)
        files = exported_files_in(destination)
        cards = []
        for file, member in zip(files, members):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(file), 160, 120, True)
            except Exception:
                pixbuf = None
            cards.append((file, pixbuf, member.filename, member.filename == primary))
        return path, cards

    def exported_files_in(directory):
        return sorted(directory.iterdir(), key=lambda p: int(p.stem.rsplit('-', 1)[-1]))

    def display(result):
        path, cards = result
        if path not in archives:
            archives.append(path)
            selector.append_text(str(path))
        current[0] = path
        browse.use_file(path)
        selector.handler_block(select_handler)
        selector.set_active(archives.index(path))
        selector.handler_unblock(select_handler)
        location.set_text('Current 3MF: ' + str(path))
        for child in gallery.get_children():
            gallery.remove(child)
        for file, pixbuf, member, primary in cards:
            add_gallery_card(gallery, file, pixbuf, Gtk, Gdk, append,
                             member, primary, use_preview)
        return False

    def finish():
        busy[0] = False
        for widget in (organize_button, open_button, add_button, selector):
            widget.set_sensitive(True)
        status.set_text('Finished. Results below.')
        return False

    def run(work, after=None):
        if busy[0]:
            append('Please wait for the current operation.')
            return False
        busy[0] = True
        for widget in (organize_button, open_button, add_button, selector):
            widget.set_sensitive(False)
        status.set_text('Processing… Leave this window open.')
        def worker():
            try:
                work()
            except Exception as error:
                GLib.idle_add(append, 'ERROR: ' + str(error))
            finally:
                GLib.idle_add(finish)
                if after is not None:
                    GLib.idle_add(after)
        threading.Thread(target=worker, daemon=False).start()
        return True

    def load(path):
        if not busy[0]:
            browse.use_file(path)
        def work():
            GLib.idle_add(display, snapshot(path))
        return run(work)

    def selected(combo):
        index = combo.get_active()
        if index >= 0:
            load(archives[index])
    select_handler = selector.connect('changed', selected)

    def use_preview(member):
        if current[0] is None:
            return
        path = current[0]
        def work():
            backup = edit_images(path, preview=member, convert_preview=png_bytes)
            GLib.idle_add(append, f'Preview updated: {path}\nBackup: {backup}')
            GLib.idle_add(display, snapshot(path))
        run(work)

    def add_images(paths):
        if current[0] is None:
            append('Open a current 3MF before adding images.')
            return False
        path = current[0]
        def work():
            additions = []
            for file in paths:
                data = file.read_bytes()
                # Decode first, so corrupt or disguised image files cannot be added.
                loader = GdkPixbuf.PixbufLoader.new()
                loader.write(data)
                loader.close()
                mime = loader.get_format().get_mime_types()[0]
                additions.append((file.name, data, mime))
            backup = edit_images(path, additions, convert_preview=png_bytes)
            GLib.idle_add(append, f'Added {len(additions)} image(s): {path}\nBackup: {backup}')
            GLib.idle_add(display, snapshot(path))
        return run(work)

    def recover_permissions(failures, allow_permission_change=True):
        if not failures:
            return False
        source = failures[0]
        if allow_permission_change and can_allow_parent_writing(source):
            permission = Gtk.MessageDialog(
                transient_for=window, modal=True, message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.NONE, text='Allow writing to this folder?')
            permission.format_secondary_text(
                str(source.absolute().parent) + '\n\n'
                'You own this folder, but owner-write permission is disabled. '
                'Allowing writing adds only owner-write to this one folder, then retries '
                'creating the project and moving the 3MF. No recursive changes, group '
                'or public write access, or administrator privileges are used.')
            permission.add_buttons('Cancel', Gtk.ResponseType.CANCEL,
                                   'Choose another folder…', Gtk.ResponseType.NO,
                                   'Allow writing to this folder', Gtk.ResponseType.YES)
            response = permission.run()
            permission.destroy()
            if response == Gtk.ResponseType.CANCEL or response == Gtk.ResponseType.DELETE_EVENT:
                append('Permission change cancelled. Original files remain in place.')
                return False
            if response == Gtk.ResponseType.YES:
                try:
                    parent = allow_parent_writing(source)
                    append(f'Allowed owner-write on this folder only: {parent}')
                    organize_files(failures)
                    return False
                except OSError as error:
                    append(f'Could not allow folder writing: {error}. You can copy elsewhere.')
        dialog = Gtk.FileChooserDialog(title='Choose writable project folder — COPY originals',
                                       parent=window, action=Gtk.FileChooserAction.SELECT_FOLDER)
        browse.use_file(failures[0])
        dialog.set_current_folder(str(browse.folder))
        dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL,
                           'Copy projects here', Gtk.ResponseType.OK)
        explanation = Gtk.Label(label=(
            f'{len(failures)} file(s) could not be organized because of permissions.\n'
            'Choose a writable parent folder for new project folders.\n'
            'The 3MF will be COPIED; the original stays in its current location.\n\n'
            + str(failures[0])))
        explanation.set_line_wrap(True)
        explanation.set_max_width_chars(80)
        dialog.set_extra_widget(explanation)
        explanation.show()
        response = dialog.run()
        folder = dialog.get_filename()
        dialog.destroy()
        if response == Gtk.ResponseType.OK and folder:
            organize_files(failures, Path(folder), copy_only=True)
        else:
            append('Copy recovery cancelled. Original files remain in place.')
        return False

    def organize_files(paths, output_root=None, copy_only=False):
        if paths and not busy[0]:
            browse.use_file(paths[0])
        failures = []
        def work():
            for path in paths:
                try:
                    count, moved = organize(path, output_root, copy_only=copy_only)
                    action = 'COPIED — original retained' if copy_only else 'Moved'
                    GLib.idle_add(append, f'{action}: {moved}\nSource: {path}\nExported {count} image(s) to {moved.parent}')
                    GLib.idle_add(display, snapshot(moved))
                except ProjectPermissionError as error:
                    failures.append(path)
                    GLib.idle_add(append, f'PERMISSION ERROR: {path}\n{error}')
                except Exception as error:
                    GLib.idle_add(append, f'ERROR: {path}\n{error}')
        return run(work, lambda: recover_permissions(failures, output_root is None and not copy_only))

    def dropped(widget, context, x, y, data, info, timestamp):
        accepted = False
        try:
            paths = parse_drop_uris('\n'.join(data.get_uris() or []), allow_images=True)
            if all(p.suffix.lower() == '.3mf' for p in paths):
                accepted = organize_files(paths)
            elif all(p.suffix.lower() != '.3mf' for p in paths):
                accepted = add_images(paths)
            else:
                raise ValueError('Drop 3MF files and images separately.')
        except Exception as error:
            append('ERROR: ' + str(error))
        context.finish(accepted, False, timestamp)
    window.drag_dest_set(Gtk.DestDefaults.ALL,
                         [Gtk.TargetEntry.new('text/uri-list', 0, 0)], Gdk.DragAction.COPY)
    window.connect('drag-data-received', dropped)

    def chooser(mode):
        dialog = Gtk.FileChooserDialog(title='Select images' if mode == 'add' else 'Select 3MF',
                                       parent=window, action=Gtk.FileChooserAction.OPEN)
        dialog.set_current_folder(str(browse.folder))
        dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Select', Gtk.ResponseType.OK)
        dialog.set_select_multiple(mode != 'open')
        file_filter = Gtk.FileFilter()
        if mode == 'add':
            file_filter.set_name('Images')
            file_filter.add_pixbuf_formats()
        else:
            file_filter.set_name('3MF')
            file_filter.add_pattern('*.[3][mM][fF]')
        dialog.add_filter(file_filter)
        response = dialog.run()
        paths = [Path(name) for name in dialog.get_filenames()]
        dialog.destroy()
        if response == Gtk.ResponseType.OK and paths:
            if mode == 'add': add_images(paths)
            elif mode == 'open': load(paths[0])
            else: organize_files(paths)
    organize_button.connect('clicked', lambda *_: chooser('organize'))
    open_button.connect('clicked', lambda *_: chooser('open'))
    add_button.connect('clicked', lambda *_: chooser('add'))
    window.show_all()
    if startup_paths:
        def start_once():
            organize_files(list(dict.fromkeys(path.absolute() for path in startup_paths)))
            return False
        GLib.idle_add(start_once)
    return window


def main(argv=None):
    parser = argparse.ArgumentParser(description='View, organize and edit images in 3MF archives.')
    parser.add_argument('files', nargs='*', type=Path,
                        help='3MF files to organize on startup (for desktop icon drops)')
    args = parser.parse_args(argv)
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import Gtk, Gdk, GLib
    except (ImportError, ValueError) as error:
        raise SystemExit('GTK 3 and PyGObject are required. See README.md.\n' + str(error))
    if not Gtk.init_check()[0]:
        raise SystemExit('No graphical display available. Run in your desktop session.')
    build_window(Gtk, Gdk, GLib, args.files)
    Gtk.main()


if __name__ == '__main__':
    main()
