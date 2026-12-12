"""The `boxobox` command."""

import os
import subprocess
import sys
import tempfile
import unittest

import boxobox
from boxobox import ctools
from boxtests import BOX_ROOT, CLI_HERE
from tests.helpers import ROOT

FIB = os.path.join(ROOT, "tests", "native", "fib.rmn")


def boxobox_command(*arguments):
    done = subprocess.run([sys.executable, CLI_HERE, *arguments], cwd=BOX_ROOT,
                          capture_output=True, text=True, encoding="utf-8")
    return done.stdout, done.stderr, done.returncode


class Command(unittest.TestCase):
    def test_this_repos_boxobox_is_the_one_used(self):
        self.assertTrue(os.path.abspath(boxobox.__file__).startswith(BOX_ROOT), boxobox.__file__)
        out, err, code = boxobox_command("--version")
        self.assertEqual((code, out), (0, f"BOXoBOX (compiles RAMEN {boxobox.VERSION})\n"))

    def test_usage_without_build(self):
        out, err, code = boxobox_command()
        self.assertEqual(code, 2)
        self.assertIn("boxobox build file.rmn", err)

    def test_help_after_build_is_the_usage(self):
        out, err, code = boxobox_command("build", "--help")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("boxobox build file.rmn", out)

    def test_an_unknown_option_is_named(self):
        out, err, code = boxobox_command("build", FIB, "--emitc")
        self.assertEqual(code, 1)
        self.assertIn("unknown option '--emitc'", err)

    def test_a_bad_flag_value_is_a_usage_error(self):
        out, err, code = boxobox_command("build", FIB, "--memory-limit", "0")
        self.assertEqual(code, 1)
        self.assertIn("UsageError", err)
        self.assertIn("Give it in MB", err)

    def test_the_source_file_is_never_overwritten(self):
        text = 'fn main() -> None:\n    print("hi")\n'
        with tempfile.TemporaryDirectory() as folder:
            # -o the source itself; and -o p, whose C file (--emit-c) would be p.c, the source
            for name, output in (("p.rmn", "p.rmn"), ("p.c", "p")):
                source = os.path.join(folder, name)
                with open(source, "w", encoding="utf-8", newline="\n") as file:
                    file.write(text)
                out, err, code = boxobox_command("build", source, "-o",
                                                 os.path.join(folder, output))
                self.assertEqual((code, out), (1, ""), err)
                self.assertIn("overwrite your source file", err)
                with open(source, encoding="utf-8") as file:
                    self.assertEqual(file.read(), text)

    @unittest.skipIf(ctools.find_zig() is None, "zig is not installed")
    def test_an_output_that_cannot_be_written_is_an_error_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as folder:
            for output in (folder, os.path.join(folder, "no", "such", "fib")):
                out, err, code = boxobox_command("build", FIB, "-o", output)
                self.assertEqual((code, out), (1, ""), err)
                self.assertNotIn("Traceback", err)

    @unittest.skipIf(ctools.find_zig() is None, "zig is not installed")
    def test_build_makes_a_program_and_the_c_file(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = os.path.join(folder, "fib")
            out, err, code = boxobox_command("build", FIB, "-o", exe, "--emit-c",
                                             "--target", ctools.HOST_TARGET)
            self.assertEqual((code, out), (0, f"built {exe}\n"), err)
            self.assertTrue(os.path.exists(exe + ".c"))


if __name__ == "__main__":
    unittest.main()
