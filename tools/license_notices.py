"""Put the license notices of everything inside the standalone `boxobox` into app/licenses/.

    python tools/license_notices.py COLLECT-00.toc app

Run by tools/build_release.sh with the Python of its build environment. PyInstaller's COLLECT
list says which file every bundled library was copied from; the Debian package of that file has
its license text. A library with no known notice stops the build. Debian or Ubuntu only.

Python's own texts are in tools/licenses/: the copy does not depend on how the building Python
was installed. LICENSE.txt and the copyright file are Ubuntu's (python3.12), the third file has
the notices of CPython's source that they leave out.
"""

import ast
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYTHON = (3, 12)  # the version tools/licenses/ is for
COMMON = "/usr/share/common-licenses/"


def fail(message):
    sys.exit(f"license_notices: {message}")


def installed_license(package, name):
    """The license file of a Python package in this environment."""
    for file in importlib.metadata.files(package) or ():
        if file.name == name and ".dist-info" in str(file):
            return str(file.locate())
    fail(f"{package} has no {name}")


def debian_package(path):
    """The Debian package that owns `path`, or None."""
    tried = []
    for candidate in (path, os.path.realpath(path)):
        # /lib is a link to /usr/lib: dpkg may know the file by either name
        other = candidate[4:] if candidate.startswith("/usr/") else "/usr" + candidate
        tried += [candidate, other]
    for candidate in tried:
        done = subprocess.run(["dpkg", "-S", candidate], capture_output=True, text=True)
        if done.returncode == 0:
            return done.stdout.split(":")[0]
    return None


def main():
    if len(sys.argv) != 3:
        fail("usage: license_notices.py COLLECT-00.toc app-folder")
    if sys.version_info[:2] != PYTHON:
        fail(f"build with Python {PYTHON[0]}.{PYTHON[1]}: tools/licenses/ is for that version")
    with open(sys.argv[1], encoding="utf-8") as file:
        collected = ast.literal_eval(file.read())[0]
    folder = os.path.join(sys.argv[2], "licenses")
    os.makedirs(folder)

    index = []  # (what it covers, file)

    def add(covers, name, source):
        if not os.path.isfile(os.path.join(folder, name)):
            shutil.copyfile(source, os.path.join(folder, name))
        index.append((covers, name))

    add("BOXoBOX", "BOXoBOX-LICENSE.txt", os.path.join(ROOT, "LICENSE"))
    add("RAMEN (the language)", "RAMEN-LICENSE.txt", installed_license("ramen-lang", "LICENSE"))
    add("PyInstaller (the start of the program)", "PyInstaller-COPYING.txt",
        installed_license("pyinstaller", "COPYING.txt"))
    for kind in ("LICENSE", "copyright", "more"):
        add("Python, its modules and the code inside them", f"Python-{kind}.txt",
            os.path.join(ROOT, "tools", "licenses", f"CPython-3.12-{kind}.txt"))

    for name, source, kind in sorted(collected):
        if kind not in ("BINARY", "EXTENSION"):
            continue
        if "lib-dynload" in source.split(os.sep) or os.path.basename(name).startswith("libpython"):
            continue  # part of Python, covered above
        package = debian_package(source)
        notice = f"/usr/share/doc/{package}/copyright"
        if package is None or not os.path.isfile(notice):
            fail(f"no license notice for {name} (from {source})")
        add(name, f"{package}-copyright.txt", notice)

    # Debian's files name the long license texts instead of repeating them
    for name in sorted({file for _, file in index}):
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as file:
            named = re.findall(re.escape(COMMON) + r"([A-Za-z0-9.+-]+)", file.read())
        for license_name in sorted({n.rstrip(".") for n in named}):
            if not os.path.isfile(COMMON + license_name):
                fail(f"{name} names {COMMON}{license_name}, which is not there")
            add(f"named in {name}", f"common-{license_name}.txt", COMMON + license_name)

    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8", newline="\n") as file:
        file.write("License notices of what is inside this program.\n\n")
        for covers, name in index:
            file.write(f"{covers}: {name}\n")
    print(f"license notices: {len(os.listdir(folder)) - 1} files")


if __name__ == "__main__":
    main()
