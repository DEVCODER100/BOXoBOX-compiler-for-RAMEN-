"""The start of the standalone `boxobox` program (tools/build_release.sh gives it to PyInstaller)."""

import os

# The PyInstaller loader points LD_LIBRARY_PATH at its own libraries. zig and the program that
# `--run` starts must get the user's value, as they do when BOXoBOX is installed with pip.
_original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
if _original is None:
    os.environ.pop("LD_LIBRARY_PATH", None)
else:
    os.environ["LD_LIBRARY_PATH"] = _original

from boxobox.cli import main  # noqa: E402

main()
