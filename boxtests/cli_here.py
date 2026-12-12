"""The `boxobox` command for the tests, with THIS repo's package first on the path (a checkout of
ramen-lang may be installed too, and until it drops its own copy it has an older `boxobox`)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from boxobox.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
