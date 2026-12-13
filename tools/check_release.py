"""Test a built release as a user gets it: a clean folder, a temporary HOME, no Python for BOXoBOX.

    python tools/check_release.py dist/boxobox-compiler-linux-x86_64.tar.gz \\
        --ramen path/to/ramen --programs ../ramen-lang/tests/native

Checks the SHA256, unpacks the release, runs its install.sh, then builds every program of
examples/ (and of each --programs folder) and compares what it prints, and its exit code, with
`ramen run`. Then the other things a user does, and uninstall.sh. The installed `boxobox` gets a
PATH with zig only. Exit code 0 when everything passed. Linux only; zig is found as usual.
"""

import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "boxobox-compiler-linux-x86_64"

failures = []


def check(ok, what, detail=""):
    if not ok:
        failures.append(what)
        print(f"FAIL: {what}\n{detail}".rstrip(), flush=True)
    return ok


def run(command, cwd, env=None):
    done = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=300)
    return done.returncode, done.stdout, done.stderr


def text(result):
    return f"exit {result[0]}\n" + (result[1] + result[2]).decode("utf-8", "replace")[-2000:]


def write(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(content)


def check_notices(app):
    """Every bundled library is named in app/licenses/README.txt, and its files are there."""
    folder = os.path.join(app, "licenses")
    if not check(os.path.isfile(os.path.join(folder, "README.txt")), "the license notices"):
        return
    with open(os.path.join(folder, "README.txt"), encoding="utf-8") as file:
        entries = [line.rsplit(": ", 1) for line in file.read().splitlines() if ": " in line]
    for covers, name in entries:
        path = os.path.join(folder, name)
        check(os.path.isfile(path) and os.path.getsize(path) > 0, f"the notice {name}")
    covered = {covers for covers, _ in entries}
    for library in glob.glob(os.path.join(app, "_internal", "*.so*")):
        name = os.path.basename(library)
        check(name in covered or name.startswith("libpython"), f"a license notice for {name}")
    for name in ("libssl.so.3", "libcrypto.so.3"):  # OpenSSL must not be missed
        if os.path.exists(os.path.join(app, "_internal", name)):
            check(name in covered, f"a license notice for {name}")


def main():
    parser = argparse.ArgumentParser(description="test a built release")
    parser.add_argument("archive", help="the .tar.gz; its .sha256 must be next to it")
    parser.add_argument("--ramen", required=True, help="the `ramen` command to compare with")
    parser.add_argument("--programs", action="append", default=[],
                        help="one more folder of .rmn programs to compare (may be repeated)")
    arguments = parser.parse_args()
    archive = os.path.abspath(arguments.archive)
    ramen = os.path.abspath(arguments.ramen)

    zig = os.environ.get("RAMEN_ZIG") or shutil.which("zig")
    if not zig or not os.path.isfile(zig):
        sys.exit("check_release: zig is needed (PATH or RAMEN_ZIG)")

    with open(archive, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    with open(archive + ".sha256", encoding="utf-8") as file:
        check(file.read() == f"{digest}  {NAME}.tar.gz\n", "the .sha256 file matches the archive")

    with tempfile.TemporaryDirectory() as clean:
        with tarfile.open(archive) as file:
            file.extractall(clean)  # our own archive, made by tools/build_release.sh
        release = os.path.join(clean, NAME)
        for name in ("install.sh", "uninstall.sh", "LICENSE", "README.md", "BOXOBOX_RELEASE"):
            check(os.path.isfile(os.path.join(release, name)), f"the release has {name}")
        check_notices(os.path.join(release, "app"))
        home, work, zig_folder = (os.path.join(clean, n) for n in ("home", "work", "zig-only"))
        for folder in (home, work, zig_folder):
            os.mkdir(folder)
        os.symlink(os.path.abspath(zig), os.path.join(zig_folder, "zig"))

        # install.sh needs the usual shell tools; the installed program only gets zig
        installed = run(["sh", os.path.join(release, "install.sh")], clean,
                        {"HOME": home, "PATH": f"{zig_folder}:/usr/bin:/bin"})
        if not check(installed[0] == 0, "install.sh", text(installed)):
            return report()
        boxobox = os.path.join(home, ".local", "bin", "boxobox")
        env = {"HOME": home, "PATH": zig_folder}

        version = run([boxobox, "--version"], work, env)
        language = run([ramen, "--version"], work)[1].decode().split()[-1]
        check(version[:2] == (0, f"BOXoBOX (compiles RAMEN {language})\n".encode()),
              f"--version says RAMEN {language}", text(version))

        programs = []
        for folder in [os.path.join(ROOT, "examples"), *arguments.programs]:
            found = sorted(glob.glob(os.path.join(os.path.abspath(folder), "*.rmn")))
            check(bool(found), f"there are programs in {folder}")
            programs += found
        for number, program in enumerate(programs):
            source = os.path.join(work, os.path.basename(program))
            shutil.copy(program, source)
            name = os.path.basename(source)
            output = f"program{number}"
            expected = run([ramen, "run", name], work)
            built = run([boxobox, "build", name, "-o", output], work, env)
            if check(built[0] == 0, f"build {name}", text(built)):
                got = run([os.path.join(work, output)], work, env)
                check(got == expected, f"{name} prints what `ramen run` prints",
                      "ramen run: " + text(expected) + "\nbuilt: " + text(got))
        print(f"compared {len(programs)} programs", flush=True)

        write(os.path.join(work, "hello.rmn"), 'fn main() -> None:\n    print("hello")\n\nmain()\n')
        done = run([boxobox, "build", "hello.rmn", "-o", "kept", "--emit-c"], work, env)
        check(done[0] == 0 and os.path.isfile(os.path.join(work, "kept.c")), "--emit-c", text(done))
        done = run([boxobox, "build", "hello.rmn", "-o", "ran", "--run"], work, env)
        check(done[:2] == (0, b"hello\n"), "--run", text(done))
        done = run([boxobox, "build", "hello.rmn", "--target", "windows", "-o", "w.exe"], work, env)
        ok = check(done[0] == 0, "--target windows", text(done))
        if ok:
            with open(os.path.join(work, "w.exe"), "rb") as file:
                check(file.read(2) == b"MZ", "--target windows makes a Windows program")

        write(os.path.join(work, "wrong.rmn"),
              'fn main() -> None:\n    let x: int = "a"\n    print(x)\n\nmain()\n')
        done = run([boxobox, "build", "wrong.rmn"], work, env)
        check(done[0] == 1 and b"TypeError" in done[2] and b"Traceback" not in done[2]
              and not os.path.exists(os.path.join(work, "wrong")), "a type error", text(done))

        write(os.path.join(work, "deep.rmn"), "fn main() -> None:\n    let x = " + "(" * 400
              + "1" + " + 1)" * 400 + "\n    print(x)\n\nmain()\n")
        done = run([boxobox, "build", "deep.rmn", "--run"], work, env)
        check(done[:2] == (0, b"401\n"), "400 brackets inside each other", text(done))

        done = run([boxobox, "build", "hello.rmn", "-o", "no-zig"], work, {**env, "PATH": work})
        check(done[0] == 1 and b"zig is not installed" in done[2] and b"Traceback" not in done[2],
              "zig missing", text(done))

        removed = run(["sh", os.path.join(home, ".local", "share", "boxobox-compiler",
                                          "uninstall.sh")], clean,
                      {"HOME": home, "PATH": "/usr/bin:/bin"})
        check(removed[0] == 0 and not os.path.lexists(boxobox)
              and not os.path.exists(os.path.join(home, ".local", "share", "boxobox-compiler")),
              "uninstall.sh", text(removed))
    return report()


def report():
    print(f"check_release: {len(failures)} failed: {', '.join(failures)}" if failures
          else "check_release: everything passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
