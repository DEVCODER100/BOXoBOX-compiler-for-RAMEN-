# RAMEN C backend: design (Step 4, part 4a)

Status: **ACCEPTED** (2026-12-07), **implemented in part 4a** (section 10 lists what changed while building). The author accepted every recommendation in section 9,
including 5g, with one correction now in section 1: the call site (for the trail and for
`too_deep`) is recorded by the **caller**, not the callee.

> **Where the code is (Step 8a, 2026-12-12).** The compiler is the package `boxobox/`:
> `cbackend.py`, `ctools.py`, `build.py` (`parse_build`, `build_file`, `run_built`: what used
> to be in `ramen.py`), `cli.py` (the `boxobox` command), `runtime/ramen_rt.h` and
> `runtime/test_rt.c`. Its tests are in `tests/boxobox/` (the C tests, the random-program
> generators, `asan.py`, `bigfuzz.py`, `wsl_driver.py`, `c_reproducers/`). The dependency goes one
> way: `boxobox` imports the language (`lower`, `irinterp`, `checker`, `ramen` ...); the language
> does not import `boxobox`, except that `ramen build` calls `boxobox.build.command` and, if
> the package is missing, says "Install BOXoBOX to build native programs". Older sections below
> say `cbackend.py` and `runtime/ramen_rt.h`: read `boxobox/` in front of them.

## 0. What this step does, in one picture

```
source (.rmn) -> lexer -> parser -> checker -> typed tree -> IR
                                                            |
                                                            +-> IR interpreter (the reference)
                                                            +-> C code -> zig cc -> .exe   (this step)
```

`ramen build file.rmn` turns the IR of `main` (and every function it calls) into one C file,
gives it to `zig cc`, and gets a real Windows program. That program must print **exactly** what
`ramen run --ir file.rmn` prints: the same stdout, the same error text, the same exit code.

Part 4a only does the **numeric core**: `int` (i64), `float` (f64), `bool`, unit (`-> None`), and
the 38 IR instructions that work on them:

```
copy i2f f2i round
add.i sub.i mul.i neg.i floordiv.i mod.i truediv.i
add.f sub.f mul.f neg.f div.f floordiv.f mod.f
lt.i le.i gt.i ge.i  lt.f le.f gt.f ge.f  eq ne not
call print range.len
jump branch ret trap          (the 4 terminators)
```

Anything else (a `str`, `list`, `option` or `result` slot, or any other instruction) gives
"the C backend does not support X yet". I checked: **18 of the 42 programs in `tests/native/`**
use only the core (fib, gcd, collatz, primes, factorial, isqrt, power, float_average,
floor_table, nested_loops, break_continue, mutual, shadowing, short_circuit, unit_functions,
div_zero, convert_trap, deep_recursion). The other 24 use strings or lists and must get a
clear refusal.

Baseline at the start of 4a (master, v0.4.0): **634 tests passed, 2,158 subtests, `compare.py`
33 same.** Zig 0.17.1 is installed (see question 5f about how it is found).

---

## 1. Output layout: one `.c` file + `boxobox/runtime/ramen_rt.h`

**What the compiler writes.** One C file per program:

```c
/* made by ramen build from fib.rmn -- do not edit */
#include "ramen_rt.h"

int64_t r_fib(int64_t n);                    /* every function declared first (mutual recursion) */

/* fn fib(n: int) -> int   (fib.rmn, line 2) */
int64_t r_fib(int64_t n) {
    bool t0; int64_t t1, t2, t3, t4, t5;     /* one C variable per IR slot */
entry:
    t0 = n < 2;
    if (t0) goto base; else goto rec;
base:
    return n;
rec:
    t1 = rt_sub_i(n, 1, 1);                   /* line 4: checked, trap site 1 */
    rt_push(2);                               /* call site 2: line 4, inside fib */
    t2 = r_fib(t1);
    rt_pop();
    ...
}

int main(void) { rt_start(); rt_push(0); r_main(); rt_pop(); return rt_finish(); }
```

**The call site belongs to the caller (corrected after review).** The line in the call trail
and the line of a `too_deep` error are the line of the *call*, which only the caller knows: the
same function can be called from many lines. So every `call` instruction is a **call site**
with its own number, and the caller does the bookkeeping around the call:

- `rt_push(site)`: if the depth is already 100, trap `too_deep` at this site's line and column
  (the message names the function being called; the error is "in" the caller, and the trail
  does not include this call, exactly like the IR interpreter). Else store the site in
  `rt_trail[depth]` and add 1 to the depth.
- `rt_pop()`: subtract 1 from the depth (after the call returns).
- Site 0 is the top-level `main()` line of the file, with caller `<program>`. (If the file has
  no `main()` line, like `ramen run --ir`, that frame is left out of the trail.)

