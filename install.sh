#!/bin/sh
# Install BOXoBOX, the RAMEN compiler, for your user. No sudo.
#
#   ./install.sh            in an extracted release: installs the files next to this script
#                           in a git clone: downloads the latest release and checks its SHA256
#   ./install.sh --force    also replace a ~/.local/bin/boxobox that this script did not make
#                           (the one the BOXoBOX Studio installer wrote is replaced without it)
#
# The program goes to ~/.local/share/boxobox-compiler/, the command to ~/.local/bin/boxobox.
# zig is not included: the script checks for zig 0.17.1 and says how to get it.
set -eu

ZIG_VERSION=0.17.1
# the second line of the ~/.local/bin/boxobox that the BOXoBOX Studio installer writes
STUDIO_LINE='# Written by the BOXoBOX Studio installer. uninstall.sh removes only a file with this line.'
name=boxobox-compiler-linux-x86_64
# BOXOBOX_RELEASE_URL: another place to download from (the tests use a folder on this computer)
url=${BOXOBOX_RELEASE_URL:-https://github.com/DEVCODER100/BOXoBOX-compiler-for-RAMEN-/releases/latest/download}

temporary=
new=
cleanup() {
    [ -z "$temporary" ] || rm -rf "$temporary"
    [ -z "$new" ] || rm -rf "$new"
}
trap cleanup EXIT
trap 'exit 1' INT TERM

fail() {
    echo "install.sh: $1" >&2
    exit 1
}

# download ADDRESS FILE
download() {
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$2" "$1"
    else
        fail "curl or wget is needed to download the release"
    fi
}

# Fetch the latest release, check it, and set `source` to its unpacked folder.
fetch_release() {
    temporary=$(mktemp -d)
    echo "Downloading $url/$name.tar.gz"
    download "$url/$name.tar.gz" "$temporary/$name.tar.gz" &&
        download "$url/$name.tar.gz.sha256" "$temporary/$name.tar.gz.sha256" ||
        fail "the download failed. Is there a release on GitHub, and a network?"
    wanted=$(cut -d ' ' -f 1 "$temporary/$name.tar.gz.sha256")
    found=$(sha256sum "$temporary/$name.tar.gz" | cut -d ' ' -f 1)
    [ "$wanted" = "$found" ] ||
        fail "the SHA256 of the download is wrong (wanted $wanted, got $found). Nothing was installed."
    mkdir "$temporary/unpacked"
    tar -xzf "$temporary/$name.tar.gz" -C "$temporary/unpacked"
    source=$temporary/unpacked/$name
    [ -f "$source/BOXOBOX_RELEASE" ] && [ -x "$source/app/boxobox" ] ||
        fail "the downloaded file is not a BOXoBOX release"
}

# written_by_studio FILE: a file of its own (not a link) with the Studio installer's line
written_by_studio() {
    [ -f "$1" ] && [ ! -L "$1" ] && [ "$(sed -n 2p "$1")" = "$STUDIO_LINE" ]
}

check_zig() {
    if [ -n "${RAMEN_ZIG:-}" ]; then  # as the compiler does: RAMEN_ZIG, else the PATH
        zig=$RAMEN_ZIG
    else
        zig=$(command -v zig || true)
    fi
    found=
    if [ -n "$zig" ] && [ -f "$zig" ]; then
        found=$("$zig" version 2>/dev/null || true)
    fi
    [ "$found" = "$ZIG_VERSION" ] && return 0
    echo
    if [ -n "$found" ]; then
        echo "WARNING: found zig $found ($zig). BOXoBOX is tested with zig $ZIG_VERSION."
    else
        echo "WARNING: zig is not installed. BOXoBOX needs zig $ZIG_VERSION to build programs."
    fi
    cat <<EOF
To get zig $ZIG_VERSION:
  1. Download the Linux x86_64 archive of $ZIG_VERSION from https://ziglang.org/download/
  2. Unpack it, for example into ~/.local/
  3. Link it into your PATH:  ln -s ~/.local/THE-ZIG-FOLDER/zig ~/.local/bin/zig
     or set RAMEN_ZIG to the full path of the zig program.
EOF
}

main() {
    force=
    for word in "$@"; do
        case $word in
            --force) force=yes ;;
            -h | --help)
                echo "usage: ./install.sh [--force]"
                return 0
                ;;
            *) fail "unknown option $word (usage: ./install.sh [--force])" ;;
        esac
    done

    [ "$(uname -s) $(uname -m)" = "Linux x86_64" ] || fail "this release is for Linux x86_64 only"
    if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ]; then
        fail "do not use sudo: BOXoBOX is installed for your own user"
    fi

    here=$(cd "$(dirname "$0")" && pwd)
    dest=$HOME/.local/share/boxobox-compiler
    bin=$HOME/.local/bin
    link=$bin/boxobox
    program=$dest/app/boxobox

    # refuse before downloading or changing anything
    if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -f "$dest/BOXOBOX_RELEASE" ]; }; then
        fail "$dest exists and is not a BOXoBOX installation. Move it away first."
    fi
    if [ -d "$link" ] && [ ! -L "$link" ]; then
        fail "$link is a folder. Move it away first."
    fi
    if [ -e "$link" ] || [ -L "$link" ]; then
        if [ -z "$force" ] && [ "$(readlink "$link" || true)" != "$program" ] &&
            ! written_by_studio "$link"; then
            fail "$link exists and was not made by this script (a pip install, for example).
Remove it, or run ./install.sh --force to replace it."
        fi
    fi

    if [ -f "$here/BOXOBOX_RELEASE" ] && [ -x "$here/app/boxobox" ]; then
        source=$here
    elif [ -f "$here/pyproject.toml" ] && [ -f "$here/boxobox/__init__.py" ]; then
        fetch_release
    else
        fail "run this script from an extracted BOXoBOX release or a git clone of BOXoBOX"
    fi

    mkdir -p "$HOME/.local/share" "$bin"
    new=$(mktemp -d "$dest.new.XXXXXX")
    cp -R "$source/app" "$source/BOXOBOX_RELEASE" "$source/uninstall.sh" "$source/LICENSE" "$new/"
    chmod 755 "$new"
    # try the program before the old installation is touched
    "$new/app/boxobox" --version >/dev/null ||
        fail "the program does not start on this computer (is the system too old?). Nothing was changed."
    rm -rf "$dest"  # checked above: it is our own installation, or it does not exist
    mv "$new" "$dest"
    new=
    rm -f "$link"
    ln -s "$program" "$link"

    echo "Installed $("$link" --version)"
    echo "  program: $dest"
    echo "  command: $link"
    echo "  remove:  sh $dest/uninstall.sh"
    case ":$PATH:" in
        *":$bin:"*) ;;
        *)
            echo
            echo "WARNING: $bin is not on your PATH. Add this line to ~/.profile, then log in again:"
            echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
            ;;
    esac
    check_zig
}

main "$@"
