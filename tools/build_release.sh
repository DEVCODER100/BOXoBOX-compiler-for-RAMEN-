#!/bin/sh
# Build the standalone compiler: boxobox-compiler-linux-x86_64.tar.gz and its .sha256.
#
#   tools/build_release.sh [folder]      the two files go into `folder` (default: dist/)
#
# Needs Debian or Ubuntu (for the license notices), Python 3.12 with venv, git, and a network:
# PyInstaller comes from PyPI and RAMEN from GitHub, at the commit that pyproject.toml pins.
# Everything is built in a temporary folder.
# The program runs on systems whose glibc is at least as new as the one it was built on.
set -eu

PYINSTALLER_VERSION=6.22.3
name=boxobox-compiler-linux-x86_64

root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "${1:-$root/dist}"
out=$(cd "${1:-$root/dist}" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$root/pyproject.toml")
pin=$(sed -n 's/.*ramen-lang\.git@\([0-9a-f]*\)".*/\1/p' "$root/pyproject.toml")
[ -n "$version" ] && [ -n "$pin" ] || {
    echo "build_release: no version or no ramen-lang pin in pyproject.toml" >&2
    exit 1
}

"${PYTHON:-python3}" -m venv "$work/venv"
python=$work/venv/bin/python
"$python" -m pip install --quiet "pyinstaller==$PYINSTALLER_VERSION"
# installed from a copy: pip leaves no build/ or egg-info folder in the repository, and never
# takes an editable checkout of the language instead of the pinned commit
mkdir "$work/source"
cp -r "$root/boxobox" "$root/pyproject.toml" "$root/README.md" "$root/LICENSE" "$work/source/"
"$python" -m pip install --quiet "$work/source"

# from the temporary folder, so that the installed packages are used and not the repository's.
# llvmlite is only for `ramen run --native`, never for a build. readline is only for the RAMEN
# prompt (it is optional there), and its library is GPL: it must not be in an MIT release.
cd "$work"
"$python" -m PyInstaller --onedir --name boxobox --noconfirm --clean --log-level WARN \
    --distpath "$work/dist" --workpath "$work/pyinstaller" --specpath "$work" \
    --collect-data boxobox.runtime --exclude-module llvmlite --exclude-module tkinter \
    --exclude-module readline \
    "$root/tools/boxobox_entry.py"

language=$("$python" -c 'import boxobox; print(boxobox.VERSION)')
mkdir -p "$work/stage/$name"
cp -r "$work/dist/boxobox" "$work/stage/$name/app"
# inside app/, so that whoever copies the program copies the notices with it
"$python" "$root/tools/license_notices.py" "$work/pyinstaller/boxobox/COLLECT-00.toc" \
    "$work/stage/$name/app"
cp "$root/install.sh" "$root/uninstall.sh" "$root/LICENSE" "$root/README.md" "$work/stage/$name/"
chmod 755 "$work/stage/$name/install.sh" "$work/stage/$name/uninstall.sh"
echo "boxobox-compiler $version, compiles RAMEN $language (ramen-lang $pin)" \
    > "$work/stage/$name/BOXOBOX_RELEASE"

tar -C "$work/stage" --owner=0 --group=0 -czf "$out/$name.tar.gz" "$name"
(cd "$out" && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256")
echo "built $out/$name.tar.gz"