The callee does nothing at all. A trap prints `rt_trail[0 .. depth-1]`: for each, the site's
line, its caller's name and its source line, all constants.

**The runtime header** `boxobox/runtime/ramen_rt.h` holds the small helpers every program needs: checked
`add/sub/mul/neg` (using the compiler builtins `__builtin_add_overflow` and friends), floor
division and remainder, `range.len`, `f2i`, `round`, `truediv.i`, the call-depth counter, the
trap function (prints the error and exits), and printing of ints, floats and bools.

**Why a header and not a separate library (a `.lib` or `.o`)?**
- A header is just C text that gets pasted into the program, so there is **nothing to build in
  advance** and nothing to keep in step with the zig version: `zig cc` compiles everything in
  one go.
- All helpers are `static inline`, so the C compiler can **inline them into the loop**. A
  checked add then costs a single `add` plus a `jo` (jump if overflow), not a function call.
  With a library that would need link-time optimisation.
- The runtime is small (a few hundred lines). When it grows (strings, lists, memory in
  Stages 5 and 6) it can become a `.c` file compiled next to the program, without changing
  the generated code.

C names: RAMEN functions become `r_<name>` and slots stay as they are, with a prefix if needed,
so a RAMEN function or variable called `main`, `int` or `printf` can never clash with C.

---

## 2. Runtime errors: what a compiled program prints on a trap

Today `ramen run --ir tests/native/div_zero.rmn` prints, on **stderr**, after flushing stdout:

```
Traceback (most recent call last):
  File "tests\native\div_zero.rmn", line 11, in <program>
    main()
  File "tests\native\div_zero.rmn", line 8, in main
    print(ratio(1, 0))
RuntimeError: division by zero
  --> tests\native\div_zero.rmn, line 3, column 14 (in ratio)
        return a // b
                 ^
Fix: Check the number you divide by before dividing.
```

and exits with code **1**.

**The good news: nearly all of this is known when the program is built.** Every trap site (one
instruction that can trap) has a fixed line, column, function name, source line, `^` position
and `Fix:` text. `ramen.py` chooses the fix from words in the message, and those words do not
depend on the numbers in it. So the compiler can work all of that out once, and put it in the C
file as a table of string constants. Only two things are known only at run time:

1. **The numbers in a message**: the `x` in `cannot turn inf into an int`, the `f` in
   `does 'down' ever stop?` (the function name is also known at build time). The runtime fills
   them in.
2. **The call trail**: which calls are open when the trap happens.

**The call trail is cheap here.** We need a depth counter anyway, for the 100-deep limit. The
trail is one more line next to it, done by the **caller** at the call site:
`rt_trail[rt_depth] = SITE_ID;` (an array of 100 small numbers; section 1). That is **one extra
store per call**, with no memory allocation. Each call site's
line, caller name and source text are, again, constants in the table. I expect it to cost a
few percent at most on `fib(30)`, which is the worst case (a program that does nothing but
call). I will measure it in the speed report.

| Level | What matches | Cost in the compiled program |
|---|---|---|
| A | message, line, column, exit code 1 | nothing worth mentioning |
| B | + `-->` line, function name, source line with `^`, `Fix:` | a table of strings (a few hundred bytes for each trap site) |
| C | + the whole `Traceback` with every call | + one store per call (next to the depth counter we need anyway) |

**Recommendation: level C, everything byte for byte the same as `ramen run --ir`.** Then the
tests are simple ("stderr must be equal") and you never get a different error from the `.exe`.
For speed measurements, the flag `--bench-no-positions` (section 5g) can turn the positions and
the trail off; the default keeps them on.

**The one real difference: the file name.** `ramen.py` prints the file **relative to the folder
you are in when you run it** (`tests\native\div_zero.rmn`), or the full path when the file is
not under that folder. An `.exe` can be copied anywhere and run from anywhere. Options:

- **(a, recommended)** Put the full path of the source file in the `.exe` (from build time).
  At run time, do the same as `ramen.py`: if the path starts with the current folder, print it
  relative, else print it in full. That is about 20 lines of C (`GetCurrentDirectoryW` and a
  comparison that ignores upper/lower case, like Windows does), and it matches `ramen run --ir`
  exactly in all the tests.
- (b) Always print the path exactly as it was given to `ramen build`. Simpler, but it differs
  from the interpreter when you run the `.exe` from another folder.

The **source lines** shown under the error are copied into the `.exe` at build time. If you edit
the `.rmn` file after building, the `.exe` still shows the old line (which is the code it really
runs, so that is the honest answer).

**Exit code**: 1 on a trap, 0 otherwise, like `ramen run`.

---

## 3. Float printing: exactly Python's `repr`

RAMEN prints a float like Python's `repr`: the **shortest** text that reads back to the same
number, laid out with Python's rules. C's `printf("%g")` does not do that (`0.1` with 17 digits
is `0.10000000000000001`; `%g` gives 6 digits, so it loses information).

