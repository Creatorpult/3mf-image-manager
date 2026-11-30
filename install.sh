#!/bin/sh
app_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
if ! command -v python3 >/dev/null 2>&1; then
    echo 'Python 3 is required. Install python3 with your Linux package manager.' >&2
    exit 1
fi
exec python3 "$app_dir/install.py" "$@"
