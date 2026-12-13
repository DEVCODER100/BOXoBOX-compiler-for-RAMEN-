# BOXoBOX

**BOXoBOX is the compiler of the [RAMEN](https://github.com/DEVCODER100/ramen-lang) programming
language.** It turns a RAMEN program into C and builds a native program with
[zig](https://ziglang.org) (`zig cc`). This is version **0.2.0**, and it **compiles RAMEN v0.9.1**.

```bash
boxobox build hello.rmn -o hello        # make a program (Linux, or --target windows)
boxobox build hello.rmn --run           # build it and run it
boxobox build hello.rmn --emit-c        # also keep the C file
```

The program prints exactly what `ramen run --ir hello.rmn` prints: the same text, the same error
messages, the same exit code. That is what the tests check, byte for byte.

## Download and install

For Linux x86_64 (glibc 2.35 or newer: Ubuntu 22.04, Linux Mint 21 and later). You do not need
Python. You do need **zig 0.17.1**, which is not included.

**From a release:** download `boxobox-compiler-linux-x86_64.tar.gz` from the
[latest release](https://github.com/DEVCODER100/BOXoBOX-compiler-for-RAMEN-/releases/latest), then:

```bash
tar -xzf boxobox-compiler-linux-x86_64.tar.gz
cd boxobox-compiler-linux-x86_64
./install.sh
```

The `.sha256` file next to it checks the download: `sha256sum -c
boxobox-compiler-linux-x86_64.tar.gz.sha256`.

**From a git clone:** the script downloads the latest release and checks its SHA256.

```bash
git clone https://github.com/DEVCODER100/BOXoBOX-compiler-for-RAMEN-.git BOXoBOX
cd BOXoBOX
./install.sh
```

The program goes to `~/.local/share/boxobox-compiler/` and the command to `~/.local/bin/boxobox`.
No `sudo`. If another `boxobox` is already there (a `pip` install, for example), the script stops;
`./install.sh --force` replaces it. The `boxobox` command of the BOXoBOX Studio app is replaced
without `--force`.

**zig:** download the Linux x86_64 archive of 0.17.1 from <https://ziglang.org/download/>, unpack it
(for example into `~/.local/`) and link it into your PATH, or set `RAMEN_ZIG` to the full path of the
`zig` program:

```bash
ln -s ~/.local/THE-ZIG-FOLDER/zig ~/.local/bin/zig
```

**Check it:**

```bash
boxobox --version                              # BOXoBOX (compiles RAMEN 0.9.1)
boxobox build examples/hello.rmn --run         # in a clone; prints: hello
```

**Remove it:** `sh ~/.local/share/boxobox-compiler/uninstall.sh`

The program contains Python, OpenSSL and other libraries. Their license notices are in
`app/licenses/` of the release, and in `~/.local/share/boxobox-compiler/app/licenses/`.

`ramen build` of RAMEN 0.9.1 and newer uses this command. To work on BOXoBOX itself, install it
from source as described below.

## What it compiles

`int`, `float`, `bool`, `str`, `list[T]`, `Option[T]`, `Result[T, E]` (also inside each other),
functions and recursion, `if`/`while`/`for`, `match` on `Some`/`None`/`Ok`/`Err` and on literals,
`print`, and the usual built-ins. Strings and lists are reference counted: a program that ends
holds no memory. A compiled program may hold 1024 MB at one time (`--memory-limit MB` sets another
number) and stops with a RAMEN error past that. Not compiled yet: classes, dicts, f-strings, file-level
variables, slices, list comprehensions, `in` / `not in`, `try`/`raise`/`assert`, the standard library modules,
Python imports and functions from another file. `ramen check file.rmn --native` says which functions
can be compiled, and why not. The design is
in [`CBACKEND.md`](CBACKEND.md); design documents are in [`docs/reports/`](docs/reports/).

## It depends on ramen-lang, and does not copy it

The lexer, parser, checker, typed tree, IR, lowering, verifier and IR interpreter are **the
language** and stay in the ramen-lang repo. BOXoBOX imports them (`import lower`, `import
irinterp`, ...). Install the language first.

Next to each other:

```text
~/Projects/ramen-lang      the language (master)
~/Projects/BOXoBOX         this repo
```

```bash
cd ~/Projects
git clone https://github.com/DEVCODER100/ramen-lang.git
git clone https://github.com/DEVCODER100/BOXoBOX-compiler-for-RAMEN-.git BOXoBOX
cd BOXoBOX
python3 -m venv .venv && source .venv/bin/activate
pip install -e ../ramen-lang          # the language, from the checkout next to this repo
pip install -e . --no-deps            # BOXoBOX itself
export PATH="$HOME/.local/bin:$PATH"  # where zig is (see below)
```

`pyproject.toml` pins the dependency to the ramen-lang commit of version 0.9.1 (`e7b125c`), the
version BOXoBOX 0.2.0 compiles; `pip install -e ../ramen-lang` is what you use while both repos
are being worked on.

RAMEN from v0.9.0 on has no compiler of its own: its `ramen build` calls the installed BOXoBOX, so
the two are installed together as above.

You also need **zig 0.17.1** and, for the memory-checking tests, `gcc`. Unpack zig from
ziglang.org/download and put its folder on your PATH. `pip install ziglang==0.17.1` has it too, but
does not put `zig` on the PATH: set `RAMEN_ZIG` to the `zig` file inside the installed package:

```bash
export RAMEN_ZIG="$(python -c 'import os, ziglang; print(os.path.join(os.path.dirname(ziglang.__file__), "zig"))')"
```

## First build

A program starts in `fn main() -> None:`. Save this as `hello.rmn`:

```text
fn main() -> None:
    print("hello")
```

```bash
boxobox build hello.rmn --run           # prints: hello
```

## Release

```bash
tools/build_release.sh                  # dist/boxobox-compiler-linux-x86_64.tar.gz and .sha256
python tools/check_release.py dist/boxobox-compiler-linux-x86_64.tar.gz \
    --ramen .venv/bin/ramen --programs ../ramen-lang/tests/native
```

`check_release.py` installs the built release into a temporary HOME and compares every program with
`ramen run`; the `ramen` you give it must be the version that BOXoBOX compiles. A program built on
your computer needs a glibc as new as yours; the released one is built on ubuntu-22.04.
`.github/workflows/release.yml` does both on a `v*` tag and makes the release. Run `long.yml` first
(see CI).

## Tests

**On Linux, run them through ramen-lang's chunked runner** (one test file, or 200 random
programs, at a time, each under a hard 4 GB memory limit; never as one big process):

```bash
pip install setuptools wheel          # the packaging test builds wheels; without these it is skipped
python ../ramen-lang/tools/run_chunked.py tests --root .
python ../ramen-lang/tools/run_chunked.py random --root . --seeds 2000 --kind lists
```

On GitHub and on Windows they run the plain way:

```bash
python -m unittest discover -s boxtests -t .
```

The tests use the **language's own** `tests/native/` programs and test helpers from the ramen-lang
checkout (it is found as `../ramen-lang`, or from the environment variable `RAMEN_LANG_DIR`, or from
the folder the installed `ramen` comes from). Nothing is copied. `boxtests/` has the differential
tests (compiled output against `ramen run --ir`), the memory tests (a self-checking build, and gcc's
AddressSanitizer), the runtime tests, and the random-program tests.

Long random run, before every release (the rule: 2,000 programs or more of each kind, 0 disagreements):

```bash
python ../ramen-lang/tools/run_chunked.py random --root . --seeds 2000                  # numbers
python ../ramen-lang/tools/run_chunked.py random --root . --seeds 2000 --kind lists     # strings and lists
python ../ramen-lang/tools/run_chunked.py random --root . --seeds 2000 --kind options   # Option and Result
python ../ramen-lang/tools/run_chunked.py random --root . --seeds 2000 --kind options --asan
python benchmark_c.py                             # the speed table of all engines
```

## CI

`.github/workflows/tests.yml` runs the tests on Linux and Windows, **only when started by hand**, in
two parts per system, with a short run (300 programs) of the big random test:

```bash
gh workflow run tests.yml --ref master -f ramen_lang_ref=master
```

**Before tagging a release**, also run the long tests, all 2,000 of the big test and 2,000 random
programs of each kind (about an hour and a half of GitHub minutes), and wait for green:

```bash
gh workflow run long.yml --ref master -f ramen_lang_ref=master
```

`ramen_lang_ref` is the ramen-lang branch or tag to test against. ramen-lang is public, so the
workflows need no secret.

## History

The history of the compiler files (from `cbackend.py` in the first C backend commit, v0.5.0) was
extracted from ramen-lang with `git filter-repo`: `git log --follow boxobox/cbackend.py` goes back
through the old paths at the project root. BOXoBOX's own releases are `v0.1.0` and later.

## Layout

| Path | What |
|---|---|
| `boxobox/` | the package: `cbackend.py` (IR to C), `ctools.py` (zig, WSL), `build.py` and `cli.py` (the commands), `runtime/ramen_rt.h` (the C runtime) |
| `boxtests/` | the tests, the random-program generators, `wsl_driver.py` |
| `CBACKEND.md` | the design |
| `docs/reports/` | the design documents (strings and lists, memory, Option/Result) |
| `fuzz_long.py`, `benchmark_c.py` | long random run, speed table |
| `install.sh`, `uninstall.sh` | install and remove the standalone compiler |
| `tools/` | the release build and its test, the CI test runner |
| `examples/` | small programs that BOXoBOX compiles |

## License

MIT, Dev Gupta, 2026. See `LICENSE`.