**Step 1: find the shortest digits.** For `p = 1, 2, ..., 17`: print with `snprintf("%.*e",
p - 1, x)`, read it back with `strtod`; the first `p` that gives back exactly `x` is the shortest.
(17 digits always work for a double.)

There is one rare trap in this simple loop: near a power of two the gap between doubles is
smaller on one side, and the *correctly rounded* `p`-digit text can miss while its **neighbour**
(last digit one up or one down) reads back fine. Python would print that neighbour. So for each
`p` I also try the two neighbours, and keep the one closest to `x`. The test below decides
whether that is enough. If it is not, the fallback is to put a known shortest-float algorithm
(Ryu, about 1,000 lines of public-domain C) into the runtime.

**Step 2: lay it out like Python.** With the digits `d1 d2 ... dn` and the decimal exponent `e`
(the number is `d1.d2...dn x 10^e`):
- if `-4 <= e < 16`: plain notation, and add `.0` if there is no fraction
  (`2.0`, `0.0001`, `1000000000000000.0`, `0.1`);
- else scientific: `d1.d2...dn` (no `.0` when there is one digit), then `e`, a sign, and at
  least 2 exponent digits (`1e+16`, `1e-05`, `1.5e+300`, `5e-324`);
- the special values: `inf`, `-inf`, `nan` (Python never prints `-nan`), `-0.0`.

The same function is used for trap messages (`cannot turn inf into an int`,
`cannot round nan`), so errors print floats the same way too.

**How it is tested** (in step 1, before any code generation):
- A tiny C test program `boxobox/runtime/test_rt.c`, built by `zig cc` from the Python tests. It reads
  doubles as **16 hex digits of their bits** (so nothing is lost on the way) and prints its repr
  of each one.
- Python makes the expected text with `repr(struct.unpack('<d', bits)[0])`.
- Values: a fixed list (`0.1`, `0.2`, `0.3`, `1/3`, `1e16`, `1e15`, `9999999999999998.0`,
  `1e-4`, `1e-5`, `1e22`, `1e23`, `inf`, `-inf`, `nan`, `-0.0`, `0.0`, `5e-324`, `2.2250738585072014e-308`,
  `1.7976931348623157e308`, `2**53`, `2**53 + 2`, every power of two from `2**-1074` to `2**1023`,
  and every power of ten from `1e-320` to `1e308`), plus **1,000,000 random bit patterns**
  (fixed seed) and 100,000 random "nice" numbers (short decimals like `12.5`, `0.07`). One run
  of the C program handles all of them at once, so the test takes a few seconds.

---

## 4. Integer details

All checked arithmetic is done **without undefined behaviour** (in C, a signed overflow is
"undefined behaviour": the compiler may assume it never happens and do strange things):

| Instruction | How |
|---|---|
| `add.i sub.i mul.i` | `__builtin_add_overflow(a, b, &r)` (and `sub`, `mul`): true means overflow, then trap |
| `neg.i` | `__builtin_sub_overflow(0, a, &r)`: `-MIN` traps |
| `floordiv.i` | `b == 0` traps `div_zero`; `a == MIN && b == -1` traps `overflow`; then `q = a / b`, and `q - 1` if the remainder is not 0 and has the other sign than `b` |
| `mod.i` | `b == 0` traps `div_zero`; **`b == -1` gives 0 without dividing** (`MIN % -1` is undefined in C, even though the answer is 0); then `r = a % b`, and `r + b` if `r` is not 0 and has the other sign than `b` |
| `range.len` | `step == 0` traps `range_step`; the length is counted in **unsigned 64-bit** arithmetic (`range(MIN, MAX)` has 2^64 - 1 numbers, which does not fit in an i64); more than **1,000,000** traps `range_big` (exactly 1,000,000 is fine) |
| `f2i` (`int(x)`) | first nan/inf traps `convert` (`cannot turn nan into an int`), then the range: it fits only if `-2^63 <= x < 2^63` (both are exact doubles), else `overflow`; then the C cast (now safe) cuts toward zero |
| `round` | nan/inf traps `convert` (`cannot round inf`); `nearbyint` (halves go to the even number, like Python); then the same range check; then the cast |
| constants | `INT64_MIN` is written `(-9223372036854775807 - 1)` (C has no way to write that literal directly); floats as **hex floats** (`0x1.999999999999ap-4 /* 0.1 */`) so no digit is lost; `INFINITY`, `NAN`, `-0.0` |

