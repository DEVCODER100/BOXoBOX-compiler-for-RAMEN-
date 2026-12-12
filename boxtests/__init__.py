"""The tests of BOXoBOX.

They need a checkout of ramen-lang (the language): its `tests/native/` programs and its test helpers
(`tests.helpers`, `tests.test_ir_fuzz`, ...) are used as they are, never copied. Where it is:
the folder in the environment variable RAMEN_LANG_DIR, or `../ramen-lang` next to this repo, or
the folder the installed `ramen` module comes from (`pip install -e ../ramen-lang`).
The checkout is put at the END of sys.path, so `boxobox` is always this repo's.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOX_ROOT = os.path.dirname(HERE)
DRIVER = os.path.join(HERE, "wsl_driver.py")      # runs many programs at once (WSL on Windows)
CLI_HERE = os.path.join(HERE, "cli_here.py")      # the `boxobox` command, from THIS repo


def language_checkout():
    candidates = [os.environ.get("RAMEN_LANG_DIR"), os.path.join(os.path.dirname(BOX_ROOT), "ramen-lang")]
    try:
        import ramen
        candidates.append(os.path.dirname(os.path.abspath(ramen.__file__)))
    except ImportError:
        pass
    for folder in candidates:
        if folder and os.path.isdir(os.path.join(folder, "tests", "native")):
            return os.path.abspath(folder)
    raise ImportError("BOXoBOX's tests need a checkout of ramen-lang: set RAMEN_LANG_DIR or put it "
                      "in ../ramen-lang (see README.md)")


LANG_ROOT = language_checkout()
if LANG_ROOT not in sys.path:
    sys.path.append(LANG_ROOT)
