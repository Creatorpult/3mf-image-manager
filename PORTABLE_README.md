# 3MF Image Manager

**Created by [Creatorpult Games](https://github.com/Creatorpult).**

A small Linux desktop app (with experimental Windows support) for extracting, viewing, adding, and selecting preview
images embedded in `.3mf` files. Includes a dependency-free Python command-line
extractor. It extracts existing images; it does not render 3D models.

## AI Disclaimer

AI was used to help create this app. No AI-generated artwork was used or created, and the app itself does not use AI.

## Windows: experimental source only

**No native Windows executable or installer has been built, and no manual Windows
testing has been performed.** The repository includes Windows development code
and helper scripts for others to adapt. There is no Windows installer download.
The code expects MSYS2 UCRT64 Python/GTK; see [WINDOWS.md](WINDOWS.md).

Automated Windows CI attempts exercised core operations and found Unicode shortcut
argument corruption. A Unicode Shell Link API change is included, but its complete
Windows installation path remains unverified. These attempts are not a Windows
release certification. Windows checks are available as a separate, manually
triggered experimental workflow; Linux CI remains the release check.

## Download and install on Linux

Download **3mf-image-manager-linux.tar.gz** from the
[latest release](https://github.com/Creatorpult/3mf-image-manager/releases/latest),
extract it, open a terminal in the extracted directory, and run:

```sh
./install.sh
```

The installer works per user without root or network downloads. It adds an
application-menu entry and a desktop shortcut where supported. Existing install
folders and shortcuts are refused rather than overwritten.

**Requirements:** Python 3.8+, PyGObject, GTK 3, and GdkPixbuf. This archive includes
the app's source and assets, not a bundled Python/GTK runtime. Install missing
system dependencies first:

```sh
# Debian / Ubuntu
sudo apt install python3 python3-gi gir1.2-gtk-3.0

# Fedora
sudo dnf install python3 python3-gobject gtk3

# Arch Linux
sudo pacman -S python python-gobject gtk3
```

Use the system Python that has PyGObject installed. Optional image formats may
require your distribution's additional GdkPixbuf loaders.

To run directly from downloaded source without installing:

```sh
./launch.sh
# Or organize a file immediately:
./launch.sh "/path/to/model.3mf"
```

## Organize and extract

Drop one or more 3MF files into the window, or choose **Organize 3MF…**.
For a source named `dragon.3mf`, the result is:

```text
dragon/
    dragon.3mf
    dragon-1.png
    dragon-2.jpg
```

The app creates a same-basename project folder beside the source, moves the source
into it, and exports every detected embedded image alongside it. Source archive
bytes remain unchanged. Image extensions are preserved; numbering follows archive
order. Existing project destinations are never merged or overwritten. Corrupt
archives are reported without moving the source. Work runs in a background thread.

Choose **Open existing 3MF…** to view or edit an archive without organizing or
moving it. A selector and full archive path show which 3MF is current. The
scrollable gallery includes all detected images; unsupported thumbnail formats
get a placeholder card that can still be dragged as a file.

### Desktop drops and browse location

The desktop shortcut accepts one or more local files through `%F`. Dropping a
3MF on the icon launches the organize workflow, if your desktop/file manager
supports launcher drops. Otherwise, drop files into the running window or use
**Open With → 3MF Image Manager**. Registration retains an existing default 3MF
application.

Dialog locations start at the dropped file's parent, then follow its resulting
project folder. Permission recovery starts at the source location or the nearest
accessible parent. With no files, dialogs start in your home folder.

### Read-only source folders

If the app cannot create a project or remove the source for a move, it offers a
writable output folder. This recovery **copies** the 3MF and explicitly reports
that the original remains in place.

For a real parent directory owned by the current non-root user with owner-write
missing, the app also offers **Allow writing to this folder**. Only after explicit
confirmation, it adds owner-write to that one directory and retries. There are no
recursive changes, group/public write grants, ownership changes, or privilege
escalation. Symlink parents and other users' folders are ineligible. **Cancel**
leaves permissions and the source unchanged. A confirmed permission change remains
in effect even if a later archive operation fails.

## Add images and choose a preview

1. Open or organize the target 3MF and check the current archive path.
2. Choose **Add images…** or drop image files onto the window. Added files are
   decoded for validation and embedded under unique internal names, preserving
   their original bytes. Drop archives and images separately.
3. If the archive previously had no embedded images, its first addition becomes
   the standard package preview. Otherwise additions are extras, even if the
   archive has no standard preview yet.
4. Click **Use as preview** on a gallery card to deliberately change the single
   primary preview. A non-PNG/JPEG choice creates a PNG preview copy while keeping
   the original image embedded.

Each edit writes a byte-for-byte backup beside the archive: `model.3mf.bak`, then
`.bak-2`, and so on. Existing backups are never overwritten. The app builds and
checks a temporary archive in the same directory, checks that the source has not
changed, then atomically replaces it. Original image parts, model/slicer data,
unrelated entries, and the ZIP comment are preserved. Package relationships and
content types are updated. Close the app before restoring a backup over a 3MF.

The app changes the **standard package thumbnail**, following the
[3MF Core Specification](https://github.com/3MFConsortium/spec_core/blob/master/3MF%20Core%20Specification.md).
Slicer-specific covers, plate thumbnails, and other preview metadata remain
unchanged. A slicer may choose to display those rather than the standard preview.

## Drag images out

Drag a gallery thumbnail to a file-manager folder to copy its exported file, or
to a webpage that accepts file-upload drops. The app offers native file transfers
through GTK's URI and portal APIs, not raw clipboard-image bytes or plain-text
paths. Not every webpage accepts files.

Keep the app open while transfers/uploads complete: gallery exports are temporary
files retained until the window closes. Edits refresh these gallery exports;
earlier images exported beside a project are not silently replaced.

For a network-free browser check, open `drop-check.html` in your browser and drop a
gallery image into it. It reports the actual `DataTransfer.files` metadata and
whether the browser can read the bytes. It does not upload anything.

## Command line

The CLI uses only Python's standard library and can run on Linux or Windows:

```sh
python3 extract_3mf_images.py
python3 extract_3mf_images.py "/path/to/models"
python3 extract_3mf_images.py dragon.3mf other.3mf
python3 extract_3mf_images.py --copy --output "/path/to/projects" dragon.3mf
python3 extract_3mf_images.py --help
```

On Windows, use `py` instead of `python3`. The Windows GTK source expects MSYS2 UCRT64; see WINDOWS.md for its experimental
status. Windows automated checks and manual verification are reported separately.

No arguments means the current directory. Directory searches are not recursive
and recognize `.3mf` case-insensitively. The normal CLI workflow **moves** each
source into its new project folder. Use `--copy` to retain originals. `--output`
selects a different project parent. CLI permissions are never changed automatically.

Images are detected by common image extensions or declared `image/*` content
types. Unrecognized formats without either indicator cannot be found. No-image
archives are still organized. Exit status is 0 on success, 1 if any file fails,
or 130 on cancellation. Only process trusted archives: expansion can consume
substantial disk space. A power failure or forced termination can leave partial
output; inspect it before retrying.

## Uninstall and update

Default installation: `$XDG_DATA_HOME/3mf-image-manager`, or
`~/.local/share/3mf-image-manager`. The installer prints exact paths. Uninstall:

```sh
python3 ~/.local/share/3mf-image-manager/uninstall.py
```

The uninstaller removes unchanged registered files and shortcuts, preserving
modified or unrelated files. It does not delete projects, exports, or backups.
Keep project data outside the app's installation directory. Uninstall the prior
version before installing an update; custom install locations are available via
`./install.sh --help`. `--link-source` makes shortcuts launch the unpacked source
folder, which must then remain in place. Some desktops require **Allow Launching**
on newly installed shortcuts.

## Development and verification

```sh
python3 -m unittest discover -s . -v
# Native URI-selection roundtrip (requires an X11 display/XWayland):
GDK_BACKEND=x11 python3 -m unittest discover -s . -v
# Rebuild the installer and checksum:
python3 build_installer.py
```

The test suite covers extraction, byte preservation, archive edits,
preview selection, duplicate filenames, backups, failed replacement, non-root
permission denial/correction, copy recovery, URI encoding/negotiation, desktop
argument passing, browse defaults, and isolated installation/uninstallation.
GTK tests skip when dependencies or a display are unavailable. Non-root permission
tests skip under root rather than treating root bypass as a successful check.

Native GTK integration checks also exercised opening archives, adding images,
preview changes, consent/cancel behavior, and chooser defaults. Native file-target
registration and an X11 URI-selection roundtrip passed. Physical drag gestures
into desktop icons, file managers, and browsers, Shopify upload success, manual Windows
behavior, and slicer preview display remain unverified. Browser upload
compatibility should be tested in your own environment.

Release archives use an explicit source/asset allowlist. They contain synthetic
test fixtures only, with no user models, exported customer images, or local logs.

## License

MIT: you may use, modify, distribute and sell copies. When redistributing the
software or substantial portions, retain the **Creatorpult Games copyright notice
and MIT permission/license notice**. The app and README show creator credit as a courtesy; MIT does not make visible
app/UI or advertising credit a condition. The About dialog includes the creator,
version, license, and source link. See [LICENSE](LICENSE) and the
[official MIT text](https://opensource.org/license/mit).