**`truediv.i` (int `/` int) is the hidden big item.** Python gives the **exactly rounded**
quotient of two ints, and `(double)a / (double)b` is only the same when both fit in 53 bits
(`|a|, |b| <= 2^53`). Above that, converting first rounds twice. Real example (checked in
Python): `9007199254740993 / 3` is `3002399751580331.0`, but
`float(9007199254740993) / 3.0` is `3002399751580330.5`. Plan:
- fast path: both `|a|` and `|b|` are at most 2^53, so use the plain double division (exactly what
  Python does there);
- slow path: an exact long division with `unsigned __int128` (shift `|a|` up, divide, keep a
  "sticky" bit for the remainder), then round half to even to 53 bits, then put the sign back.
  About 40 lines, and tested against Python on 200,000 random big pairs (and edges:
  `MIN / -1`, `MIN / 1`, `MAX / 3`, powers of two).

This is more work than the rest of the integer rules, but not "much bigger than expected".

**`floordiv.f` and `mod.f`** are ported **line for line from CPython's `float_divmod`** (not
`floor(x / y)`, which is wrong for some numbers): `fmod`, the sign of the remainder follows the
divisor, a zero remainder gets the divisor's sign with `copysign`, and the floor of the quotient
is adjusted. Division by `0.0` **and** `-0.0` traps `div_zero`. Tested against Python on random
pairs including negatives, `-0.0`, `inf`, `nan` and huge values.

**Printing ints**: our own small routine (not `printf("%lld")`), so `INT64_MIN` and every other
value prints the same on every C library.

**stdout and stderr order.** stdout gets a big buffer (fast: `print` in a loop does not call
Windows for every line). Before an error is written to stderr, stdout is **flushed**, exactly
as `ramen.py` does (`sys.stdout.flush()` before `print_problem`). So in a terminal, the output
comes first and then the error, in the right order. At the normal end the buffer is flushed too.
**Line ends**: Python on Windows writes `\r\n` for each `print` (I checked: `a\r\n`), and C's
stdout in text mode does the same, so the bytes are equal. A test checks the bytes.

**The 100-deep call limit**: the counter starts at 0; calling `main` is the first call; a call
when the depth is already 100 traps `too_deep` at the call's line and column, with the name of
the function being called. 100 C frames are tiny, so the C stack can never overflow.

---

## 5. The build command

```
ramen build file.rmn               -> file.exe (next to where you are, named after the file)
ramen build file.rmn -o out.exe    -> out.exe
ramen build file.rmn --emit-c      -> also keeps file.c next to the .exe
ramen build file.rmn --run         -> builds, then runs it (its exit code becomes ramen's)
```

**a. What happens.** check -> lower -> "is this in the numeric core?" -> write the C file into a
temporary folder (with a copy of `ramen_rt.h` next to it, so no `-I` path with spaces is
needed) -> run `zig cc` -> move the `.exe` to its place -> delete the temporary folder (but see
d).

**b. Compile flags.**
```
zig cc -std=c11 -O2 -mcpu=baseline -ffp-contract=off -fno-fast-math
       -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Werror=implicit-function-declaration
       -Wno-unused-label -Wno-unused-variable -Wno-unused-but-set-variable
       program.c -o program.exe
```
- `-O2`: optimised.
- `-mcpu=baseline`: the `.exe` runs on any 64-bit PC, not only this one (zig's default is "this
  CPU"). It is a little slower; your choice (question 5c).
- `-ffp-contract=off -fno-fast-math`: the C compiler may not fuse `a * b + c` into one
  instruction or reorder float maths. Both would change the last bit of results, so the output
  would differ from Python.
- warnings: the generated C must compile with **no warnings at all** (a test checks the
  compiler printed nothing). Unused labels and variables are switched off, because the code
  generator makes many harmless ones.
- **No undefined behaviour**: signed overflow is never left to C (the builtins above), division
  is always checked first, float -> int is range-checked before the cast. In the tests, the
  helper tests also build with `-fsanitize=undefined -fsanitize-trap=undefined`, which makes any
  undefined behaviour crash at once instead of passing quietly.

**c. Every command is an argument list**: `subprocess.run([zig, "cc", ..., c_path, "-o", exe_path])`,
never one string through a shell, because your folder `RAMEN(my own programming lang)` has
spaces and brackets.

**d. Errors**, each with a clear message and exit code 1:
- zig is not found: say how to install it (winget, or the zip).
- the program is not in the numeric core: "the C backend does not support strings yet (line 7,
  in greet)", naming the first thing found (question 7a and 7b).
- `main` is missing or cannot be lowered: the same message `ramen run --ir` gives.
- `zig cc` fails on our C: that is **a bug in the backend**, not in your program. Say so, show
  the C compiler's message, and **keep the `.c` file** (its path is printed).

**e. Build time.** zig compiles its own copy of the C library the **first time** (that can take
tens of seconds) and caches it. After that a build takes well under a second. The report gives
both numbers ("cold" and "warm").

