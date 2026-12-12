# BOXoBOX

**BOXoBOX is the compiler of the [RAMEN](https://github.com/DEVCODER100/ramen-lang) programming
language.** It turns a RAMEN program into C and builds a native program with
[zig](https://ziglang.org) (`zig cc`). This is version **0.1.0**, and it **compiles RAMEN v0.9.0**.

```bash
boxobox build hello.rmn -o hello        # make a program (Linux, or --target windows)
boxobox build hello.rmn --run           # build it and run it
boxobox build hello.rmn --emit-c        # also keep the C file
```

The program prints exactly what `ramen run --ir hello.rmn` prints: the same text, the same error
messages, the same exit code. That is what the tests check, byte for byte.

## What it compiles

`int`, `float`, `bool`, `str`, `list[T]`, `Option[T]`, `Result[T, E]` (also inside each other),
functions and recursion, `if`/`while`/`for`, `match` on `Some`/`None`/`Ok`/`Err` and on literals,
`print`, and the usual built-ins. Strings and lists are reference counted: a program that ends
holds no memory. A compiled program may hold 1024 MB at one time (`--memory-limit MB` sets another
number) and stops with a RAMEN error past that. Not compiled yet: classes, dicts, f-strings, file-level
variables, slices, list comprehensions, `in` / `not in`, `try`/`raise`/`assert`, the standard library modules,
Python imports and functions from another file. `ramen check file.rmn --native` says which functions
can be compiled, and why not. The design is
in [`CBACKEND.md`](CBACKEND.md); reports of each stage are in [`docs/reports/`](docs/reports/).

## It depends on ramen-lang, and does not copy it

The lexer, parser, checker, typed tree, IR, lowering, verifier and IR interpreter are **the
language** and stay in the ramen-lang repo. BOXoBOX imports them (`import lower`, `import
irinterp`, ...). Install the language first. ramen-lang is a private repo, so pip needs access to it.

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

`pyproject.toml` names the dependency `ramen-lang @ git+https://github.com/DEVCODER100/ramen-lang.git@v0.9.0`
(the tag BOXoBOX 0.1.0 compiles); `pip install -e ../ramen-lang` is what you use while both repos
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

## Tests

**On Linux, run them through ramen-lang's chunked runner** (one test file, or 200 random
programs, at a time, each under a hard 4 GB memory limit; never as one big process):

```bash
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

`ramen_lang_ref` is the ramen-lang branch or tag to test against. ramen-lang is private, so the
workflow reads it with the repository secret `RAMEN_LANG_READ_TOKEN`: a fine-grained token with
**Contents: Read-only** on `DEVCODER100/ramen-lang` and nothing else. When it expires, make a new
one and replace the secret.

## History

The history of the compiler files (from `cbackend.py` in the first C backend commit, v0.5.0) was
extracted from ramen-lang with `git filter-repo`: `git log --follow boxobox/cbackend.py` goes back
through the old paths at the project root. The ramen-lang tags are kept here as
`ramen-lang-v0.5.0` to `ramen-lang-v0.8.0`. BOXoBOX's own releases are `v0.1.0` and later.

## Layout

| Path | What |
|---|---|
| `boxobox/` | the package: `cbackend.py` (IR to C), `ctools.py` (zig, WSL), `build.py` and `cli.py` (the commands), `runtime/ramen_rt.h` (the C runtime) |
| `boxtests/` | the tests, the random-program generators, `wsl_driver.py` |
| `CBACKEND.md` | the design |
| `docs/reports/` | the stage reports and designs (C backend, strings and lists, memory, Option/Result) |
| `LOG.md` | decisions and where to find the compiler bugs H1 to H20 |
| `fuzz_long.py`, `benchmark_c.py` | long random run, speed table |

## License

MIT, Dev Gupta, 2026. See `LICENSE`.
