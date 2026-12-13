#!/bin/sh
# Remove what install.sh added: ~/.local/share/boxobox-compiler/ and the command
# ~/.local/bin/boxobox. zig, RAMEN and the BOXoBOX Studio app are not touched.
set -eu

# in a function, so that the shell has read the whole script before it removes its own folder
main() {
    dest=$HOME/.local/share/boxobox-compiler
    link=$HOME/.local/bin/boxobox
    removed=

    if [ -L "$link" ] && [ "$(readlink "$link")" = "$dest/app/boxobox" ]; then
        rm -f "$link"
        echo "Removed $link"
        removed=yes
    elif [ -e "$link" ] || [ -L "$link" ]; then
        echo "Left $link alone: install.sh did not make it"
    fi

    if [ -d "$dest" ] && [ ! -L "$dest" ] && [ -f "$dest/BOXOBOX_RELEASE" ]; then
        rm -rf "$dest"
        echo "Removed $dest"
        removed=yes
    elif [ -e "$dest" ] || [ -L "$dest" ]; then
        echo "Left $dest alone: it is not a BOXoBOX installation"
    fi

    [ -n "$removed" ] || echo "BOXoBOX is not installed here: nothing removed"
}

main