**f. How zig is found.** On this PC, winget installed zig but `zig` was **not** on the PATH of
your terminal or of mine (I found it by its full path,
`%LOCALAPPDATA%\Microsoft\WinGet\Packages\zig.zig_...\zig.exe`). A new terminal or a restart
may fix it, but to be safe I propose this order:
1. the environment variable `RAMEN_ZIG` (a full path to `zig.exe`), if it is set;
2. `zig` on the PATH;
3. the winget package folder above (only `zig.exe` files under `zig.zig_*`).

If none is found: the "zig missing" message. (Question 5f.)

**g. Benchmark-only switches (the author's rule, 2026-12-07).** Three groups of checks can each
be switched off with a build flag, **for speed measurements only**. All three are **on by
default**; a normal `ramen build` never turns any of them off.

```
ramen build file.rmn --bench-no-overflow    -> add/sub/mul/neg.i wrap around instead of trapping
ramen build file.rmn --bench-no-positions   -> a trap prints only the message (level A of section 2)
ramen build file.rmn --bench-no-frozen      -> writes to frozen lists are not checked (Stage 5)
```

- Each flag becomes one C macro (`RAMEN_NO_OVERFLOW_CHECKS`, `RAMEN_NO_POSITIONS`,
  `RAMEN_NO_FROZEN_CHECKS`) passed with `-D`, so the generated `.c` file is the same; only
  `ramen_rt.h` changes what the helpers do.
- **No undefined behaviour even with the flags.** `--bench-no-overflow` wraps (the result of
  `__builtin_add_overflow` is used and the flag ignored), it never leaves signed overflow to C.
  Checks that protect against undefined behaviour or a crash stay on: division by zero,
  `MIN // -1` (a hardware crash on x86) and the `f2i` range check.
- `--bench-no-positions` replaces the earlier `--no-trail` idea: it drops the `-->` line, the
  source line, `Fix:` and the call trail, but keeps the message and exit code 1.
- `--bench-no-frozen` has nothing to switch off in part 4a (no lists yet). It is accepted and
  does nothing until Stage 5 adds lists.
- When any flag is used, `ramen build` prints a warning on stderr ("benchmark build: overflow
  checks are off, results may differ from ramen run"). The differential tests build only with
  the defaults; one extra test per flag checks that the flag really removes the check.

**h. Windows blocks our .exe files here: Linux through WSL for the tests (the author's
decision, 2026-12-07).** Windows **Smart App Control** is on on this PC, and it refuses to start
any program that is not signed (`WinError 4551`; RESEARCH_LOG.md). So:

- `ramen build` still makes a **Windows `.exe` by default**. A new flag `--target linux` makes a
  **Linux program** (`x86_64-linux-musl`, one static file with no `.exe`), built by the same
  Windows zig. `--run` with `--target linux` starts it through WSL.
- The runtime works on both: the only differences are behind `#ifdef _WIN32` (the current
  folder, and `isatty`).
- For a Linux build, the full path saved in the program is the WSL form of the file's path
  (`D:\RAMEN(...)\x.rmn` becomes `/mnt/d/RAMEN(...)/x.rmn`), so the error shows the same file
  name that `python3 ramen.py` shows inside WSL.
- **The tests run both sides inside WSL**: `wsl --cd <project> --exec python3 ramen.py run --ir
  <file>` and `wsl --cd <project> --exec ./<program>`, from the same folder, and demand **the
  same bytes** on stdout and stderr, and the same exit code. (`--exec` runs the program directly,
  with no shell, so the spaces and brackets in the folder name are safe.)
- The Windows build is still checked in every test: it must **compile with no warnings**. Where
  Windows allows it to run (not on this PC), the tests run it too and compare it with
  `ramen run --ir` on Windows; here they skip that part and say why.
- Tests that need WSL skip with a clear message when WSL, Ubuntu or `python3` is missing.

---

## 6. Tests

All new tests that need zig **skip** with the message "zig is not installed (winget install -e
--id zig.zig)" when it is missing. I will also check myself that **0 are skipped** on this PC
(a skipped test looks green).

1. **Runtime helper tests** (`tests/boxobox/test_c_runtime.py`): `boxobox/runtime/test_rt.c` is built once by
   zig and fed many values; Python computes the expected answers. Overflow edges of every
   checked op, floor division and remainder on all sign combinations and `MIN`/`-1`/`0`,
   `range.len` edges, `f2i`/`round` edges, `truediv.i`, `floordiv.f`/`mod.f`, float printing
   (section 3).
2. **Differential tests** (`tests/boxobox/test_c_backend.py`): for **every program in `tests/native/`**
   that is in the numeric core (18 today; the test finds them itself, so new ones join
   automatically), run `python ramen.py run --ir <path>` and the built `.exe`, both from the
   project folder with the same path, and demand **the same stdout, stderr and exit code, byte
   for byte**. Every program that is *not* in the core must give the "does not support" message
   (no crash, no C compile).
3. **New `tests/native` programs** (also run by the old three-engine tests): one using `ge.f`,
   `le.f`, `neg.i` and `ge.s` (`ge.s` is a string compare, so this one is *outside* the C core and
   will check the refusal; I propose a second, numeric one with the first three), INT_MIN
   cases, nan/inf/-0.0 printing, and the 100-deep recursion trap (exists: `deep_recursion.rmn`).
4. **One merged-streams test**: stdout and stderr into the same pipe, to prove the output comes
   before the error.
4b. **Call sites (asked for in review)**: a new `tests/native` program where one function is
   called from two different lines and traps, and a recursive function whose trap happens a few
   calls deep, so the traceback must show the right line for every frame. Run on all four
   engines (tree walker, VM, IR interpreter, `.exe`) and the stderr must match.
5. **Random programs**: the numeric generators of `tests/test_ir_fuzz.py` (450 expression
   programs, 120 loop programs: 570 in total, fixed seeds), compared with the IR interpreter.
   Building 570 `.exe` files one by one would take minutes, so I propose (question 6) to put a
   **batch of programs into one C file** (each with its own prefix, `p17_main`...), compile it
   once, and run the `.exe` with the program number as an argument. Each run is a fresh process,
   so the call counter and the trail start clean.

---

## 7. Two small choices I found

**a. Functions that `main` does not call.** If a file has a string function that `main` never
calls, should `ramen build` (recommended) **only compile `main` and what it calls** (like
`ramen run --ir`, which only runs `main`), or refuse the whole file?

**b. Lines for "not supported" messages.** In the IR only instructions that can trap carry a
line. A `str` slot or a `tostr` has none. Options:
- (recommended) say the function and the first line known nearby (the nearest instruction
  above it with a line, else the function's own `fn` line): "does not support strings yet (in
  greet, line 7)". **No change to the IR.**
- or make lowering put a line on every instruction. That is more exact, but it changes the
  `ramen ir` text of every program (many more `@ line` notes) and some IR tests.

---

## 8. What is NOT in part 4a

Everything of Stages 5 to 7 (strings and lists, memory management, Option/Result/`match`) came later, see sections 13 to 15. Still not there:
program arguments, top-level statements other than the `main()` call (like `ramen run --ir`,
only `main` runs), Linux/macOS builds, and other targets.

---

## 9. Questions for you

Please answer each one (for example "1 yes, 2 yes, 3 yes, ...").

1. **Layout**: one `.c` file per program + `boxobox/runtime/ramen_rt.h` with `static inline` helpers.
   *Recommend yes.*
2. **Errors**: level C, **everything the same as `ramen run --ir`** (traceback, message, `-->` line,
   the source line with `^`, `Fix:`, exit code 1), byte for byte on stderr, with stdout flushed
   first. And the file name: **(a)** full path saved in the `.exe`, shown relative to the
   current folder like `ramen.py`, or (b) the path as given to `ramen build`.
   *Recommend level C with (a).*
3. **Float printing**: the `snprintf`/`strtod` shortest loop (with the neighbour check) + Python's
   layout rules, tested on the fixed list + 1,000,000 random doubles. If any value disagrees, I
   stop and propose putting Ryu into the runtime instead. *Recommend yes.*
4. **Integers**: as in section 4, including the exact `truediv.i` (fast path + `__int128` slow
   path) and `floordiv.f`/`mod.f` ported from CPython. *Recommend yes.*
5. **Build command**:
   a. `ramen build file.rmn [-o out.exe] [--emit-c] [--run]`, default name `file.exe` in the
      current folder, and `--emit-c` puts `file.c` next to the `.exe`. *Recommend yes.*
   b. The flags of section 5b, warnings = errors in the tests. *Recommend yes.*
   c. `-mcpu=baseline` (runs on any 64-bit PC, a little slower) or zig's default (this CPU
      only, a little faster)? *Recommend baseline.*
   f. Finding zig: `RAMEN_ZIG`, then PATH, then the winget folder. *Recommend yes.*
   g. (Already decided by you: checks can be switched off for benchmarks, on by default.)
      Are the names in section 5g fine, and is keeping division and `f2i` checks on fine?
      *Recommend yes.*
