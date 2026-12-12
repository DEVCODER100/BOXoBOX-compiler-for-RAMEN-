"""Compiled programs writing into a pipe that closes early (`./program | head -1`): like other
Unix tools they stop without a word. The interpreters do the same (ramen-lang,
tests/test_broken_pipe.py, whose helpers are used here).
"""

import os
import signal
import subprocess
import sys
import tempfile
import unittest

from boxobox import ctools
from boxtests import BOX_ROOT, CLI_HERE
from tests.test_broken_pipe import ClosedPipeCase, program


class CompiledTests(ClosedPipeCase):
    def build(self, lines):
        if ctools.find_zig() is None:
            self.skipTest("zig is not installed")
        path = self.write("p.rmn", program(lines))
        output = os.path.join(self.folder, "p.exe" if os.name == "nt" else "p")
        done = subprocess.run([sys.executable, CLI_HERE, "build", path, "-o", output],
                              cwd=BOX_ROOT, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return output

    def test_the_reader_stops_after_one_line(self):
        first, errors, code = self.read_one_line_then_close([self.build(100000)])
        self.assertEqual((first, errors), (b"0", b""))
        self.assert_stopped_like_a_unix_tool(code)

    def test_short_output_that_is_only_written_at_the_end(self):
        errors, code = self.run_into_closed_pipe([self.build(3)])
        self.assertEqual(errors, b"")
        self.assert_stopped_like_a_unix_tool(code)

    @unittest.skipIf(os.name == "nt", "Windows has no SIGPIPE")
    def test_even_when_the_parent_ignores_the_signal(self):
        # Python ignores SIGPIPE; restore_signals=False hands that on to the program
        previous = signal.signal(signal.SIGPIPE, signal.SIG_IGN)
        self.addCleanup(signal.signal, signal.SIGPIPE, previous)
        errors, code = self.run_into_closed_pipe([self.build(100000)], restore_signals=False)
        self.assertEqual(errors, b"")
        self.assert_stopped_like_a_unix_tool(code)


if __name__ == "__main__":
    unittest.main()
