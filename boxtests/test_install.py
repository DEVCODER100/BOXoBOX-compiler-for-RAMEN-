"""install.sh and uninstall.sh, in a temporary HOME.

The release here is a small fake one (the program is a shell script), so nothing is built and no
network is used: a "download" reads a folder on this computer (BOXOBOX_RELEASE_URL, `file://`,
which needs curl). That the real program works is checked by tools/check_release.py.
"""

import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from boxtests import BOX_ROOT

NAME = "boxobox-compiler-linux-x86_64"
VERSION_LINE = "BOXoBOX (compiles RAMEN 0.0.0)"
STUDIO_LINE = ("# Written by the BOXoBOX Studio installer. uninstall.sh removes only a file with "
               "this line.")


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    os.chmod(path, mode)


def read(path):
    with open(path, encoding="utf-8") as file:
        return file.read()


@unittest.skipUnless(os.name == "posix" and os.uname().sysname == "Linux"
                     and os.uname().machine == "x86_64", "the release is for Linux x86_64")
class Install(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = temporary.name
        self.home = os.path.join(self.work, "home")
        self.tools = os.path.join(self.work, "tools")  # first on the PATH: the fake zig
        os.makedirs(self.home)
        self.zig("0.17.1")
        self.release = self.make_release(os.path.join(self.work, NAME))
        self.dest = os.path.join(self.home, ".local", "share", "boxobox-compiler")
        self.link = os.path.join(self.home, ".local", "bin", "boxobox")

    def zig(self, version):
        write(os.path.join(self.tools, "zig"), f"#!/bin/sh\necho {version}\n", 0o755)

    def make_release(self, folder, program=f'echo "{VERSION_LINE}"'):
        write(os.path.join(folder, "app", "boxobox"), f"#!/bin/sh\n{program}\n", 0o755)
        write(os.path.join(folder, "BOXOBOX_RELEASE"), "boxobox-compiler 0.0.0\n")
        write(os.path.join(folder, "LICENSE"), "MIT\n")
        for script in ("install.sh", "uninstall.sh"):
            shutil.copy(os.path.join(BOX_ROOT, script), folder)
        return folder

    def script(self, path, *arguments, **env):
        base = {"HOME": self.home, "PATH": f"{self.tools}:/usr/bin:/bin"}
        done = subprocess.run(["sh", path, *arguments], env={**base, **env}, cwd=self.work,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        return done.returncode, done.stdout + done.stderr

    def install(self, *arguments, folder=None, **env):
        return self.script(os.path.join(folder or self.release, "install.sh"), *arguments, **env)

    def uninstall(self):
        return self.script(os.path.join(self.release, "uninstall.sh"))

    def assert_installed(self):
        self.assertEqual(os.readlink(self.link), os.path.join(self.dest, "app", "boxobox"))
        done = subprocess.run([self.link, "--version"], capture_output=True, text=True)
        self.assertEqual(done.stdout, VERSION_LINE + "\n")

    def assert_nothing_installed(self):
        self.assertFalse(os.path.lexists(self.dest))
        self.assertFalse(os.path.lexists(self.link))

    def leftovers(self):
        share = os.path.join(self.home, ".local", "share")
        return [name for name in os.listdir(share) if name != "boxobox-compiler"]

    def test_from_an_extracted_release(self):
        code, output = self.install()
        self.assertEqual(code, 0, output)
        self.assert_installed()
        self.assertNotIn("zig is not installed", output)
        self.assertIn("is not on your PATH", output)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(os.stat(self.dest).st_mode & 0o777, 0o755)

    def test_again_replaces_the_installation(self):
        self.assertEqual(self.install()[0], 0)
        write(os.path.join(self.dest, "old-file"), "from the old version")
        code, output = self.install()
        self.assertEqual(code, 0, output)
        self.assert_installed()
        self.assertFalse(os.path.exists(os.path.join(self.dest, "old-file")))

    def test_a_program_that_does_not_start_changes_nothing(self):
        self.assertEqual(self.install()[0], 0)
        broken = self.make_release(os.path.join(self.work, "broken"), "exit 1")
        code, output = self.install(folder=broken)
        self.assertEqual(code, 1, output)
        self.assertIn("Nothing was changed", output)
        self.assert_installed()
        self.assertEqual(self.leftovers(), [])

    def test_another_boxobox_command_is_kept_unless_forced(self):
        write(self.link, "#!/bin/sh\necho from pip\n", 0o755)
        code, output = self.install()
        self.assertEqual(code, 1, output)
        self.assertIn("--force", output)
        self.assertIn("from pip", read(self.link))
        self.assertFalse(os.path.lexists(self.dest))
        code, output = self.install("--force")
        self.assertEqual(code, 0, output)
        self.assert_installed()

    def test_the_command_the_studio_installer_wrote_is_replaced(self):
        write(self.link, f"#!/bin/sh\n{STUDIO_LINE}\nexec /somewhere/boxobox \"$@\"\n", 0o755)
        code, output = self.install()
        self.assertEqual(code, 0, output)
        self.assert_installed()

    def test_the_studio_line_must_be_the_second_line_of_a_file(self):
        text = f"#!/bin/sh\necho mine\n{STUDIO_LINE}\n"
        write(self.link, text, 0o755)
        code, output = self.install()
        self.assertEqual(code, 1, output)
        self.assertEqual(read(self.link), text)
        # a link is not a file the Studio installer wrote, whatever it points to
        other = os.path.join(self.work, "other")
        write(other, f"#!/bin/sh\n{STUDIO_LINE}\n", 0o755)
        os.remove(self.link)
        os.symlink(other, self.link)
        code, output = self.install()
        self.assertEqual(code, 1, output)
        self.assertEqual(os.readlink(self.link), other)

    def test_uninstall_keeps_the_command_the_studio_installer_wrote(self):
        write(self.link, f"#!/bin/sh\n{STUDIO_LINE}\n", 0o755)
        code, output = self.uninstall()
        self.assertEqual(code, 0, output)
        self.assertIn(STUDIO_LINE, read(self.link))

    def test_a_folder_that_is_not_ours_is_never_removed(self):
        write(os.path.join(self.dest, "precious"), "keep me")
        for arguments in ((), ("--force",)):
            code, output = self.install(*arguments)
            self.assertEqual(code, 1, output)
            self.assertEqual(read(os.path.join(self.dest, "precious")), "keep me")
        code, output = self.uninstall()
        self.assertEqual(code, 0, output)
        self.assertEqual(read(os.path.join(self.dest, "precious")), "keep me")

    def test_an_unknown_option(self):
        code, output = self.install("--forse")
        self.assertEqual(code, 1, output)
        self.assert_nothing_installed()

    def test_zig_missing_or_old_is_a_warning(self):
        code, output = self.install(RAMEN_ZIG=os.path.join(self.work, "no-zig"))
        self.assertEqual(code, 0, output)
        self.assertIn("zig is not installed", output)
        self.assertIn("0.17.1", output)
        self.zig("0.13.0")
        code, output = self.install()
        self.assertEqual(code, 0, output)
        self.assertIn("found zig 0.13.0", output)
        self.assert_installed()

    def test_uninstall(self):
        self.assertEqual(self.install()[0], 0)
        code, output = self.script(os.path.join(self.dest, "uninstall.sh"))  # the installed copy
        self.assertEqual(code, 0, output)
        self.assert_nothing_installed()
        code, output = self.uninstall()
        self.assertEqual(code, 0, output)
        self.assertIn("nothing removed", output)

    def test_uninstall_keeps_another_boxobox_command(self):
        write(self.link, "#!/bin/sh\necho from pip\n", 0o755)
        code, output = self.uninstall()
        self.assertEqual(code, 0, output)
        self.assertIn("from pip", read(self.link))

    # ----- in a git clone: the release is downloaded -----

    def clone_and_download(self):
        """A folder that looks like a git clone, and a folder that stands for the release."""
        clone = os.path.join(self.work, "clone")
        write(os.path.join(clone, "pyproject.toml"), "")
        write(os.path.join(clone, "boxobox", "__init__.py"), "")
        shutil.copy(os.path.join(BOX_ROOT, "install.sh"), clone)
        served = os.path.join(self.work, "served")
        os.makedirs(served)
        archive = os.path.join(served, NAME + ".tar.gz")
        with tarfile.open(archive, "w:gz") as file:
            file.add(self.release, arcname=NAME)
        with open(archive, "rb") as file:
            digest = hashlib.sha256(file.read()).hexdigest()
        write(archive + ".sha256", f"{digest}  {NAME}.tar.gz\n")
        return clone, served

    @unittest.skipIf(shutil.which("curl", path="/usr/bin:/bin") is None, "curl is needed")
    def test_in_a_clone_the_release_is_downloaded_and_checked(self):
        clone, served = self.clone_and_download()
        code, output = self.install(folder=clone, BOXOBOX_RELEASE_URL="file://" + served)
        self.assertEqual(code, 0, output)
        self.assert_installed()

    @unittest.skipIf(shutil.which("curl", path="/usr/bin:/bin") is None, "curl is needed")
    def test_a_wrong_sha256_installs_nothing(self):
        clone, served = self.clone_and_download()
        with open(os.path.join(served, NAME + ".tar.gz"), "ab") as file:
            file.write(b"changed")
        code, output = self.install(folder=clone, BOXOBOX_RELEASE_URL="file://" + served)
        self.assertEqual(code, 1, output)
        self.assertIn("SHA256", output)
        self.assert_nothing_installed()

    @unittest.skipIf(shutil.which("curl", path="/usr/bin:/bin") is None, "curl is needed")
    def test_no_release_to_download(self):
        clone, served = self.clone_and_download()
        code, output = self.install(folder=clone,
                                    BOXOBOX_RELEASE_URL="file://" + served + "/nothing")
        self.assertEqual(code, 1, output)
        self.assertIn("download failed", output)
        self.assert_nothing_installed()


if __name__ == "__main__":
    unittest.main()