6. **Tests**: as in section 6, including running the random programs in **batches in one `.exe`**.
   *Recommend yes.*
7. a. Compile only `main` and what it calls. *Recommend yes.*
   b. "Near line N" for not-supported messages, no IR change. *Recommend yes.*

After your answers I build, one at a time, with a commit and a full test run after each:
the runtime header and its tests -> `boxobox/cbackend.py` -> `ramen build` -> the differential tests ->
the random tests -> the speed report -> the docs.

---

## 10. Notes from the implementation (4a)

Everything above was built as written, except these points (each is in RESEARCH_LOG.md):

- **Float printing (section 3)** finds the shortest digits by halving the range 1..17 instead of
  trying 1, 2, ..., 17 in turn. The answer is the same (a p-digit text that reads back stays
  one with a 0 added, so "some p digits work" only goes from false to true), and it is about 4x
  faster for big exponents, where musl's `snprintf` and `strtod` are slow (H5). The neighbour
  check was kept. Ryu was not needed: 1,105,000+ values print exactly like Python's `repr`.
- **One more warning is off (section 5b):** `-Wno-tautological-compare`. A RAMEN program may
  compare a value with itself (`b != b`; for floats that is the nan test), and clang warns
  about the C, which is correct (H6). The generated C is still warning-free under all the other
  flags, for Windows and for Linux.
