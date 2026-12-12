"""An INSTALLED `boxobox`, next to an installed `ramen`, builds programs.

Wheels of the language checkout and of this repo are built (no network) and installed into a
temporary virtual environment; `boxobox build`, and `ramen build` where the language asks BOXoBOX
for it, are run from another folder. Skipped when setuptools or wheel is not installed.
"""

import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from boxobox import ctools
from boxtests import BOX_ROOT, LANG_ROOT

PROGRAM = "fn main() -> None:\n    let mut total = 0\n    for i in range(5):\n        total = total + i\n    print(total)\n\nmain()\n"


class InstalledTests(unittest.TestCase):
    def test_installed_boxobox_and_ramen_build(self):
        try:
            import setuptools  # noqa: F401
            import wheel  # noqa: F401
        except ImportError:
            self.skipTest("setuptools and wheel are needed to build the wheels offline")
        if ctools.find_zig() is None:
            self.skipTest("zig is not installed")
        with tempfile.TemporaryDirectory() as work:
            env = os.path.join(work, "venv")
            self.run_ok([sys.executable, "-m", "venv", env], work)
            scripts = os.path.join(env, "Scripts" if os.name == "nt" else "bin")
            python = os.path.join(scripts, "python.exe" if os.name == "nt" else "python")
            # the language first: if it is old and ships its own `boxobox`, this repo's overwrites it
            for name, root in (("lang", LANG_ROOT), ("box", BOX_ROOT)):
                source = os.path.join(work, name)
                os.mkdir(source)
                for file in glob.glob(os.path.join(root, "*.py")) + [
                        os.path.join(root, "pyproject.toml"), os.path.join(root, "README.md")]:
                    shutil.copy(file, source)
                if os.path.isfile(os.path.join(root, "boxobox", "__init__.py")):
                    shutil.copytree(os.path.join(root, "boxobox"), os.path.join(source, "boxobox"),
                                    ignore=shutil.ignore_patterns("*.c", "__pycache__"))
                wheels = os.path.join(work, name + "-wheel")
                self.run_ok([sys.executable, "-m", "pip", "wheel", source, "--no-deps",
                             "--no-build-isolation", "-q", "-w", wheels], work)
                self.run_ok([python, "-m", "pip", "install", "-q", "--no-index", "--no-deps",
                             glob.glob(os.path.join(wheels, "*.whl"))[0]], work)

            elsewhere = os.path.join(work, "elsewhere")  # not a project folder
            os.mkdir(elsewhere)
            with open(os.path.join(elsewhere, "p.rmn"), "w", encoding="utf-8") as file:
                file.write(PROGRAM)
            where = self.run_ok([python, "-c", "import boxobox; print(boxobox.__file__)"],
                                elsewhere)
            self.assertIn("site-packages", where)
            self.run_ok([os.path.join(scripts, "boxobox"), "build", "p.rmn", "--emit-c",
                         "-o", "by_boxobox"], elsewhere)
            self.run_ok([python, "-c", "import ramen; ramen.main()", "build", "p.rmn",
                         "--emit-c", "-o", "by_ramen"], elsewhere)
            c_files = sorted(glob.glob(os.path.join(elsewhere, "*.c")))
            self.assertEqual(len(c_files), 2, os.listdir(elsewhere))
            for name in c_files:
                with open(name, encoding="utf-8") as file:
                    self.assertIn("#include", file.read())

    def run_ok(self, command, cwd):
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, f"{command}\n{done.stdout}\n{done.stderr}")
        return done.stdout


if __name__ == "__main__":
    unittest.main()
