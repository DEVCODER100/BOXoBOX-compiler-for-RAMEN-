"""The link between `ramen build` (the language) and BOXoBOX (the compiler).

`ramen build` in ramen-lang imports the installed package `boxobox`. These tests run the language
checkout's ramen.py with THIS repo first on its path. They are skipped for a language from before
ramen-lang dropped its own copy of the compiler (tags up to v0.8.0), which never asks for BOXoBOX.
"""

import os
import subprocess
import sys
import tempfile
import unittest

import ramen
from boxobox import build, ctools
from boxtests import BOX_ROOT, CLI_HERE, LANG_ROOT

FIB = os.path.join(LANG_ROOT, "tests", "native", "fib.rmn")
OWN_COMPILER = os.path.isfile(os.path.join(LANG_ROOT, "boxobox", "build.py"))
OLD = OWN_COMPILER or not hasattr(ramen, "BUILD_FLAGS")


def run(command, *arguments):
    start = {"ramen": [os.path.join(LANG_ROOT, "ramen.py")], "boxobox": [CLI_HERE]}[command]
    paths = [BOX_ROOT, os.environ.get("PYTHONPATH", "")]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in paths if p))
    done = subprocess.run([sys.executable, *start, *arguments], cwd=BOX_ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8")
    return done.stdout, done.stderr, done.returncode


@unittest.skipIf(OLD, "this ramen-lang has its own copy of the compiler")
class RamenBuild(unittest.TestCase):
    def test_the_flags_ramen_knows_are_the_ones_boxobox_has(self):
        self.assertEqual(set(ramen.BUILD_FLAGS), {"--emit-c", "--run", *build.BENCH})

    @unittest.skipIf(ctools.find_zig() is None, "zig is not installed")
    def test_boxobox_build_equals_ramen_build(self):
        with tempfile.TemporaryDirectory() as folder:
            outputs = []
            for name in ("boxobox", "ramen"):
                exe = os.path.join(folder, name)
                out, err, code = run(name, "build", FIB, "-o", exe, "--emit-c",
                                     "--target", ctools.HOST_TARGET)
                self.assertEqual((code, out), (0, f"built {exe}\n"), err)
                with open(exe + ".c", encoding="utf-8") as file:
                    outputs.append(file.read())
            self.assertEqual(outputs[0], outputs[1])

    def test_a_bad_flag_value_is_the_same_message(self):
        texts = []
        for name in ("boxobox", "ramen"):
            out, err, code = run(name, "build", FIB, "--memory-limit", "0")
            self.assertEqual(code, 1, err)
            texts.append(err)
        self.assertEqual(texts[0], texts[1])


if __name__ == "__main__":
    unittest.main()