- **`0 / b` with `|b| > 2^53`** took the exact path and shifted by a negative amount (undefined
  behaviour, caught by `-fsanitize=undefined` in the tests); it now returns `0.0` or `-0.0`
  first (H3).
- **The random tests (section 6, item 5)** run the IR interpreter inside WSL through
  `tests/boxobox/wsl_driver.py`: `ramen.main(["run", "--ir", path])` in a forked child whose stdout and
  stderr are files, so the bytes and the exit code are the command line's without starting
  Python 563 times. `test_the_driver_gives_the_bytes_of_the_command_line` checks the driver
  against real `python3 ramen.py run --ir` processes on 5 `tests/native` programs (three of
  them stop with an error).
- **The `rt_site` table** holds, for each site: line, column, the call-trail text, the `-->`
  text with the source line and `^`, and (for a call site) the `too_deep` message and its fix.
  Only the file name and the numbers in `cannot turn X into an int` / `cannot round X` are made
  at run time.
- **Not done in 4a (done in 4b, section 11):** running the Windows builds (blocked here by Smart App Control, so that test
  skips), and the huge-range crash of the Python engines (H1, waiting for the author).

## 11. Notes from the hardening part (4b)

No new language features in native code. What changed:

- **H1 fixed.** The tree walker, the VM and the IR interpreter count a range with
  `interpreter.range_length` (plain int maths) instead of `len(range(...))`, so a range of more than
  2^63 numbers gives `range is too big (limit 1000000)` everywhere, like the C runtime.
- **Exact lines.** Every IR instruction carries the line of its statement (no column when it has no
  position of its own), so the line in a refusal is now the real line, and the message says "line N"
  (4a said "near line N"). Four refusal messages
  changed (all were one line too early). The generated C has more `/* line N */` comments.
- **Unused parameters (H11).** Each C function writes `(void)param;` for its parameters, so a
  parameter nobody reads no longer makes the C compiler warn. No flag changed.
- **Linux hosts.** `ctools.run_in_wsl`, `wsl_path`, `wsl_command` and `wsl_problem` run Linux
  programs directly when the host is not Windows, so the same tests run on a Linux machine (CI);
  `windows_can_run` is false there. `ramen build --run` for a Windows target refuses on Linux with a
  clear message.
- **Packaging.** `pyproject.toml` lists every module and installs `boxobox/runtime/ramen_rt.h` (the folder
  `runtime` is a package only for that), so an installed `ramen` can check, run and build.
- **Bigger random tests.** `tests/boxobox/fuzzgen_big.py` makes programs with several functions that call
  each other, recursion guarded by a depth parameter, `while` with `break` and `continue`, nested
  `if`, and `-> None` functions; 2,000 fixed seeds run in the test suite (`tests/boxobox/test_c_fuzz_big.py`),
  and `python fuzz_long.py --seeds N` runs as many as you want.
- **Functions are not `static` (H13).** LLVM 22 (inside zig 0.17) could guess too small a range
  for the argument of a recursive `static` function, and a compiled program printed `:` for 10
  This is a known LLVM bug (llvm#219503), fixed in LLVM 23.1.7. The workaround (the generated
  RAMEN functions have external linkage) and its test `tests/boxobox/test_c_h13.py` stay until zig ships an
  LLVM with the fix; then remove the workaround but keep the test. Details: RESEARCH_LOG H13.
- **Continuous testing.** `.github/workflows/tests.yml`: Linux and Windows, Python 3.12, zig 0.17.1 (installed from PyPI, `ziglang==0.17.1`; RESEARCH_LOG D45).

## 12. Moving development to Linux (2026-12-11)

This replaces what section 5 says about the default target.

- Without `--target`, `ramen build` makes a program for the system it runs on (`ctools.HOST_TARGET`).
  Before, the default was always "windows", which on Linux meant "whatever zig does here": a Linux
  program named `file.exe`, which `--run` then refused to start.
- Outside Windows, `--target windows` passes `-target x86_64-windows-gnu` to zig, so it makes a
  real Windows program.
