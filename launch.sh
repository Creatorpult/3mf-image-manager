#!/bin/sh
# Resolve relative to the launcher, including paths with spaces.
app_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
exec python3 "$app_dir/image_extractor_gui.py" "$@"