- The functions called `run_in_wsl`, `wsl_path` and so on run programs directly on Linux. They
  keep their names.

## 13. Strings and lists (Stage 5)

The design is in `STAGE5_DESIGN.md`; this says where it ended up in the code, and replaces
section 8 for strings and lists.

- `boxobox/runtime/ramen_rt.h` has everything: strings (`rt_str`), the text of a value (`rt_str_show`
  quotes like Python's `repr`), the memory counter and limit, and lists. A list type is one
  line of generated C, `RT_LIST(list_i64, int64_t, rt_i64_eq, rt_i64_show, rt_i64_freeze)`,
  which makes its struct and its functions. A list of lists uses the inner list's functions.
- `boxobox/cbackend.py` writes: those `RT_LIST` lines (inner types first), one fixed `rt_str` for each
  string literal, the table of unprintable characters (only if a string can appear inside a
  list), and one C statement or a few for each IR instruction.
- Errors with a name in them ("cannot change 'xs'") have their whole text made at build time
  and stored with their site. Errors with numbers in them ("index 5 is out of range (length is
  2)") are put together at run time from the pieces of the interpreter's own message.
- `RAMEN_MEMORY_REPORT=1` in the environment makes a compiled program say, as it ends, how many
  blocks it made and freed, how many bytes are in use, and the most it had at one time.

## 14. Freeing memory (Stage 6)

The design is in `STAGE6_DESIGN.md`. Strings and lists are **reference counted**: each has a
field `refs`, the number of variables and lists that hold it, and is freed when that reaches 0.

- **One rule in the generated C:** every slot holds one count on what is in it. A write is
  `v_x = rt_str_move(v_x, value)`, which releases the old value; a value that somebody else
  holds (`copy`, `list.get`) is retained first: `rt_str_move(v_x, rt_str_retain(v_y))`. Before a
  `return`, every slot is released except the one given back. A parameter is counted only if the
  function writes to it. All of this is `FunctionWriter.store` and `FunctionWriter.leave`.
- **In the runtime:** `RT_LIST` now also makes `L_retain`, `L_release` and `L_move`; `push` and
  `set` retain what they store, `pop` hands its count to the caller, `copy` retains every item.
  A literal has `refs == 0` and is never counted or freed (its position table is freed just
  before the program ends).
- **`s += x`** becomes `rt_str_append`, which makes the string longer in place when the slot is
  its only holder.
- **A runtime error** frees nothing: the process ends.
- **Cycles** cannot happen, because of the types (`tests/test_no_cycles.py`). If classes or
  dicts are ever compiled, this has to be looked at again.
- **Testing:** `-DRAMEN_CHECK_MEMORY` (all differential and random tests) exits with code 70 if
  a program ends while it holds memory, and overwrites what it frees. `tests/boxobox/test_c_asan.py`
  builds the same programs with gcc's AddressSanitizer and LeakSanitizer.

## 15. Option and Result (Stage 7)

The design is in `STAGE7_DESIGN.md`. The IR already had `some`, `none`, `ok`, `err`, `is_some`,
`is_ok`, `unwrap` and `unwrap_err` (since 3c), so Stage 7 changed only `boxobox/cbackend.py` and the
runtime.

- **A value is a small struct passed by value:** `opt_T { bool some; T value; }` and
  `res_T_E { bool ok; T value; E error; }`, one for each type the program uses, made by
  `RT_OPTION` and `RT_RESULT` in `ramen_rt.h`. Names are built from the parts: `opt_i64`,
  `list_opt_str`, `res_i64_str`, `opt_list_i64`. No allocation: `Some(3)` costs nothing.
- **Memory:** a struct has no count of its own. A slot that holds one owns one count on the
  counted thing inside its active side, so `counted(kind)` is true for an Option or Result with
  a string or list inside, and false for `Option[int]`. `store`, `leave` and the parameter rule
  are the Stage 6 ones. `some x` retains `x` (the new struct needs its own count); `unwrap`
  gives the struct's own inside, so the receiving slot retains it.
- **Slots of these types start as `{0}`** (a `None`, or an `Err` with nothing in it).
- **`eq` / `show` / `freeze`:** `O_eq` compares tags, then insides; `O_show` writes `None`,
  `Some(...)`, `Ok(...)`, `Err(...)` with the inside shown as it is inside a list (a string has
  quotes); `O_freeze` freezes the inside (a deep copy where there is a list).
- **Tests:** `tests/boxobox/test_c_coverage.py` (every compilable function translates and compiles with
  no warning), corner programs in `tests/boxobox/test_c_memory.py` (also under AddressSanitizer),
  random programs from `tests/boxobox/fuzzgen_options.py` (300 in the normal test run,
  `fuzz_long.py --kind options` for more).
